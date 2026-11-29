"""Run commands somewhere else: over ssh, or inside a container or pod (DESIGN.md §9).

A remote is just the ``_remote`` option, so it scopes, bakes and overrides like
any other (I12)::

    with m.remote("deploy@web1"):          # every command in here runs on web1
        m.git.pull()
        m.systemctl.restart("api")

    web = m.host("web1")                   # or explicitly, per command
    web.df("-h")

Arguments still never meet a shell unquoted (I2, I14): shell transports (ssh)
``shlex.quote`` every token into the one string ssh forwards; exec transports
(docker, podman, kubectl exec) pass the argv list as is.
"""

from __future__ import annotations

import contextvars
import os
import shlex
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol, runtime_checkable
from urllib.parse import parse_qs, urlsplit

from molt._options import Scope, check_mode, current, options
from molt._secrets import redact
from molt.command import Command, Pipeline, _fan_out
from molt.result import Result

Env = tuple[tuple[str, str | None], ...]


@runtime_checkable
class Transport(Protocol):
    """Turns a command meant for the target into the local argv that runs it there."""

    @property
    def label(self) -> str:
        """Short name shown in trace and dry run, e.g. ``web1``."""
        ...

    def wrap(self, argv: tuple[str, ...], cwd: str | None, env: Env, *, tty: bool) -> list[str]:
        """The local argv that runs ``argv`` on the target in ``cwd`` with ``env``."""
        ...


def _env_words(env: Env) -> list[str]:
    if not env:
        return []
    unset = [w for k, v in env if v is None for w in ("-u", k)]  # env's options come first
    return ["env", *unset, *(f"{k}={v}" for k, v in env if v is not None)]


# OpenSSH connection sharing: the first command opens a master connection and
# later ones reuse it for 60s. No paramiko, no dependencies.
SSH_DEFAULTS: Mapping[str, str] = {
    "BatchMode": "yes",  # scripts must not hang on a password prompt
    "ControlMaster": "auto",
    "ControlPath": "/tmp/molt-ssh-%C",
    "ControlPersist": "60s",
}


@dataclass(frozen=True, slots=True)
class Ssh:
    """``ssh [options] destination -- '<quoted command>'``."""

    destination: str
    port: int | None = None
    identity: str | None = None
    options: tuple[tuple[str, str], ...] = ()

    @property
    def label(self) -> str:
        """The host part of the destination."""
        return self.destination.rsplit("@", 1)[-1]

    def wrap(self, argv: tuple[str, ...], cwd: str | None, env: Env, *, tty: bool) -> list[str]:
        """Quote every token into the single string ssh hands to the remote shell."""
        line = shlex.join([*_env_words(env), *argv])
        if cwd is not None:
            line = f"cd {shlex.quote(cwd)} && {line}"
        opts = {**SSH_DEFAULTS, **dict(self.options)}
        words = ["ssh", *(["-t"] if tty else [])]
        words += [w for k, v in opts.items() for w in ("-o", f"{k}={v}")]
        words += ["-p", str(self.port)] if self.port is not None else []
        words += ["-i", self.identity] if self.identity is not None else []
        return [*words, self.destination, "--", line]


@dataclass(frozen=True, slots=True)
class Exec:
    """An argv-preserving prefix: ``docker exec -i api``, ``kubectl exec -i pod --``."""

    prefix: tuple[str, ...]
    name: str
    tty_flag_after: str = "exec"  # where ``-t`` goes for ``_tty``

    @property
    def label(self) -> str:
        """The container or pod name."""
        return self.name

    def wrap(self, argv: tuple[str, ...], cwd: str | None, env: Env, *, tty: bool) -> list[str]:
        """No shell involved: env via ``env``, cwd via a fixed ``sh -c`` that execs argv."""
        inner = [*_env_words(env), *argv]
        if cwd is not None:
            # The script is a constant; cwd and argv travel as positional parameters.
            inner = ["sh", "-c", 'cd "$1" && shift && exec "$@"', "sh", cwd, *inner]
        prefix = list(self.prefix)
        if tty and self.tty_flag_after in prefix:
            prefix.insert(prefix.index(self.tty_flag_after) + 1, "-t")
        return [*prefix, *inner]


