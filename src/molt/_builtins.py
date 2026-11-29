"""In-process builtins, exposed as ``molt.__builtin__``.

These mirror shell builtins that can't work as subprocesses (cd, export)
plus a few introspection helpers.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from pathlib import Path


def cd(path: str | os.PathLike[str] = "~") -> Path:
    """Change this process's working directory; returns the new one."""
    os.chdir(Path(path).expanduser())
    return Path.cwd()


def pwd() -> Path:
    """This process's working directory."""
    return Path.cwd()


def export(**variables: str) -> None:
    """Set environment variables for this process and every command it runs."""
    os.environ.update({k: str(v) for k, v in variables.items()})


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
