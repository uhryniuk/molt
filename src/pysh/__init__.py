"""pysh: every executable on $PATH, importable as a Python attribute.

    import pysh
    pysh.ls("-la")                # runs `ls -la`, returns a Result
    pysh.cd("/tmp")                # cd/export are in-process builtins
    pysh.__builtin__.pwd()         # all builtins live here
    pysh["python3.12"]("-V")       # any name, even non-identifiers
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from types import ModuleType

from pysh import _builtins as __builtin__
from pysh.command import Command, CommandNotFound, resolve
from pysh.result import Result

__all__ = ["Command", "CommandNotFound", "Result", "__builtin__"]


def __getattr__(name: str) -> Command | Callable[..., object]:
    # PEP 562: called only for names not found on the module normally.
    if name.startswith("__"):
        raise AttributeError(name)
    if name in __builtin__.SHADOWED:
        return __builtin__.SHADOWED[name]
    return resolve(name)


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__builtin__.path_executables()))


class _PyshModule(ModuleType):
    # Modules can't define __getitem__ at module level, so swap the class.
    def __getitem__(self, name: str) -> Command | Callable[..., object]:
        """Look up a command by its exact name: pysh["python3.12"], pysh["["]."""
        if name in __builtin__.SHADOWED:
            return __builtin__.SHADOWED[name]
        return resolve(name, exact=True)


sys.modules[__name__].__class__ = _PyshModule