def transport(target: object, *, port: int | None = None, identity: str | None = None) -> Transport:
    """Parse a remote target into a Transport.

    Accepts ``"web1"``, ``"deploy@web1"``, ``"ssh://deploy@web1:2222"``,
    ``"docker://api"``, ``"podman://api"``,
    ``"kubectl://pod?namespace=ns&container=c&context=ctx"``, a bound Command
    used as an exec prefix (``m.docker.exec["-i", "api"]``), or a Transport.
    """
    if isinstance(target, Transport):
        return target
    if isinstance(target, Command):
        return Exec((target._path, *target._bound), target._bound[-1] if target._bound else target._name)
    if not isinstance(target, str) or not target:
        raise TypeError(f"can't run commands on {target!r}: expected a host string, URL or Command")
    if "://" not in target:
        return Ssh(target, port, identity)
    url = urlsplit(target)
    query = {k: v[-1] for k, v in parse_qs(url.query).items()}
    name = url.hostname or ""
    if url.scheme == "ssh":
        dest = f"{url.username}@{name}" if url.username else name
        return Ssh(dest, url.port or port, identity or query.get("identity"))
    if url.scheme in ("docker", "podman"):
        return Exec((url.scheme, "exec", "-i", name), name)
    if url.scheme == "kubectl":
        words = ["kubectl"]
        words += [f"--context={query['context']}"] if "context" in query else []
        words += ["exec", "-i", name]
        words += ["-n", query["namespace"]] if "namespace" in query else []
        words += ["-c", query["container"]] if "container" in query else []
        return Exec((*words, "--"), name)
    raise ValueError(f"unknown remote scheme {url.scheme!r} (ssh, docker, podman or kubectl)")


def remote(target: object, *, port: int | None = None, identity: str | None = None) -> Scope:
    """Run every command in this scope on ``target`` (see ``transport`` for targets).

    Like any ``molt.options`` scope it applies immediately and ``with`` undoes it;
    it's context-local (I12). Per call, ``_remote=...`` overrides it.

    See: python -m molt.examples remote
    """
    return options(remote=transport(target, port=port, identity=identity))


# --- file transfer (T040) ---------------------------------------------------------
# Built from molt commands, so every transport, fake, dry run and trace sees them.

_PUT = 'mkdir -p "$(dirname "$1")" && cat > "$1"'
_PUT_MODE = _PUT + ' && chmod "$2" "$1"'
_UNTAR = 'mkdir -p "$1" && tar -C "$1" -xf -'


def _on(target: Transport, name: str) -> Command:
    return Command(name, name, (), (("_remote", target),))


def _here(name: str) -> Command:
    return Command(name, name, (), (("_remote", None),))  # local, even inside m.remote()


def _put(target: Transport, local: str | os.PathLike[str], remote: str, mode: str | None) -> Result:
    src = Path(local)
    if src.is_dir():
        return (_here("tar")["-C", src, "-cf", "-", "."] | _on(target, "sh")["-c", _UNTAR, "sh", remote])(_check=True)
    dest = remote + src.name if remote.endswith("/") else remote
    extra = (mode,) if mode is not None else ()
    return _on(target, "sh")("-c", _PUT_MODE if mode else _PUT, "sh", dest, *extra, _in=src, _check=True)


def _get(target: Transport, remote: str, local: str | os.PathLike[str], *, recursive: bool) -> Result:
    dest = Path(local)
    dry = bool(current().get("_dry_run"))  # a dry run must not touch the local disk either
    if recursive:
        if not dry:
            dest.mkdir(parents=True, exist_ok=True)
        return (_on(target, "tar")["-C", remote, "-cf", "-", "."] | _here("tar")["-C", dest, "-xf", "-"])(_check=True)
    if os.fspath(local).endswith(os.sep) or dest.is_dir():
        dest = dest / Path(remote).name
    if not dry:
        dest.parent.mkdir(parents=True, exist_ok=True)
    return _on(target, "cat")(remote, _out=dest, _check=True)


