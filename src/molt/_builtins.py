"""In-process builtins, exposed as ``molt.__builtin__``.

These mirror shell builtins that can't work as subprocesses (cd, export)
plus a few introspection helpers.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path
from types import TracebackType
from typing import Self


class DirChange(Path):
    """The new working directory, returned by ``molt.cd``; ``with`` changes back on exit."""

    _previous: Path

    def __enter__(self) -> Self:
        """Already applied by ``molt.cd``; nothing to do."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Return to the directory that was current before ``molt.cd``."""
        os.chdir(self._previous)


def cd(path: str | os.PathLike[str] = "~") -> DirChange:
    """Change this process's working directory (I8).

    Applies immediately; as a context manager it changes back on exit, even on
    error. Like ``contextlib.chdir`` this changes the whole process. For a
    thread-safe alternative use ``molt.options(cwd=...)`` or ``_cwd=``.

    Example:
        with molt.cd("/tmp"):
            molt.ls()

    See: python -m molt.examples cd_export
    """
    previous = Path.cwd()
    os.chdir(Path(path).expanduser())
    change = DirChange(Path.cwd())
    change._previous = previous
    return change


def pwd() -> Path:
    """This process's working directory."""
    return Path.cwd()


def _set_environ(variables: Mapping[str, str | None]) -> None:
    for key, value in variables.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = str(value)


class EnvChange:
    """Returned by ``molt.export``; ``with`` restores the previous values on exit."""

    def __init__(self, variables: Mapping[str, str | None]) -> None:
        self._previous = {key: os.environ.get(key) for key in variables}
        _set_environ(variables)

    def __enter__(self) -> Self:
        """Already applied by ``molt.export``; nothing to do."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Restore each variable to its previous value (or unset it)."""
        _set_environ(self._previous)


def export(**variables: str | None) -> EnvChange:
    """Set (or, with None, unset) environment variables for this process (I8).

    Applies immediately; as a context manager it restores the previous values
    on exit. Like ``cd``, this changes the whole process; for one command use
    ``_env=``, for a context-local default use ``molt.options(env=...)``.

    See: python -m molt.examples cd_export
    """
    return EnvChange(variables)


def env() -> dict[str, str]:
    """A copy of this process's environment."""
    return dict(os.environ)


def which(name: str) -> str | None:
    """Full path of ``name`` on $PATH, or None."""
    return shutil.which(name)


def path_executables() -> list[str]:
    """Names of every executable on $PATH (first match wins)."""
    seen: dict[str, None] = {}
    for d in os.environ.get("PATH", "").split(os.pathsep):
        try:
            entries = os.scandir(d)
        except OSError:
            continue
        with entries:
            for e in entries:
                try:
                    if e.name not in seen and e.is_file() and os.access(e.path, os.X_OK):
                        seen[e.name] = None
                except OSError:  # unreadable entries, e.g. macOS /usr/sbin/weakpass_edit
                    continue
    return list(seen)


# Builtins that can't work as subprocesses (they mutate this process), so
# `molt.<name>` resolves to them instead of anything on $PATH.
# (macOS ships a no-op /usr/bin/cd, for example.)
SHADOWED: dict[str, Callable[..., object]] = {"cd": cd, "export": export}
