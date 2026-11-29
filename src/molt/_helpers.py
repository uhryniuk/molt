"""Scripting helpers that don't fit "run a command": glob (T031), require (T032)."""

from __future__ import annotations

import glob as _glob
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import cast

from molt._options import current
from molt.command import CommandNotFoundError, resolve


class NoMatchError(FileNotFoundError):
    """``m.glob`` matched nothing (like bash's ``failglob``).

    See: python -m molt.examples globbing
    """


class MissingToolError(RuntimeError):
    """``m.require`` found tools missing or too old; the message lists all of them.

    See: python -m molt.examples require
    """


def glob(
    pattern: str | os.PathLike[str],
    *,
    hidden: bool = False,
    missing_ok: bool = False,
) -> list[str]:
    """Expand a glob explicitly, since molt never runs a shell to do it (I2).

    Sorted, ``**`` matches any depth, and relative patterns are resolved against the
    scoped ``molt.options(cwd=...)`` if any, so they agree with where commands run.

    Example:
        m.rm(*m.glob("build/**/*.o"))

    Raises:
        NoMatchError: Nothing matched and ``missing_ok`` isn't set.

    See: python -m molt.examples globbing
    """
    text = os.fspath(pattern)
    root = current().get("_cwd")
    root_dir = os.fspath(cast("str | os.PathLike[str]", root)) if root is not None and not os.path.isabs(text) else None
    matches = sorted(_glob.glob(text, root_dir=root_dir, recursive=True, include_hidden=hidden))
    if not matches and not missing_ok:
        raise NoMatchError(f"no files match {text!r}" + (f" in {root_dir}" if root_dir else ""))
    return matches


# --- require ----------------------------------------------------------------------

# How to ask a tool its version, when `<tool> --version` isn't it.
VERSION_ARGS: dict[str, tuple[str, ...]] = {
    "kubectl": ("version", "--client"),
    "go": ("version",),
    "java": ("-version",),
    "helm": ("version", "--short"),
    "terraform": ("version",),
}

_SPEC = re.compile(r"^\s*([^\s<>=!]+)\s*(?:(>=|<=|==|!=|>|<)\s*([\w.]+))?\s*$")
_VERSION = re.compile(r"(\d+(?:\.\d+)+)")
_OPS: dict[str, Callable[[tuple[int, ...], tuple[int, ...]], bool]] = {
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
}


def _parse(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in version.split(".") if p.isdigit())


def require(*specs: str) -> dict[str, str | None]:
    """Fail fast unless every tool exists (and is new enough), before doing anything.

    Specs are ``"docker"`` or ``"kubectl>=1.28"`` (``>= <= == != > <``). Versions
    come from ``<tool> --version`` (or a known probe, see ``VERSION_ARGS``). Under
    dry run only existence is checked; under ``molt.testing.fake()`` the probes are
    faked like any other command.

    Example:
        m.require("git", "docker", "kubectl>=1.28")

    Returns:
        Each tool's detected version (None when no version was asked for).

    Raises:
        MissingToolError: Listing every missing tool and every failed version check.
        ValueError: A spec isn't understood.

    See: python -m molt.examples require
    """
    problems: list[str] = []
    found: dict[str, str | None] = {}
    for spec in specs:
        match = _SPEC.match(spec)
        if match is None:
            raise ValueError(f"can't parse requirement {spec!r} (try 'tool' or 'tool>=1.2')")
        name, op, wanted = match.groups()
        try:
            cmd = resolve(name, exact=True)
        except CommandNotFoundError:
            problems.append(f"{name}: not found")
            continue
        found[name] = None
        if op is None or current().get("_dry_run"):
            continue
        probe = cmd(*VERSION_ARGS.get(Path(name).name, ("--version",)), _timeout=15, _check=False)
        detected = _VERSION.search(probe.stdout + probe.stderr)
        if detected is None:
            problems.append(f"{name}: couldn't determine its version (needs {op}{wanted})")
            continue
        found[name] = detected.group(1)
        have, need = _parse(detected.group(1)), _parse(wanted)
        width = max(len(have), len(need))  # 1.0 == 1: pad with zeros before comparing
        if not _OPS[op](have + (0,) * (width - len(have)), need + (0,) * (width - len(need))):
            problems.append(f"{name}: {detected.group(1)} found, {op}{wanted} required")
    if problems:
        raise MissingToolError("requirements not met:\n  " + "\n  ".join(problems))
    return found
