"""pysh: every executable on $PATH, importable as a Python attribute.

    import pysh
    pysh.ls("-la")                # runs `ls -la`, returns a Result
    pysh.__builtin__.cd("/tmp")    # pysh's own in-process builtins
"""

from __future__ import annotations

from pysh import _builtins as __builtin__
from pysh.command import Command, CommandNotFound, resolve
from pysh.result import Result

__all__ = ["Command", "CommandNotFound", "Result", "__builtin__"]


def __getattr__(name: str) -> Command:
    # PEP 562: called only for names not found on the module normally.
    if name.startswith("__"):
        raise AttributeError(name)
    return resolve(name)


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__builtin__.path_executables()))
