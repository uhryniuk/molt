from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass

from pysh.result import Result

Stdin = str | bytes | Result | None


class CommandNotFound(AttributeError):
    """Raised when a name does not resolve to an executable on $PATH."""


def _flag(key: str, value: object) -> list[str]:
    """n=5 -> ["-n", "5"];  color="auto" -> ["--color=auto"];  all=True -> ["--all"]."""
    if value is False or value is None:
        return []
    if len(key) == 1:
        return [f"-{key}"] if value is True else [f"-{key}", str(value)]
    opt = f"--{key.replace('_', '-')}"
    return [opt] if value is True else [f"{opt}={value}"]


def _arg(a: object) -> str:
    return os.fspath(a) if isinstance(a, os.PathLike) else str(a)


@dataclass(frozen=True, slots=True)
class Command:
    """An executable on $PATH, optionally with pre-bound arguments.

    pysh.ls("-la")           # run now
    pysh.grep["py"]          # bind args, don't run (use on the right of |)
    pysh.ls() | pysh.grep["py"]
    """

    name: str
    path: str
    bound: tuple[str, ...] = ()

    def __getitem__(self, args: object) -> Command:
        if not isinstance(args, tuple):
            args = (args,)
        return Command(self.name, self.path, self.bound + tuple(_arg(a) for a in args))

    def __call__(
        self,
        *args: object,
        _in: Stdin = None,
        _tty: bool = False,
        _check: bool = False,
        **flags: object,
    ) -> Result:
        """Run the command.

        _in:    stdin data (str/bytes/Result). Default: /dev/null.
        _tty:   attach to the terminal (stdin/stdout/stderr inherited, nothing
                captured) for interactive programs like vim, top, less.
        _check: raise CalledProcessError on non-zero exit.
        """
        if reserved := [k for k in flags if k.startswith("_")]:
            raise TypeError(f"unknown pysh option(s): {', '.join(reserved)}")
        argv = [self.path, *self.bound]
        for key, value in flags.items():
            argv += _flag(key, value)
        argv += [_arg(a) for a in args]

        if isinstance(_in, Result):
            _in = _in.stdout
        if isinstance(_in, bytes):
            _in = _in.decode()

        if _tty:
            if _in is not None:
                raise ValueError("_in and _tty are mutually exclusive")
            returncode = subprocess.run(argv, check=False).returncode
            result = Result(tuple(argv), returncode, "", "")
        else:
            proc = subprocess.run(
                argv,
                input=_in,
                stdin=subprocess.DEVNULL if _in is None else None,
                capture_output=True,
                text=True,
                check=False,
            )
            result = Result(tuple(argv), proc.returncode, proc.stdout, proc.stderr)
        if _check and not result.ok:
            raise subprocess.CalledProcessError(
                result.returncode, argv, result.stdout, result.stderr
            )
        return result

    def __repr__(self) -> str:
        bound = "".join(f" {a}" for a in self.bound)
        return f"<pysh.Command {self.name}{bound} -> {self.path}>"


def resolve(name: str, *, exact: bool = False) -> Command:
    # Python identifiers can't contain '-', so try `foo_bar` then `foo-bar`
    # (unless exact, as with pysh["name"]).
    candidates = (name,) if exact else (name, name.replace("_", "-"))
    for candidate in candidates:
        path = shutil.which(candidate)
        if path:
            return Command(candidate, path)
    raise CommandNotFound(f"no executable named {name!r} on $PATH")
