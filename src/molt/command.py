"""Commands: resolving names on $PATH, binding arguments, and running programs.

This is the only module that starts processes (see DESIGN.md, I2/I5/I6).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import cast

from molt.result import Result, decode, encode

Stdin = str | bytes | Result | None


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


def _stdin_bytes(data: Stdin) -> bytes | None:
    """Normalize ``_in`` to bytes; text is encoded losslessly (I5)."""
    if isinstance(data, Result):
        return data.stdout_bytes
    if isinstance(data, str):
        return encode(data)
    return data


def _arg(a: object) -> str:
    if isinstance(a, os.PathLike):
        return os.fsdecode(cast("os.PathLike[str] | os.PathLike[bytes]", a))
    return str(a)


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

    def __getitem__(self, args: object) -> Command:
        """Bind arguments, returning a new inert Command. Nothing runs."""
        items = cast("tuple[object, ...]", args) if isinstance(args, tuple) else (args,)
        return Command(self._name, self._path, self._bound + tuple(_arg(a) for a in items))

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
        _tty: bool = False,
        _check: bool = False,
        **flags: object,
    ) -> Result:
        """Run the command to completion.

        Argv is ``path, *bound, *flags, *args``; keyword arguments become flags (I6).

        Args:
            *args: Positional arguments, converted with ``str``/``os.fspath``.
            _in: Data for stdin (str, bytes or a Result). Defaults to /dev/null.
            _tty: Inherit stdin/stdout/stderr and capture nothing, for
                interactive programs like vim, top or less.
            _check: Raise ``CalledProcessError`` on a non-zero exit.
            **flags: Keyword flags. Names starting with ``_`` are reserved for molt.

        Returns:
            The finished process as a ``Result``.

        Raises:
            TypeError: An unknown ``_`` option was passed.
            ValueError: ``_in`` and ``_tty`` were both given.
            subprocess.CalledProcessError: ``_check`` was set and the exit code was non-zero.
        """
        if reserved := [k for k in flags if k.startswith("_")]:
            raise TypeError(f"unknown molt option(s): {', '.join(reserved)}")
        argv = [self._path, *self._bound]
        for key, value in flags.items():
            argv += _flag(key, value)
        argv += [_arg(a) for a in args]

        if _tty:
            if _in is not None:
                raise ValueError("_in and _tty are mutually exclusive")
            returncode = subprocess.run(argv, check=False).returncode
            result = Result(tuple(argv), returncode, "", "")
        else:
            data = _stdin_bytes(_in)
            proc = subprocess.run(
                argv,
                input=data,
                stdin=subprocess.DEVNULL if data is None else None,
                capture_output=True,
                check=False,
            )
            result = Result(tuple(argv), proc.returncode, decode(proc.stdout), decode(proc.stderr))
        if _check and not result.ok:
            raise subprocess.CalledProcessError(result.returncode, argv, result.stdout, result.stderr)
        return result

    def __repr__(self) -> str:
        """Show the name, bound args and resolved path."""
        bound = "".join(f" {a}" for a in self._bound)
        return f"<molt.Command {self._name}{bound} -> {self._path}>"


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
