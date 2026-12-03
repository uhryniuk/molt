"""Commands: resolving names on $PATH, binding arguments, and running programs.

This is the only module that starts processes (see DESIGN.md, I2/I5/I6).
"""

from __future__ import annotations

import atexit
import contextvars
import io
import logging
import os
import queue
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import weakref
from collections.abc import Callable, Iterable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, suppress
from dataclasses import dataclass, replace
from pathlib import Path
from types import TracebackType
from typing import IO, Any, Final, Protocol, Self, cast

from molt._options import OPTION_NAMES, CheckMode, check_mode, current, freeze_env, merge
from molt._secrets import redact, redact_all
from molt.result import Result, decode, encode


class _Stdout:
    """Sentinel for ``_err=molt.STDOUT``: merge stderr into stdout (``2>&1``)."""

    def __repr__(self) -> str:
        return "molt.STDOUT"


STDOUT: Final = _Stdout()

LineCallback = Callable[[str], object]
"""Called once per output line, without the trailing newline."""

Stdin = str | bytes | Result | os.PathLike[str] | IO[Any] | None
"""``_in``: str/bytes/Result are *data*; a path or file object is *read from*."""

Sink = str | os.PathLike[str] | IO[Any] | LineCallback | _Stdout | None
"""``_out``/``_err``: None captures; a str/path is a file; a file object; a line callback."""


class CommandError(subprocess.CalledProcessError):
    """A command failed (``_check`` is on by default); the message ends with its stderr.

    A ``subprocess.CalledProcessError`` (catch either), but readable: the last
    lines of stderr are part of ``str(e)``, so a traceback says *why*.

    See: python -m molt.examples failures
    """

    def __str__(self) -> str:
        """``Command '...' returned non-zero exit status N.`` plus the stderr tail."""
        message = super().__str__()
        stderr = self.stderr if isinstance(self.stderr, str) else ""
        tail = stderr.strip().splitlines()[-10:]
        return message + ("\nstderr:\n  " + "\n  ".join(tail) if tail else "")


class CommandNotFoundError(AttributeError):
    """Raised when a name does not resolve to an executable on $PATH.

    See: python -m molt.examples run
    """


def _flag(key: str, value: object) -> list[str]:
    """Map one keyword argument to argv flags (I6).

    ``n=5 -> ["-n", "5"]``, ``color="auto" -> ["--color=auto"]``, ``all=True -> ["--all"]``,
    and a trailing ``_`` for Python keywords: ``for_="Ready" -> ["--for=Ready"]``.
    """
    if value is False or value is None:
        return []
    if key.endswith("_"):  # Python keywords as flags: for_="x" -> --for=x, class_ -> --class
        key = key[:-1]
    if len(key) == 1:
        return [f"-{key}"] if value is True else [f"-{key}", str(value)]
    opt = f"--{key.replace('_', '-')}"
    return [opt] if value is True else [f"{opt}={value}"]


def _arg(a: object) -> str:
    if isinstance(a, os.PathLike):
        return os.fsdecode(cast("os.PathLike[str] | os.PathLike[bytes]", a))
    return str(a)


# --- I/O plumbing -----------------------------------------------------------------


@dataclass(slots=True)
class _Stream:
    """How one output stream (stdout or stderr) is wired up."""

    target: int | IO[Any]  # what subprocess gets: PIPE, STDOUT or a real file
    callback: LineCallback | None = None  # stream lines here as they arrive
    writeback: IO[Any] | None = None  # file object without a fileno: write captured output after
    captured: bool = False  # output ends up in the Result


def _has_fileno(f: IO[Any]) -> bool:
    try:
        f.fileno()
    except OSError, AttributeError, io.UnsupportedOperation:
        return False
    return True


def _plan_sink(sink: Sink, *, append: bool, stack: ExitStack, err: bool) -> _Stream:
    if sink is None:
        return _Stream(subprocess.PIPE, captured=True)
    if isinstance(sink, _Stdout):
        if not err:
            raise ValueError("molt.STDOUT is only valid for _err")
        return _Stream(subprocess.STDOUT)
    if isinstance(sink, (str, os.PathLike)):
        mode = "ab" if append else "wb"
        return _Stream(stack.enter_context(open(sink, mode)))  # pyright: ignore[reportUnknownArgumentType]
    if callable(sink):
        return _Stream(subprocess.PIPE, callback=sink)
    if _has_fileno(sink):
        sink.flush()  # anything Python already buffered must come first
        return _Stream(sink)
    return _Stream(subprocess.PIPE, writeback=sink)


def _plan_stdin(source: Stdin, stack: ExitStack) -> tuple[int | IO[Any], bytes | None]:
    """Return (stdin for subprocess, bytes to feed it)."""
    if source is None:
        return subprocess.DEVNULL, None
    if isinstance(source, Result):
        return subprocess.PIPE, source.stdout_bytes
    if isinstance(source, str):
        return subprocess.PIPE, encode(source)
    if isinstance(source, bytes):
        return subprocess.PIPE, source
    if isinstance(source, os.PathLike):
        return stack.enter_context(open(source, "rb")), None
    if _has_fileno(source):
        return source, None
    data: object = source.read()
    return subprocess.PIPE, encode(data) if isinstance(data, str) else cast("bytes", data)


def _write_back(f: IO[Any], data: bytes) -> None:
    if isinstance(f, io.TextIOBase):
        f.write(decode(data))
    else:
        f.write(data)


@dataclass(frozen=True, slots=True)
class _Proc:
    """Per-process options."""

    cwd: str | os.PathLike[str] | None = None
    env: dict[str, str] | None = None  # the full environment, or None to inherit
    overrides: tuple[tuple[str, str | None], ...] = ()  # just the _env layers, for test fakes


@dataclass(frozen=True, slots=True)
class _Stage:
    """One process of a job: a single command, or one link of a Pipeline."""

    argv: tuple[str, ...]
    proc: _Proc
    view: tuple[str, ...] | None = None  # remote: the command as the target runs it
    host: str | None = None  # remote: the target's label
    remote_cwd: str | None = None  # remote: cwd on the target


