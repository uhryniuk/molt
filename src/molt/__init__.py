"""molt: every executable on $PATH as a Python object, composed with operators.

Example:
    import molt

    molt.git.status(short=True)                  # git status --short
    molt.ls() | molt.grep["py"] > "py.txt"       # pipe, then redirect
    molt.make()                                  # raises molt.CommandError on failure
    if not molt.make("test", _check=False):      # or get the failure as a Result
        ...

See docs/DESIGN.md for the operator table and invariants.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from importlib.metadata import version as _version
from types import ModuleType

from molt import _builtins as __builtin__
from molt._helpers import MissingToolError, NoMatchError, glob, require
from molt._options import options
from molt._secrets import Secret, secret
from molt.command import (
    STDOUT,
    Command,
    CommandError,
    CommandNotFoundError,
    Job,
    Pipeline,
    Retry,
    bake,
    parallel,
    pipe,
    resolve,
    spawn,
    stream,
)
from molt.remote import Group, GroupError, GroupResult, Host, host, hosts, remote
from molt.result import Result

__version__: str = _version("python-molt")
__all__ = [
    "STDOUT",
    "Command",
    "CommandError",
    "CommandNotFoundError",
    "Group",
    "GroupError",
    "GroupResult",
    "Host",
    "Job",
    "MissingToolError",
    "NoMatchError",
    "Pipeline",
    "Result",
    "Retry",
    "Secret",
    "__builtin__",
    "bake",
    "cmd",
    "glob",
    "host",
    "hosts",
    "options",
    "parallel",
    "pipe",
    "remote",
    "require",
    "secret",
    "spawn",
    "stream",
]


def cmd(name: str) -> Command:
    """The executable named exactly ``name``, e.g. ``molt.cmd("python3.12")`` (I1).

    No ``_``→``-`` fallback and no builtins: ``molt.cmd("cd")`` is the program on
    $PATH, not ``molt.cd``. ``molt["name"]`` is shorthand for this (I11).

    Raises:
        CommandNotFoundError: No executable with that exact name is on $PATH.

    See: python -m molt.examples run
    """
    return resolve(name, exact=True)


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
    def __getitem__(self, name: str) -> Command:
        """Shorthand for ``molt.cmd(name)``: molt["python3.12"], molt["["]."""
        return cmd(name)


sys.modules[__name__].__class__ = _MoltModule
