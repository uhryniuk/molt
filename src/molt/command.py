"""Commands: resolving names on $PATH, binding arguments, and running programs.

This is the only module that starts processes (see DESIGN.md, I2/I5/I6).
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import threading
from collections.abc import Callable, Mapping
from contextlib import ExitStack, suppress
from dataclasses import dataclass, replace
from pathlib import Path
from typing import IO, Any, Final, Never, NoReturn, cast

from molt._options import OPTION_NAMES, current, freeze_env, merge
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


class CommandNotFoundError(AttributeError):
    """Raised when a name does not resolve to an executable on $PATH."""


def _flag(key: str, value: object) -> list[str]:
    """Map one keyword argument to argv flags (I6).

    ``n=5 -> ["-n", "5"]``, ``color="auto" -> ["--color=auto"]``, ``all=True -> ["--all"]``.
    """
    if value is False or value is None:
        return []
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
    """Process-level options shared by every execution path."""

    cwd: str | os.PathLike[str] | None = None
    env: dict[str, str] | None = None  # the full environment, or None to inherit
    timeout: float | None = None


def _environment(overrides: Mapping[str, str | None] | None) -> dict[str, str] | None:
    """Merge ``_env`` over os.environ; a None value removes the variable."""
    if overrides is None:
        return None
    env = dict(os.environ)
    for key, value in overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = str(value)
    return env


def _run(
    argv: list[str],
    stdin: int | IO[Any],
    data: bytes | None,
    out: _Stream,
    err: _Stream,
    proc_opts: _Proc,
) -> Result:
    if out.callback is None and err.callback is None:
        proc = subprocess.run(
            argv,
            stdin=None if data is not None else stdin,
            input=data,
            stdout=out.target,
            stderr=err.target,
            cwd=proc_opts.cwd,
            env=proc_opts.env,
            timeout=proc_opts.timeout,
            check=False,
        )
        returncode, out_bytes, err_bytes = proc.returncode, proc.stdout or b"", proc.stderr or b""
    else:
        returncode, out_bytes, err_bytes = _run_streaming(argv, stdin, data, out, err, proc_opts)

    for stream, raw in ((out, out_bytes), (err, err_bytes)):
        if stream.writeback is not None:
            _write_back(stream.writeback, raw)
    return Result(
        tuple(argv),
        returncode,
        decode(out_bytes) if out.captured else "",
        decode(err_bytes) if err.captured else "",
        captured=out.captured,
    )


def _run_streaming(
    argv: list[str],
    stdin: int | IO[Any],
    data: bytes | None,
    out: _Stream,
    err: _Stream,
    proc_opts: _Proc,
) -> tuple[int, bytes, bytes]:
    """Popen with a thread per pipe, so callbacks see lines as they arrive."""
    proc = subprocess.Popen(
        argv,
        stdin=stdin,
        stdout=out.target,
        stderr=err.target,
        cwd=proc_opts.cwd,
        env=proc_opts.env,
    )
    timed_out = threading.Event()

    def expire() -> None:
        timed_out.set()
        proc.kill()

    timer = threading.Timer(proc_opts.timeout, expire) if proc_opts.timeout is not None else None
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
            proc.kill()
        finally:
            pipe.close()
        collected[name] = b"".join(chunks)

    def feed(pipe: IO[bytes], payload: bytes) -> None:
        # If the process stops reading early, its exit status tells the story.
        with suppress(BrokenPipeError):
            pipe.write(payload)
        with suppress(BrokenPipeError):
            pipe.close()

    threads = [
        threading.Thread(target=pump, args=(name, pipe, stream), daemon=True)
        for name, pipe, stream in (("out", proc.stdout, out), ("err", proc.stderr, err))
        if pipe is not None
    ]
    if proc.stdin is not None:
        threads.append(threading.Thread(target=feed, args=(proc.stdin, data or b""), daemon=True))
    if timer is not None:
        timer.start()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    returncode = proc.wait()
    if timer is not None:
        timer.cancel()
    if failures:
        raise failures[0]
    if timed_out.is_set():
        raise subprocess.TimeoutExpired(argv, cast("float", proc_opts.timeout))
    return returncode, collected.get("out", b""), collected.get("err", b"")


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
        _check: bool | None = None,
        **flags: object,
    ) -> Result:
        """Run the command to completion.

        Argv is ``path, *bound, *flags, *args``; keyword arguments become flags (I6).
        Options left as None fall back to baked options, then ``molt.options`` (I12).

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
            _check: Raise ``CalledProcessError`` on a non-zero exit.
            **flags: Keyword flags. Names starting with ``_`` are reserved for molt.

        Returns:
            The finished process as a ``Result``.

        Raises:
            TypeError: An unknown ``_`` option was passed.
            ValueError: ``_tty`` was combined with ``_in``/``_out``/``_err``.
            subprocess.CalledProcessError: ``_check`` was set and the exit code was non-zero.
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
        }
        o = merge(current(), dict(self._opts), {k: v for k, v in given.items() if v is not None})
        _in, _out, _err = cast("Stdin", o.get("_in")), cast("Sink", o.get("_out")), cast("Sink", o.get("_err"))
        argv = [self._path, *self._bound]
        for key, value in flags.items():
            argv += _flag(key, value)
        argv += [_arg(a) for a in args]

        proc_opts = _Proc(
            cwd=cast("str | os.PathLike[str] | None", o.get("_cwd")),
            env=_environment(cast("Mapping[str, str | None] | None", o.get("_env"))),
            timeout=cast("float | None", o.get("_timeout")),
        )
        if o.get("_tty"):
            if (_in, _out, _err) != (None, None, None):
                raise ValueError("_tty is mutually exclusive with _in, _out and _err")
            returncode = subprocess.run(
                argv,
                cwd=proc_opts.cwd,
                env=proc_opts.env,
                timeout=proc_opts.timeout,
                check=False,
            ).returncode
            result = Result(tuple(argv), returncode, "", "", captured=False)
        else:
            with ExitStack() as stack:
                stdin, data = _plan_stdin(_in, stack)
                append = bool(o.get("_append"))
                out = _plan_sink(_out, append=append, stack=stack, err=False)
                err = _plan_sink(_err, append=append, stack=stack, err=True)
                result = _run(argv, stdin, data, out, err, proc_opts)
        if o.get("_check") and not result.ok:
            raise subprocess.CalledProcessError(result.returncode, argv, result.stdout, result.stderr)
        return result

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

    def __or__(self, other: Never) -> NoReturn:
        """``Command | Command`` is reserved for streaming pipelines (DESIGN.md §2).

        Typed as ``Never`` so type checkers reject it; at runtime it explains the fix.
        """
        raise TypeError(
            "Command | Command is reserved for streaming pipelines; call the left side to pipe its output: a() | b",
        )

    def __ror__(self, data: str | bytes | os.PathLike[str]) -> Result:
        """``"text" | cmd`` / ``Path("f") | cmd``: run with data (or a file) as stdin. Same as ``cmd(_in=data)``."""
        if not isinstance(data, (str, bytes, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self(_in=data)

    def __repr__(self) -> str:
        """Show the name, bound args and resolved path."""
        bound = "".join(f" {a}" for a in self._bound)
        opts = "".join(f" {k}={v!r}" for k, v in self._opts)
        return f"<molt.Command {self._name}{bound}{opts} -> {self._path}>"


def bake(cmd: Command, *args: object, **kwargs: object) -> Command:
    """Return ``cmd`` with arguments, flags and ``_`` options bound (inert, I3).

    Args and flags are appended to the bound argv (args first, so
    ``bake(molt.git, "status", short=True)`` is ``git status --short``); ``_``
    options become defaults for every call, overridable per call (I12).

    Example:
        repo = molt.bake(molt.git, C="~/src/molt")   # git -C ~/src/molt ...
        build = molt.bake(molt.make, _cwd="build", _check=True)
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
    candidates = (name,) if exact else (name, name.replace("_", "-"))
    for candidate in candidates:
        path = shutil.which(candidate)
        if path:
            return Command(candidate, path)
    raise CommandNotFoundError(f"no executable named {name!r} on $PATH")