@dataclass(frozen=True, slots=True)
class Host:
    """A handle on a remote target: ``web.df("-h")`` runs ``df -h`` there.

    Attributes are commands on the target (no local lookup); ``web["name"]`` for
    names that aren't identifiers. ``with web:`` makes it the scope's remote.

    See: python -m molt.examples host
    """

    _transport: Transport
    _scopes: list[Scope] = field(default_factory=list[Scope], compare=False)

    def put(self, local: str | os.PathLike[str], remote: str, *, mode: str | None = None) -> Result:
        """Copy a local file (or directory) to the target; ``remote`` ending in ``/`` keeps the name.

        Streams over the transport itself (``cat``/``tar``), so it works for ssh,
        docker, podman and kubectl alike and is byte-exact.
        """
        return _put(self._transport, local, remote, mode)

    def get(self, remote: str, local: str | os.PathLike[str] = ".", *, recursive: bool = False) -> Result:
        """Copy a file (or with ``recursive=True``, a directory) from the target."""
        return _get(self._transport, remote, local, recursive=recursive)

    def __getattr__(self, name: str) -> Command:
        """A command on the target, e.g. ``web.systemctl.restart("api")``.

        ``put`` and ``get`` are methods; use ``web["put"]`` for a program of that name.
        """
        if name.startswith("_"):
            raise AttributeError(name)
        return self[name.replace("_", "-")]

    def __getitem__(self, name: str) -> Command:
        """A command on the target by exact name."""
        return Command(name, name, (), (("_remote", self._transport),))

    def __enter__(self) -> Host:
        """Make this host the remote for the block."""
        self._scopes.append(options(remote=self._transport))
        return self

    def __exit__(self, *exc: object) -> None:
        """Restore the previous remote (or none)."""
        self._scopes.pop().__exit__(None, None, None)

    def __repr__(self) -> str:
        """Show the target."""
        return f"<molt.Host {self._transport.label}>"


def host(target: object, *, port: int | None = None, identity: str | None = None) -> Host:
    """A handle for running commands on one target (see ``transport`` for targets).

    See: python -m molt.examples host
    """
    return Host(transport(target, port=port, identity=identity))


# --- groups (T039) --------------------------------------------------------------


class GroupResult(Mapping[str, Result]):
    """Each host's Result, in the order the hosts were given.

    See: python -m molt.examples groups
    """

    def __init__(self, results: Mapping[str, Result]) -> None:
        """Built by a group call."""
        self._results = dict(results)

    def __getitem__(self, host: str) -> Result:
        """The Result for one host."""
        return self._results[host]

    def __iter__(self) -> Iterator[str]:
        """Host labels, in order."""
        return iter(self._results)

    def __len__(self) -> int:
        """Number of hosts."""
        return len(self._results)

    @property
    def ok(self) -> bool:
        """Whether every host succeeded."""
        return all(r.ok for r in self._results.values())

    def __bool__(self) -> bool:
        """Same as ``ok``, so ``and``/``or`` work like for a single Result."""
        return self.ok

    @property
    def failed(self) -> dict[str, Result]:
        """The hosts that failed, with their Results."""
        return {h: r for h, r in self._results.items() if not r.ok}

    def __str__(self) -> str:
        """Every host's stdout, each line prefixed ``host | ``."""
        width = max((len(h) for h in self._results), default=0)
        return "".join(f"{h:<{width}} | {line}\n" for h, r in self._results.items() for line in r.lines())

    def __repr__(self) -> str:
        """Hosts with their exit status."""
        inner = ", ".join(f"{h}: exit {r.returncode}" for h, r in self._results.items())
        return f"<molt.GroupResult {inner}>"


class GroupError(Exception):
    """A group call failed on some hosts; ``.results`` has them all.

    See: python -m molt.examples groups
    """

    def __init__(self, results: GroupResult) -> None:
        """Lists every failed host with its exit status and last stderr line."""
        self.results = results
        lines: list[str] = []
        for host, r in results.failed.items():
            last = r.stderr.strip().splitlines()[-1:] or [""]
            lines.append(f"  {host}: exit {r.returncode}" + (f": {redact(last[0])}" if last[0] else ""))
        super().__init__(f"failed on {len(results.failed)} of {len(results)} hosts:\n" + "\n".join(lines))


