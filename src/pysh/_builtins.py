"""In-process builtins, exposed as ``pysh.__builtin__``.

These mirror shell builtins that can't work as subprocesses (cd, export)
plus a few introspection helpers.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from pathlib import Path


def cd(path: str | os.PathLike[str] = "~") -> Path:
    os.chdir(Path(path).expanduser())
    return Path.cwd()


def pwd() -> Path:
    return Path.cwd()


def export(**vars: str) -> None:
    os.environ.update({k: str(v) for k, v in vars.items()})


def env() -> dict[str, str]:
    return dict(os.environ)


def which(name: str) -> str | None:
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
                if e.name not in seen and e.is_file() and os.access(e.path, os.X_OK):
                    seen[e.name] = None
    return list(seen)


# Builtins that can't work as subprocesses (they mutate this process), so
# `pysh.<name>` resolves to them instead of anything on $PATH.
# (macOS ships a no-op /usr/bin/cd, for example.)
SHADOWED: dict[str, Callable[..., object]] = {"cd": cd, "export": export}
