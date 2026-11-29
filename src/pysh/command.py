from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass

from pysh.result import Result


class CommandNotFound(AttributeError):
    """Raised when a name does not resolve to an executable on $PATH."""


def _flag(key: str, value: object) -> list[str]:
    opt = f"-{key}" if len(key) == 1 else f"--{key.replace('_', '-')}"
    if value is True:
        return [opt]
    if value is False or value is None:
        return []
    return [opt, str(value)]


@dataclass(frozen=True, slots=True)
class Command:
    name: str
    path: str

    def __call__(self, *args: object, _check: bool = False, **flags: object) -> Result:
        argv = [self.path]
        for key, value in flags.items():
            argv += _flag(key, value)
        argv += [os.fspath(a) if isinstance(a, os.PathLike) else str(a) for a in args]
        proc = subprocess.run(argv, capture_output=True, text=True, check=False)
        result = Result(tuple(argv), proc.returncode, proc.stdout, proc.stderr)
        if _check and not result.ok:
            raise subprocess.CalledProcessError(proc.returncode, argv, proc.stdout, proc.stderr)
        return result

    def __repr__(self) -> str:
        return f"<pysh.Command {self.name} -> {self.path}>"


def resolve(name: str) -> Command:
    # Python identifiers can't contain '-', so try `foo_bar` then `foo-bar`.
    for candidate in (name, name.replace("_", "-")):
        path = shutil.which(candidate)
        if path:
            return Command(candidate, path)
    raise CommandNotFound(f"no executable named {name!r} on $PATH")