@dataclass(frozen=True, slots=True)
class GroupCommand:
    """A command bound for every host of a group; call it to run everywhere at once."""

    _group: Group
    _cmd: Command

    def __getattr__(self, name: str) -> GroupCommand:
        """Bind a subcommand, as on a Command."""
        if name.startswith("_"):
            raise AttributeError(name)
        return GroupCommand(self._group, getattr(self._cmd, name))

    def __getitem__(self, args: object) -> GroupCommand:
        """Bind arguments, as on a Command."""
        return GroupCommand(self._group, self._cmd[args])

    def __call__(self, *args: object, **flags: object) -> GroupResult:
        """Run on every host concurrently; never stops early (see ``Group``).

        Raises:
            GroupError: Any host failed (unless ``_check`` is False or ``"warn"``).
        """
        mode = check_mode(flags.pop("_check", current().get("_check")))
        calls: list[tuple[Command | Pipeline, tuple[object, ...], Mapping[str, object]]] = [
            (replace(self._cmd, _opts=(*self._cmd._opts, ("_remote", t))), args, flags) for t in self._group._hosts
        ]
        results, _ = _fan_out(calls, jobs=self._group._jobs, fail_fast=False)
        grouped = GroupResult({t.label: r for t, r in zip(self._group._hosts, results, strict=True)})
        if not grouped.ok and mode is True:
            raise GroupError(grouped)
        if not grouped.ok and mode == "warn":
            print(f"molt: {GroupError(grouped)}", file=sys.stderr, flush=True)
        return grouped


@dataclass(frozen=True, slots=True)
class Group:
    """Several targets at once: ``web = m.hosts("web1", "web2")``, then ``web.uptime()``.

    Every host runs (``jobs`` at a time) and you get a ``GroupResult``. A group
    never stops halfway: interrupting a fleet mid-change is worse than finishing,
    so a failure raises ``GroupError`` afterwards, listing every failed host.

    See: python -m molt.examples groups
    """

    _hosts: tuple[Transport, ...]
    _jobs: int = 10

    def put(self, local: str | os.PathLike[str], remote: str, *, mode: str | None = None) -> GroupResult:
        """``Host.put`` on every host concurrently; raises ``GroupError`` if any failed."""
        return self._each(lambda t: _put(t, local, remote, mode))

    def get(self, remote: str, local: str = "{host}/", *, recursive: bool = False) -> GroupResult:
        """``Host.get`` from every host; ``{host}`` in ``local`` keeps the copies apart."""
        return self._each(lambda t: _get(t, remote, local.format(host=t.label), recursive=recursive))

    def _each(self, action: Callable[[Transport], Result]) -> GroupResult:
        with ThreadPoolExecutor(max_workers=self._jobs) as pool:
            futures = {t.label: pool.submit(contextvars.copy_context().run, action, t) for t in self._hosts}
        results: dict[str, Result] = {}
        for label, future in futures.items():
            try:
                results[label] = future.result()
            except subprocess.CalledProcessError as e:
                results[label] = Result(tuple(e.cmd), e.returncode, e.stdout or "", e.stderr or "")
        grouped = GroupResult(results)
        if not grouped.ok:
            raise GroupError(grouped)
        return grouped

    def __getattr__(self, name: str) -> GroupCommand:
        """A command on every host (``put``/``get`` are methods; use ``group["put"]``)."""
        if name.startswith("_"):
            raise AttributeError(name)
        return self[name.replace("_", "-")]

    def __getitem__(self, name: str) -> GroupCommand:
        """A command on every host, by exact name."""
        return GroupCommand(self, Command(name, name))

    def __len__(self) -> int:
        """Number of hosts."""
        return len(self._hosts)

    def __repr__(self) -> str:
        """The hosts."""
        return f"<molt.Group {', '.join(t.label for t in self._hosts)}>"


def hosts(*targets: object, jobs: int = 10) -> Group:
    """A group of targets (anything ``host()`` takes); commands run on all of them.

    Example:
        web = m.hosts("web1", "web2", "deploy@web3")
        print(web.uptime())                 # web1 | 10:02 up 3 days ...
        web.systemctl.restart("api")       # GroupError lists every failed host

    Raises:
        ValueError: Two targets share a label (the GroupResult key).

    See: python -m molt.examples groups
    """
    transports = tuple(t._transport if isinstance(t, Host) else transport(t) for t in targets)
    labels = [t.label for t in transports]
    if dupes := sorted({label for label in labels if labels.count(label) > 1}):
        raise ValueError(f"hosts share a label: {', '.join(dupes)}")
    return Group(transports, jobs)