def _environment(overrides: Mapping[str, str | None]) -> dict[str, str]:
    """Merge ``_env`` over os.environ; a None value removes the variable."""
    env = dict(os.environ)
    for key, value in overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = str(value)
    return env


def _is_remote(o: Mapping[str, object]) -> bool:
    return o.get("_remote") is not None and not o.get("_local")


def _sudo_words(sudo: object, *, tty: bool) -> list[str]:
    """``sudo -n [-u user] --``; ``-n`` (never prompt) unless the terminal is attached."""
    words = ["sudo"] if tty else ["sudo", "-n"]
    if isinstance(sudo, str):
        words += ["-u", sudo]
    return [*words, "--"]


def _stage(argv: list[str], o: Mapping[str, object]) -> _Stage:
    overrides = freeze_env(o["_env"]) if o.get("_env") is not None else ()
    if sudo := o.get("_sudo"):
        # sudo resets the environment, so _env must travel inside it: sudo -- env K=V cmd
        unset = [w for k, v in overrides if v is None for w in ("-u", k)]
        env = ["env", *unset, *(f"{k}={v}" for k, v in overrides if v is not None)] if overrides else []
        prefix = [*_sudo_words(sudo, tty=bool(o.get("_tty"))), *env]
        view: tuple[str, ...] | None = (*prefix, Path(argv[0]).name, *argv[1:])  # shown by name
        argv = [*prefix, *argv]
        overrides = ()
    else:
        view = None
    if (target := o.get("_remote")) is not None and not o.get("_local"):
        from molt.remote import transport

        remote = transport(target)
        cwd = os.fspath(cast("str | os.PathLike[str]", o["_cwd"])) if o.get("_cwd") is not None else None
        wrapped = remote.wrap(tuple(argv), cwd, overrides, tty=bool(o.get("_tty")))
        # Locally we only run the transport (ssh, docker exec ...): no local cwd/env.
        return _Stage(tuple(wrapped), _Proc(overrides=overrides), tuple(argv), remote.label, cwd)
    return _Stage(
        tuple(argv),
        _Proc(
            cwd=cast("str | os.PathLike[str] | None", o.get("_cwd")),
            env=_environment(dict(overrides)) if overrides else None,
            overrides=overrides,
        ),
        view,
    )


class _Backend(Protocol):
    """What ``molt.testing.fake()`` plugs in: the one seam for tests (DESIGN.md §8)."""

    def which(self, name: str) -> str | None: ...

    def run(
        self,
        stages: list[_Stage],
        stdin: int | IO[Any],
        data: bytes | None,
        timeout: float | None,
        *,
        tty: bool,
    ) -> tuple[int, bytes, bytes]: ...


_backend: _Backend | None = None  # process-wide, so threads in a script see the fake too


def set_backend(backend: _Backend | None) -> _Backend | None:
    """Install a backend (None restores real processes); returns the previous one."""
    global _backend  # deliberately process-wide, see _Backend
    previous, _backend = _backend, backend
    return previous


