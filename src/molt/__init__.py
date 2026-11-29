"""molt: every executable on $PATH, importable as a Python attribute.

import molt
molt.ls("-la")                # runs `ls -la`, returns a Result
molt.cd("/tmp")                # cd/export are in-process builtins
molt.__builtin__.pwd()         # all builtins live here
molt["python3.12"]("-V")       # any name, even non-identifiers
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from importlib.metadata import version as _version
from types import ModuleType

from molt import _builtins as __builtin__
from molt.command import Command, CommandNotFoundError, resolve
from molt.result import Result

__version__: str = _version("python-molt")
__all__ = ["Command", "CommandNotFoundError", "Result", "__builtin__"]


def __getattr__(name: str) -> Command | Callable[..., object]:
    """Resolve ``molt.<name>`` to a builtin or an executable on $PATH (I1, I8).

    PEP 562: only called for names not found on the module normally.
    """
    if name.startswith("__"):
        raise AttributeError(name)
    if name in __builtin__.SHADOWED:
        return __builtin__.SHADOWED[name]
    return resolve(name)


def __dir__() -> list[str]:
    """Module attributes plus every executable on $PATH, for tab completion."""
    return sorted(set(globals()) | set(__builtin__.path_executables()))


class _MoltModule(ModuleType):
    # Modules can't define __getitem__ at module level, so swap the class.
    def __getitem__(self, name: str) -> Command | Callable[..., object]:
        """Look up a command by its exact name: molt["python3.12"], molt["["]."""
        if name in __builtin__.SHADOWED:
            return __builtin__.SHADOWED[name]
        return resolve(name, exact=True)


sys.modules[__name__].__class__ = _MoltModule
