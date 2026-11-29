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

import shlex
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable
from urllib.parse import parse_qs, urlsplit

from molt._options import Scope, options
from molt.command import Command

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
    """
    return options(remote=transport(target, port=port, identity=identity))


@dataclass(frozen=True, slots=True)
class Host:
    """A handle on a remote target: ``web.df("-h")`` runs ``df -h`` there.

    Attributes are commands on the target (no local lookup); ``web["name"]`` for
    names that aren't identifiers. ``with web:`` makes it the scope's remote.
    """

    _transport: Transport
    _scopes: list[Scope] = field(default_factory=list[Scope], compare=False)

    def __getattr__(self, name: str) -> Command:
        """A command on the target, e.g. ``web.systemctl.restart("api")``."""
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
    """A handle for running commands on one target (see ``transport`` for targets)."""
    return Host(transport(target, port=port, identity=identity))