def run_buffered(stage: _Stage, data: bytes, timeout: float | None) -> tuple[int, bytes, bytes]:
    """Run one real process with buffered I/O: for programs a test fake allows."""
    proc = subprocess.run(
        stage.argv,
        input=data,
        capture_output=True,
        cwd=stage.proc.cwd,
        env=stage.proc.env,
        timeout=timeout,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _deliver(out: _Stream, err: _Stream, out_bytes: bytes, err_bytes: bytes) -> tuple[bytes, bytes]:
    """Route finished output to the planned sinks, as the OS would for a real process.

    Returns what is left for capture and write-back, exactly like the real paths.
    """
    if err.target == subprocess.STDOUT:
        out_bytes, err_bytes = out_bytes + err_bytes, b""
    remaining: list[bytes] = []
    for stream, raw in ((out, out_bytes), (err, err_bytes)):
        if stream.callback is not None:
            for line in raw.splitlines(keepends=True):
                stream.callback(decode(line).removesuffix("\n"))
            remaining.append(b"")
        elif not isinstance(stream.target, int):
            _write_back(stream.target, raw)
            stream.target.flush()
            remaining.append(b"")
        else:
            remaining.append(raw)
    return remaining[0], remaining[1]


OnStart = Callable[[list["subprocess.Popen[bytes]"]], object]


def _shown(value: object) -> str:
    if isinstance(value, (str, os.PathLike)):
        return shlex.quote(os.fspath(cast("str | os.PathLike[str]", value)))
    name = getattr(value, "name", None)
    return shlex.quote(name) if isinstance(name, str) else f"<{type(value).__name__}>"


def _render(stages: list[_Stage], o: Mapping[str, object]) -> str:
    """The shell-equivalent line for a job: cwd, env, pipes and redirects (dry run, trace)."""
    words: list[str] = []
    for stage in stages:
        unset = [f"-u {k}" for k, v in stage.proc.overrides if v is None]  # env's options come first
        env = unset + [f"{k}={shlex.quote(v)}" for k, v in stage.proc.overrides if v is not None]
        prefix = " ".join(env) + " " if env else ""
        if any(e.startswith("-u ") for e in env):
            prefix = "env " + prefix
        argv = stage.view or stage.argv
        words.append(prefix + shlex.join([Path(argv[0]).name, *argv[1:]]))
    line = " | ".join(words)
    source, out, err = o.get("_in"), o.get("_out"), o.get("_err")
    if isinstance(source, (str, bytes, Result)):
        text = decode(_stdin_preview(source))
        line += f" <<< {shlex.quote(text if len(text) <= 40 else text[:37] + '...')}"
    elif source is not None:  # a path or file object
        line += f" < {_shown(source)}"
    if out is not None and not callable(out):
        line += f" {'>>' if o.get('_append') else '>'} {_shown(out)}"
    if isinstance(err, _Stdout):
        line += " 2>&1"
    elif err is not None and not callable(err):
        line += f" 2{'>>' if o.get('_append') else '>'} {_shown(err)}"
    if (cwd := stages[-1].remote_cwd or stages[-1].proc.cwd) is not None:
        line = f"cd {_shown(cwd)} && {line}"
    if (host := stages[-1].host) is not None:
        line = f"[{host}] {line}"
    return redact(line)


_log = logging.getLogger("molt")


def _trace(line: str, o: Mapping[str, object], started: float, outcome: str) -> None:
    """Report a finished command: always to the "molt" logger, to stderr when tracing."""
    message = f"+ {line}  ({time.monotonic() - started:.2f}s, {outcome})"
    _log.debug(message)
    if o.get("_trace"):
        print(message, file=sys.stderr, flush=True)


def _stdin_preview(source: str | bytes | Result) -> bytes:
    if isinstance(source, Result):
        return source.stdout_bytes
    return encode(source) if isinstance(source, str) else source


@dataclass(frozen=True, slots=True)
class Retry:
    """How to retry a failing command: ``_retry=m.Retry(...)`` (or just ``_retry=3``).

    Attributes:
        times: Retries after the first attempt (``times=3`` is up to 4 runs).
        delay: Seconds before the first retry.
        backoff: Multiplier applied to the delay after each retry.
        on: Exit codes worth retrying; None means any non-zero exit.
        timeouts: Also retry when ``_timeout`` expires.

    See: python -m molt.examples retry
    """

    times: int = 3
    delay: float = 1.0
    backoff: float = 2.0
    on: frozenset[int] | None = None
    timeouts: bool = True

    def retries(self, returncode: int) -> bool:
        """Whether this exit status is worth another attempt."""
        return returncode != 0 and (self.on is None or returncode in self.on)


def _retry_policy(value: object) -> Retry | None:
    if value is None or value is False:
        return None
    if isinstance(value, Retry):
        return value
    if isinstance(value, int):
        return Retry(times=value)
    raise TypeError(f"_retry takes an int or molt.Retry, not {type(value).__name__}")


def _execute(stages: list[_Stage], o: Mapping[str, object], on_start: OnStart | None = None) -> Result:
    """Run one or more stages connected by OS pipes; the single execution path (I2)."""
    if o.get("_dry_run"):
        print(f"[dry-run] {_render(stages, o)}", file=sys.stderr, flush=True)
        return Result(stages[-1].argv, 0, "", "", captured=o.get("_out") is None and not o.get("_tty"))
    try:
        result = _with_retries(stages, o, on_start)
    except subprocess.TimeoutExpired as e:
        e.cmd = redact_all(list(stages[-1].argv))  # the exception message shows the command
        raise
    return _checked(result, o, lambda: _render(stages, o))


def _with_retries(stages: list[_Stage], o: Mapping[str, object], on_start: OnStart | None) -> Result:
    policy = _retry_policy(o.get("_retry"))
    if policy is None:
        return _traced(stages, o, on_start)
    delay = policy.delay
    for attempt in range(policy.times + 1):
        last = attempt == policy.times
        try:
            result = _traced(stages, o, on_start)
        except subprocess.TimeoutExpired:
            if last or not policy.timeouts:
                raise
        else:
            if last or not policy.retries(result.returncode):
                return result  # _execute checks only the final outcome
        time.sleep(delay)
        delay *= policy.backoff
    raise AssertionError("unreachable")  # pragma: no cover


def _traced(stages: list[_Stage], o: Mapping[str, object], on_start: OnStart | None) -> Result:
    if not (o.get("_trace") or _log.isEnabledFor(logging.DEBUG)):
        return _run_job(stages, o, on_start)
    started = time.monotonic()
    try:
        result = _run_job(stages, o, on_start)
    except subprocess.TimeoutExpired:
        _trace(_render(stages, o), o, started, "timed out")
        raise
    _trace(_render(stages, o), o, started, f"exit {result.returncode}")
    return result


def _run_job(stages: list[_Stage], o: Mapping[str, object], on_start: OnStart | None) -> Result:
    timeout = cast("float | None", o.get("_timeout"))
    last = stages[-1]
    backend = _backend
    if o.get("_tty"):
        if len(stages) > 1 or any(o.get(k) is not None for k in ("_in", "_out", "_err")):
            raise ValueError("_tty is mutually exclusive with _in, _out, _err and pipelines")
        if backend is not None:
            returncode = backend.run(stages, subprocess.DEVNULL, None, timeout, tty=True)[0]
            return Result(last.argv, returncode, "", "", captured=False)
        returncode = subprocess.run(
            last.argv,
            cwd=last.proc.cwd,
            env=last.proc.env,
            timeout=timeout,
            check=False,
        ).returncode
        result = Result(last.argv, returncode, "", "", captured=False)
    else:
        with ExitStack() as stack:
            stdin, data = _plan_stdin(cast("Stdin", o.get("_in")), stack)
            append = bool(o.get("_append"))
            out = _plan_sink(cast("Sink", o.get("_out")), append=append, stack=stack, err=False)
            err = _plan_sink(cast("Sink", o.get("_err")), append=append, stack=stack, err=True)
            if backend is not None:
                returncode, out_bytes, err_bytes = backend.run(stages, stdin, data, timeout, tty=False)
                out_bytes, err_bytes = _deliver(out, err, out_bytes, err_bytes)
            elif (
                len(stages) == 1
                and out.callback is None
                and err.callback is None
                and on_start is None
                and timeout is None  # a timed call needs its own process group: see _run_streaming
            ):
                proc = subprocess.run(
                    last.argv,
                    stdin=None if data is not None else stdin,
                    input=data,
                    stdout=out.target,
                    stderr=err.target,
                    cwd=last.proc.cwd,
                    env=last.proc.env,
                    timeout=timeout,
                    check=False,
                )
                returncode, out_bytes, err_bytes = proc.returncode, proc.stdout or b"", proc.stderr or b""
            else:
                returncode, out_bytes, err_bytes = _run_streaming(
                    stages,
                    stdin,
                    data,
                    out,
                    err,
                    timeout,
                    on_start,
                    new_session=bool(o.get("_spawned")),
                )
            for stream, raw in ((out, out_bytes), (err, err_bytes)):
                if stream.writeback is not None:
                    _write_back(stream.writeback, raw)
            result = Result(
                last.argv,
                returncode,
                decode(out_bytes) if out.captured else "",
                decode(err_bytes) if err.captured else "",
                captured=out.captured,
            )
    return result


def _checked(result: Result, o: Mapping[str, object], shown: Callable[[], str] | None = None) -> Result:
    """Apply ``_check`` to a finished command (I4): raise, warn, or return it."""
    mode = check_mode(o.get("_check"))
    if result.ok or mode is False:
        return result
    if mode == "warn":
        command = shown() if shown else shlex.join(redact_all([result.command, *result.args[1:]]))
        tail = redact(result.stderr).strip().splitlines()[-10:]
        print(f"molt: {command} failed (exit {result.returncode})", file=sys.stderr, flush=True)
        for line in tail:
            print(f"  {line}", file=sys.stderr, flush=True)
        return result
    raise CommandError(
        result.returncode,
        redact_all(result.args),
        redact(result.stdout),
        redact(result.stderr),
    )


def _run_streaming(
    stages: list[_Stage],
    stdin: int | IO[Any],
    data: bytes | None,
    out: _Stream,
    err: _Stream,
    timeout: float | None,
    on_start: OnStart | None,
    *,
    new_session: bool = False,
) -> tuple[int, bytes, bytes]:
    """Start every stage at once, wired by OS pipes, with a thread per pipe we read.

    Exit status is the last stage's (bash's default, so ``yes | head`` succeeds);
    stderr of all stages is concatenated in stage order.

    With a timeout, every stage joins one new process group, so a timeout (or an
    error, or Ctrl-C) kills the processes the stages started too, not only the
    stages. Spawned jobs already get a session per stage; ``kill_all`` kills those
    groups as well.
    """
    procs: list[subprocess.Popen[bytes]] = []
    grouped = timeout is not None and not new_session

    def kill_all() -> None:
        if grouped and procs:
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(procs[0].pid, signal.SIGKILL)  # the group outlives its leader
            return
        for p in procs:
            if new_session:
                with suppress(ProcessLookupError, PermissionError):
                    os.killpg(p.pid, signal.SIGKILL)
            elif p.poll() is None:
                p.kill()

    try:
        upstream: int | IO[Any] = stdin
        for i, stage in enumerate(stages):
            is_last = i == len(stages) - 1
            group: int | None = None
            if grouped:
                group = procs[0].pid if procs else 0  # 0: this stage leads a new group
            proc = subprocess.Popen(
                stage.argv,
                stdin=upstream,
                stdout=out.target if is_last else subprocess.PIPE,
                stderr=err.target,
                cwd=stage.proc.cwd,
                env=stage.proc.env,
                start_new_session=new_session,  # spawned jobs: kill the whole group later
                process_group=group,  # timed calls: one group, still on the terminal's session
            )
            if i > 0:
                # The next stage holds its own copy now; ours must close so SIGPIPE works.
                cast("IO[bytes]", procs[-1].stdout).close()
            procs.append(proc)
            upstream = cast("IO[bytes]", proc.stdout) if not is_last else upstream
    except BaseException:
        kill_all()
        raise
    if on_start is not None:
        on_start(procs)

    timed_out = threading.Event()

    def expire() -> None:
        timed_out.set()
        kill_all()

    timer = threading.Timer(timeout, expire) if timeout is not None else None
    collected: dict[str, bytes] = {}
    failures: list[BaseException] = []

    def pump(name: str, pipe: IO[bytes], stream: _Stream) -> None:
        chunks: list[bytes] = []
        try:
            for line in pipe:
                if stream.callback is not None:
                    stream.callback(decode(line).removesuffix("\n"))
                else:
                    chunks.append(line)
        except BaseException as e:  # surface callback errors in the caller's thread
            failures.append(e)
            kill_all()
        finally:
            pipe.close()
        collected[name] = b"".join(chunks)

    def feed(pipe: IO[bytes], payload: bytes) -> None:
        # If the process stops reading early, its exit status tells the story.
        with suppress(BrokenPipeError):
            pipe.write(payload)
        with suppress(BrokenPipeError):
            pipe.close()

    readers: list[tuple[str, IO[bytes] | None, _Stream]] = [("out", procs[-1].stdout, out)]
    readers += [(f"err{i}", p.stderr, err) for i, p in enumerate(procs)]
    threads = [
        threading.Thread(target=pump, args=(name, pipe, stream), daemon=True)
        for name, pipe, stream in readers
        if pipe is not None
    ]
    if procs[0].stdin is not None:
        threads.append(threading.Thread(target=feed, args=(procs[0].stdin, data or b""), daemon=True))
    if timer is not None:
        timer.start()
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        returncodes = [p.wait() for p in procs]
    except BaseException:
        # Ctrl-C reaches the terminal's foreground group, which a timed call has left,
        # so its processes would outlive us. Untimed stages got the signal themselves.
        if grouped:
            kill_all()
            for p in procs:
                with suppress(BaseException):
                    p.wait(timeout=5)
        raise
    finally:
        if timer is not None:
            timer.cancel()
    if failures:
        raise failures[0]
    if timed_out.is_set():
        raise subprocess.TimeoutExpired(list(stages[-1].argv), cast("float", timeout))
    err_bytes = b"".join(collected.get(f"err{i}", b"") for i in range(len(procs)))
    return returncodes[-1], collected.get("out", b""), err_bytes


# --- Command ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Command:
    """An executable on $PATH, optionally with pre-bound arguments.

    Example:
        molt.ls("-la")                    # run now, returns a Result
        molt.grep["py"]                   # bind args without running (I3)
        molt.git.status(short=True)       # attribute = bound subcommand: git status --short
        molt.ls() | molt.grep["py"]       # pipe (I7)

    Every public attribute name is a potential subcommand, so the fields are
    underscore-prefixed (like ``namedtuple._fields``) and read-only.

    See: python -m molt.examples subcommands
    """

    _name: str
    _path: str
    _bound: tuple[str, ...] = ()
    _opts: tuple[tuple[str, object], ...] = ()  # baked ``_`` options (molt.bake, @)

    def __getitem__(self, args: object) -> Command:
        """Bind arguments, returning a new inert Command. Nothing runs."""
        items = cast("tuple[object, ...]", args) if isinstance(args, tuple) else (args,)
        return replace(self, _bound=self._bound + tuple(_arg(a) for a in items))

    def __getattr__(self, name: str) -> Command:
        """Bind a subcommand: ``molt.git.cherry_pick`` is ``molt.git["cherry-pick"]``.

        Like module lookup (I1), ``_`` becomes ``-``. Underscore-prefixed names are
        reserved, so dunder probes (copy, pickle, ...) behave normally. Use ``cmd[...]``
        for a subcommand that really contains ``_``.
        """
        if name.startswith("_"):
            raise AttributeError(name)
        return self[name.replace("_", "-")]

    def __call__(
        self,
        *args: object,
        _in: Stdin = None,
        _out: Sink = None,
        _err: Sink = None,
        _append: bool | None = None,
        _cwd: str | os.PathLike[str] | None = None,
        _env: Mapping[str, str | None] | None = None,
        _timeout: float | None = None,
        _tty: bool | None = None,
        _check: CheckMode | None = None,
        _dry_run: bool | None = None,
        _trace: bool | None = None,
        _retry: int | Retry | None = None,
        _remote: object = None,
        _sudo: bool | str | None = None,
        _local: bool | None = None,
        **flags: object,
    ) -> Result:
        """Run the command to completion.

        Argv is ``path, *bound, *flags, *args``; keyword arguments become flags (I6).
        Options left as None fall back to baked options, then ``molt.options`` (I12).
        Every option has a runnable example: ``python -m molt.examples --covers _retry``.

        Args:
            *args: Positional arguments, converted with ``str``/``os.fspath``.
            _in: stdin. str, bytes or a Result is *data*; a path or file object is
                *read from*. Defaults to /dev/null.
            _out: Where stdout goes. None (default) captures it into the Result; a
                str/path writes a file; a file object is written to; a callable is
                called with each line as it arrives. Anything but None leaves
                ``Result.stdout`` empty.
            _err: Like ``_out`` for stderr; ``molt.STDOUT`` merges it into stdout.
            _append: Append to ``_out``/``_err`` files instead of truncating them.
            _cwd: Working directory for this process only.
            _env: Variables merged over the current environment for this process
                only; a None value removes that variable.
            _timeout: Seconds before the process is killed and
                ``subprocess.TimeoutExpired`` is raised.
            _tty: Inherit stdin/stdout/stderr and capture nothing, for
                interactive programs like vim, top or less.
            _check: What a non-zero exit does: raise ``molt.CommandError`` (True, the
                default), print the command and its stderr and return the Result
                (``"warn"``), or quietly return the Result (False).
            _dry_run: Print the command (shell-style, to stderr) instead of running
                it, returning an empty successful Result. ``MOLT_DRY_RUN=1`` turns
                this on for a whole script; ``_dry_run=False`` still runs one call.
            _trace: After it runs, print ``+ <command>  (0.42s, exit 0)`` to stderr,
                like ``set -x``; ``MOLT_TRACE=1`` does this for a whole script.
            _retry: Retry on failure: a number of retries, or ``molt.Retry(...)``
                for delay, backoff, which exit codes, and timeouts. ``_check``
                applies to the final attempt only.
            _remote: Run on another machine or container instead: a host such as
                ``"deploy@web1"``, a URL (``"docker://api"``,
                ``"kubectl://pod?namespace=x"``) or a transport. See ``molt.remote``.
            _sudo: Run as root (``True``) or as a user (``"deploy"``) via ``sudo -n``;
                with ``_tty`` sudo may prompt for a password. Works remotely too.
            _local: Run on this machine even inside a remote scope or under
                ``MOLT_HOST``, e.g. to read a local file the remote steps need.
            **flags: Keyword flags. Names starting with ``_`` are reserved for molt.

        Returns:
            The finished process as a ``Result``.

        Raises:
            TypeError: An unknown ``_`` option was passed.
            ValueError: ``_tty`` was combined with ``_in``/``_out``/``_err``.
            molt.CommandError: The exit code was non-zero (unless ``_check`` is False or ``"warn"``).
            subprocess.TimeoutExpired: ``_timeout`` elapsed; the process was killed.
        """
        if reserved := [k for k in flags if k.startswith("_")]:
            raise TypeError(f"unknown molt option(s): {', '.join(reserved)}")
        given = {
            "_in": _in,
            "_out": _out,
            "_err": _err,
            "_append": _append,
            "_cwd": _cwd,
            "_env": _env,
            "_timeout": _timeout,
            "_tty": _tty,
            "_check": _check,
            "_dry_run": _dry_run,
            "_trace": _trace,
            "_retry": _retry,
            "_remote": _remote,
            "_sudo": _sudo,
            "_local": _local,
        }
        return self._run(args, flags, {k: v for k, v in given.items() if v is not None})

    def _argv(
        self,
        args: tuple[object, ...] = (),
        flags: Mapping[str, object] | None = None,
        *,
        remote: bool = False,
    ) -> list[str]:
        # On a remote target, run the name as written: our local path means nothing there.
        argv = [self._name if remote else self._path, *self._bound]
        for key, value in (flags or {}).items():
            argv += _flag(key, value)
        return argv + [_arg(a) for a in args]

    def _run(
        self,
        args: tuple[object, ...],
        flags: Mapping[str, object],
        given: Mapping[str, object],
        on_start: OnStart | None = None,
    ) -> Result:
        o = merge(current(), dict(self._opts), given)
        return _execute([_stage(self._argv(args, flags, remote=_is_remote(o)), o)], o, on_start)

    # Operators (DESIGN.md §2): every operator except [], .attr and @ runs the command.

    def __gt__(self, path: str | os.PathLike[str]) -> Result:
        """``cmd > "f"``: run, writing stdout to a file. Same as ``cmd(_out=path)``."""
        if not isinstance(path, (str, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self(_out=path)

    def __rshift__(self, path: str | os.PathLike[str]) -> Result:
        """``cmd >> "f"``: run, appending stdout to a file. Same as ``cmd(_out=path, _append=True)``."""
        if not isinstance(path, (str, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self(_out=path, _append=True)

    def __lt__(self, path: str | os.PathLike[str]) -> Result:
        """``cmd < "f"``: run with stdin read from a file (a str is a *path* here, as in a shell)."""
        if not isinstance(path, (str, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self(_in=Path(path))

    def __matmul__(self, cwd: str | os.PathLike[str]) -> Command:
        """``cmd @ "dir"``: bind a working directory (inert). Same as ``molt.bake(cmd, _cwd=dir)``."""
        if not isinstance(cwd, (str, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return bake(self, _cwd=cwd)

    def __or__(self, other: Command | Pipeline) -> Pipeline:
        """``cmd | cmd``: bind a streaming Pipeline (inert). Same as ``molt.pipe(a, b)``."""
        if not isinstance(other, (Command, Pipeline)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return pipe(self, other)

    def __iter__(self) -> Iterator[str]:
        """``for line in cmd``: run, yielding stdout lines as they arrive. Same as ``molt.stream(cmd)``."""
        return stream(self)

    def __ror__(self, data: str | bytes | os.PathLike[str]) -> Result:
        """``"text" | cmd`` / ``Path("f") | cmd``: run with data (or a file) as stdin. Same as ``cmd(_in=data)``."""
        if not isinstance(data, (str, bytes, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self(_in=data)

    def __repr__(self) -> str:
        """Show the name, bound args and resolved path."""
        bound = "".join(f" {a}" for a in self._bound)
        opts = "".join(f" {k}={v!r}" for k, v in self._opts)
        return redact(f"<molt.Command {self._name}{bound}{opts} -> {self._path}>")


@dataclass(frozen=True, slots=True)
class Pipeline:
    """Commands connected by OS pipes, built with ``|`` and run when called.

    Every stage runs concurrently (like a shell), so ``molt.yes | molt.head["-n", 3]``
    terminates and nothing is buffered between stages. The Result has the last
    stage's args, stdout and exit status (bash's default), and every stage's stderr.

    Example:
        count = molt.find[".", "-name", "*.py"] | molt.wc["-l"]
        count()                      # Result
        count > "count.txt"          # every Command operator works on a Pipeline
        for line in molt.tail["-f", "log"] | molt.grep["ERROR"]: ...

    See: python -m molt.examples piping
    """

    _stages: tuple[Command, ...]

    def __call__(
        self,
        *,
        _in: Stdin = None,
        _out: Sink = None,
        _err: Sink = None,
        _append: bool | None = None,
        _cwd: str | os.PathLike[str] | None = None,
        _env: Mapping[str, str | None] | None = None,
        _timeout: float | None = None,
        _check: CheckMode | None = None,
        _dry_run: bool | None = None,
        _trace: bool | None = None,
        _retry: int | Retry | None = None,
        _remote: object = None,
        _sudo: bool | str | None = None,
        _local: bool | None = None,
    ) -> Result:
        """Run every stage to completion.

        ``_in`` feeds the first stage, ``_out`` takes the last stage's stdout, ``_err``
        takes every stage's stderr; ``_cwd``/``_env`` apply to every stage on top of
        what each stage has baked (I12). See ``Command.__call__`` for each option.
        """
        given = {
            "_in": _in,
            "_out": _out,
            "_err": _err,
            "_append": _append,
            "_cwd": _cwd,
            "_env": _env,
            "_timeout": _timeout,
            "_check": _check,
            "_dry_run": _dry_run,
            "_trace": _trace,
            "_retry": _retry,
            "_remote": _remote,
            "_sudo": _sudo,
            "_local": _local,
        }
        return self._run((), {}, {k: v for k, v in given.items() if v is not None})

    def _run(
        self,
        args: tuple[object, ...],
        flags: Mapping[str, object],
        given: Mapping[str, object],
        on_start: OnStart | None = None,
    ) -> Result:
        del args, flags  # pipelines take no arguments; bind them on the stages
        scope = current()
        stages = [
            _stage(c._argv(remote=_is_remote(so := merge(scope, dict(c._opts), given))), so) for c in self._stages
        ]
        return _execute(stages, merge(scope, given), on_start)

    def __or__(self, other: Command | Pipeline) -> Pipeline:
        """``pipeline | cmd``: a longer Pipeline (inert)."""
        if not isinstance(other, (Command, Pipeline)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return pipe(self, other)

    def __ror__(self, data: str | bytes | os.PathLike[str]) -> Result:
        """``"text" | pipeline``: run with data (or a file) as the first stage's stdin."""
        if not isinstance(data, (str, bytes, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self(_in=data)

    def __gt__(self, path: str | os.PathLike[str]) -> Result:
        """``pipeline > "f"``: run, writing the last stage's stdout to a file."""
        if not isinstance(path, (str, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self(_out=path)

    def __rshift__(self, path: str | os.PathLike[str]) -> Result:
        """``pipeline >> "f"``: run, appending the last stage's stdout to a file."""
        if not isinstance(path, (str, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self(_out=path, _append=True)

    def __lt__(self, path: str | os.PathLike[str]) -> Result:
        """``pipeline < "f"``: run with the first stage's stdin read from a file."""
        if not isinstance(path, (str, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self(_in=Path(path))

    def __iter__(self) -> Iterator[str]:
        """``for line in pipeline``: stream the last stage's stdout lines as they arrive."""
        return stream(self)

    def __repr__(self) -> str:
        """Show the stages, shell-style."""
        return "<molt.Pipeline " + " | ".join(" ".join((c._name, *c._bound)) for c in self._stages) + ">"


def pipe(*parts: Command | Pipeline) -> Pipeline:
    """Connect commands (or pipelines) with OS pipes; ``a | b`` is shorthand (I11).

    Raises:
        ValueError: Fewer than two stages.

    See: python -m molt.examples piping
    """
    stages = tuple(c for part in parts for c in (part._stages if isinstance(part, Pipeline) else (part,)))
    if len(stages) < 2:
        raise ValueError("a pipeline needs at least two commands")
    return Pipeline(stages)


class Job:
    """A command running in the background; from ``molt.spawn``.

    Use it as a context manager to guarantee cleanup: the process (and anything it
    started) is killed when the block exits, even on an exception. Jobs still
    running at interpreter exit are killed too.

    See: python -m molt.examples spawn
    """

    def __init__(self, target: Command | Pipeline, args: tuple[object, ...], flags: Mapping[str, object]) -> None:
        """Use ``molt.spawn``."""
        self._procs: list[subprocess.Popen[bytes]] = []
        self._started = threading.Event()
        self._result: Result | None = None
        self._error: BaseException | None = None
        self._killed = False
        opts = {k: v for k, v in flags.items() if k.startswith("_")}
        if unknown := sorted(opts.keys() - OPTION_NAMES):
            raise TypeError(f"unknown molt option(s): {', '.join(unknown)}")
        self._check = opts.pop("_check", None)
        cmd_flags = {k: v for k, v in flags.items() if not k.startswith("_")}
        given = {**opts, "_check": False, "_spawned": True}

        def on_start(procs: list[subprocess.Popen[bytes]]) -> None:
            self._procs.extend(procs)
            self._started.set()

        def work() -> None:
            try:
                self._result = target._run(args, cmd_flags, given, on_start=on_start)
            except BaseException as e:  # re-raised by wait()
                self._error = e
            finally:
                self._started.set()

        self._thread = threading.Thread(target=contextvars.copy_context().run, args=(work,), daemon=True)
        _live_jobs.add(self)
        self._thread.start()

    @property
    def running(self) -> bool:
        """Whether the job hasn't finished yet."""
        return self._thread.is_alive()

    @property
    def pids(self) -> list[int]:
        """Process ids, one per pipeline stage (empty under dry run or a fake)."""
        self._started.wait(5)
        return [p.pid for p in self._procs]

    def wait(self, timeout: float | None = None) -> Result:
        """Wait for the job to finish and return its Result.

        ``_check`` (from ``spawn`` or scopes; on by default) applies here, unless the
        job was killed with ``kill()``: an intentional kill isn't a failure.

        Raises:
            TimeoutError: Still running after ``timeout`` seconds.
            molt.CommandError: The job failed (unless ``_check`` is False or ``"warn"``).
        """
        self._thread.join(timeout)
        if self._thread.is_alive():
            raise TimeoutError(f"job still running after {timeout}s")
        _live_jobs.discard(self)
        if self._error is not None:
            raise self._error
        result = cast("Result", self._result)
        check = self._check if self._check is not None else current().get("_check")
        return result if self._killed else _checked(result, {"_check": check})

    def kill(self, grace: float = 3.0) -> Result:
        """Stop the job: SIGTERM its process groups, SIGKILL after ``grace`` seconds."""
        self._started.wait(5)
        self._killed = True
        alive = [p for p in self._procs if p.poll() is None]
        for p in alive:
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(p.pid, signal.SIGTERM)
        deadline = time.monotonic() + grace
        for p in alive:
            try:
                p.wait(max(0.0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError, PermissionError):
                    os.killpg(p.pid, signal.SIGKILL)
        return self.wait()

    def __enter__(self) -> Self:
        """The job is already running."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Kill the job if it's still running; never leave it behind."""
        if self.running:
            self.kill()

    def __repr__(self) -> str:
        """Show the state and pids."""
        state = "running" if self.running else "done"
        return f"<molt.Job {state} pids={[p.pid for p in self._procs]}>"


_live_jobs: weakref.WeakSet[Job] = weakref.WeakSet()


@atexit.register
def _kill_leftover_jobs() -> None:  # pragma: no cover - runs at interpreter exit
    for job in list(_live_jobs):
        if job.running:
            job.kill(grace=1.0)


def spawn(target: Command | Pipeline, *args: object, **flags: object) -> Job:
    """Start ``target`` in the background and return a ``Job`` right away.

    Args and flags work like calling it; ``_`` options too (``_out=callback`` to
    watch output live). ``with`` guarantees cleanup (I3: calling still runs; this
    is just a call that doesn't wait).

    Example:
        with m.spawn(m.kubectl.port_forward["svc/api", "8080:80"]):
            m.curl("-fsS", "localhost:8080/health", _retry=5)
        # the port-forward is gone here, even if curl raised

    See: python -m molt.examples spawn
    """
    return Job(target, args, flags)


def parallel(targets: Iterable[Command | Pipeline], *, jobs: int = 8, **options: object) -> list[Result]:
    """Run many commands concurrently, at most ``jobs`` at a time; Results in input order.

    Like ``xargs -P`` or GNU parallel, in one line. ``_`` options apply to every
    command. By default the first failure kills the running commands, skips the
    rest and raises; with ``_check=False`` every Result is returned, failed or
    not, and ``_check="warn"`` also prints each failure.

    Example:
        pages = m.parallel((m.curl["-fsS", url] for url in urls), jobs=4, _retry=2)

    Raises:
        molt.CommandError: The first failure (unless ``_check`` is False or ``"warn"``).
        ValueError: ``jobs`` is less than 1.

    See: python -m molt.examples parallel
    """
    if unknown := sorted({k for k in options if k.startswith("_")} - OPTION_NAMES):
        raise TypeError(f"unknown molt option(s): {', '.join(unknown)}")
    mode = check_mode(options.get("_check", current().get("_check")))
    calls: list[tuple[Command | Pipeline, tuple[object, ...], Mapping[str, object]]] = [
        (t, (), options) for t in targets
    ]
    results, failure = _fan_out(calls, jobs=jobs, fail_fast=mode is True)
    if failure is not None:
        _checked(failure, {"_check": True})
    for result in results:
        _checked(result, {"_check": mode})  # "warn" prints each failure
    return results


Call = tuple["Command | Pipeline", tuple[object, ...], Mapping[str, object]]


def _fan_out(calls: list[Call], *, jobs: int, fail_fast: bool) -> tuple[list[Result], Result | None]:
    """Run calls concurrently (at most ``jobs``); Results in input order.

    With ``fail_fast``, the first failure kills the running calls and skips the
    rest; it's returned so the caller decides how to raise. Shared by
    ``parallel`` and host groups.
    """
    if jobs < 1:
        raise ValueError("jobs must be at least 1")
    results: list[Result | None] = [None] * len(calls)
    running: dict[int, Job] = {}
    lock = threading.Lock()
    failed = threading.Event()
    first_failure: list[Result] = []
    context = contextvars.copy_context()

    def run(index: int) -> None:
        if failed.is_set():
            return
        target, args, flags = calls[index]
        job = context.copy().run(spawn, target, *args, **{**flags, "_check": False})
        with lock:
            running[index] = job
        try:
            result = job.wait()
        finally:
            with lock:
                running.pop(index, None)
        results[index] = result
        if fail_fast and not result.ok:
            with lock:
                if failed.is_set():  # another failure got there first, or we were killed
                    return
                failed.set()
                first_failure.append(result)
                stragglers = list(running.values())
            for other in stragglers:
                other.kill(grace=1.0)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for future in [pool.submit(run, i) for i in range(len(calls))]:
            future.result()  # surface errors such as a missing cwd
    return [cast("Result", r) for r in results], (first_failure[0] if first_failure else None)


_DONE: Final = object()


def stream(target: Command | Pipeline, **options: object) -> Iterator[str]:
    """Run ``target``, yielding stdout lines as they arrive (I7).

    ``for line in cmd`` is shorthand. Leaving the loop early kills the process(es).
    ``_`` options (``_in``, ``_cwd``, ``_check``, ...) work as for a call, except
    ``_out``, which the stream owns. Scoped ``molt.options`` apply.

    Example:
        for line in molt.stream(molt.tail["-f", "app.log"]):
            if "ready" in line:
                break                # tail is killed here

    See: python -m molt.examples streaming
    """
    if unknown := sorted(options.keys() - OPTION_NAMES):
        raise TypeError(f"unknown molt option(s): {', '.join(unknown)}")
    if "_out" in options or "_tty" in options:
        raise TypeError("stream() owns stdout; _out and _tty can't be used")
    lines: queue.SimpleQueue[object] = queue.SimpleQueue()
    procs: list[subprocess.Popen[bytes]] = []
    outcome: list[BaseException] = []

    def work() -> None:
        try:
            target._run((), {}, {**options, "_out": lines.put}, on_start=procs.extend)
        except BaseException as e:
            outcome.append(e)
        finally:
            lines.put(_DONE)

    thread = threading.Thread(target=contextvars.copy_context().run, args=(work,), daemon=True)
    thread.start()
    finished = False
    try:
        while (item := lines.get()) is not _DONE:
            yield cast("str", item)
        finished = True
    finally:
        if not finished:
            for p in procs:
                if p.poll() is None:
                    p.kill()
        thread.join()
    if outcome:
        raise outcome[0]


def bake(cmd: Command, *args: object, **kwargs: object) -> Command:
    """Return ``cmd`` with arguments, flags and ``_`` options bound (inert, I3).

    Args and flags are appended to the bound argv (args first, so
    ``bake(molt.git, "status", short=True)`` is ``git status --short``); ``_``
    options become defaults for every call, overridable per call (I12).

    Example:
        repo = molt.bake(molt.git, C="~/src/molt")   # git -C ~/src/molt ...
        probe = molt.bake(molt.git, _check=False)    # failures come back as Results

    See: python -m molt.examples failures
    """
    opts = {k: v for k, v in kwargs.items() if k.startswith("_")}
    if unknown := sorted(opts.keys() - OPTION_NAMES):
        raise TypeError(f"unknown molt option(s): {', '.join(unknown)}")
    flags = [part for k, v in kwargs.items() if not k.startswith("_") for part in _flag(k, v)]
    merged = merge(dict(cmd._opts), opts)
    if (env := merged.get("_env")) is not None:
        merged["_env"] = freeze_env(env)
    return replace(
        cmd,
        _bound=cmd._bound + tuple(_arg(a) for a in args) + tuple(flags),
        _opts=tuple(merged.items()),
    )


def resolve(name: str, *, exact: bool = False) -> Command:
    """Find ``name`` on $PATH (I1).

    Python identifiers can't contain ``-``, so unless ``exact`` is set, ``foo_bar``
    falls back to ``foo-bar``.

    Raises:
        CommandNotFoundError: No matching executable is on $PATH.
    """
    unresolved = name if exact else name.replace("_", "-")  # CLI convention, as for lookups (I1)
    if current().get("_remote") is not None:
        # The program lives on the target; there's nothing to look up locally.
        return Command(unresolved, unresolved)
    candidates = (name,) if exact else (name, name.replace("_", "-"))
    for candidate in candidates:
        path = _backend.which(candidate) if _backend is not None else shutil.which(candidate)
        if path:
            return Command(candidate, path)
    if current().get("_dry_run"):
        # Nothing will run, so let a dry run preview tools this machine doesn't have.
        return Command(unresolved, unresolved)
    raise CommandNotFoundError(f"no executable named {name!r} on $PATH")
