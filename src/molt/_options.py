"""Scoped defaults for process options (I12).

Precedence, highest first: per-call ``_option`` > baked into the Command
(``molt.bake``, ``cmd @ dir``) > innermost ``molt.options(...)`` scope.
``_env`` layers merge instead of replacing each other.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from contextvars import ContextVar, Token
from types import MappingProxyType, TracebackType
from typing import Self, cast

OPTION_NAMES = frozenset({"_in", "_out", "_err", "_append", "_cwd", "_env", "_timeout", "_tty", "_check"})

_EMPTY: Mapping[str, object] = MappingProxyType({})
_SCOPE: ContextVar[Mapping[str, object]] = ContextVar("molt.options", default=_EMPTY)


def merge(*layers: Mapping[str, object]) -> dict[str, object]:
    """Combine option layers, later ones winning; ``_env`` mappings are merged."""
    merged: dict[str, object] = {}
    for layer in layers:
        for key, value in layer.items():
            previous = merged.get(key)
            if key == "_env" and previous is not None and value is not None:
                merged[key] = {**_as_dict(previous), **_as_dict(value)}
            else:
                merged[key] = value
    return merged


def _as_dict(env: object) -> dict[str, str | None]:
    """``_env`` may be a Mapping or (when baked) a tuple of pairs."""
    if isinstance(env, Mapping):
        return dict(cast("Mapping[str, str | None]", env))
    return dict(cast("tuple[tuple[str, str | None], ...]", env))


def freeze_env(env: object) -> tuple[tuple[str, str | None], ...]:
    """A hashable form of ``_env`` for storing on a frozen Command."""
    return tuple(_as_dict(env).items())


def current() -> Mapping[str, object]:
    """The options in effect for this context (thread / asyncio task)."""
    return _SCOPE.get()


class Scope:
    """Returned by ``molt.options``; already applied, and undone by ``with``."""

    def __init__(self, layer: Mapping[str, object]) -> None:
        self._token: Token[Mapping[str, object]] = _SCOPE.set(MappingProxyType(merge(_SCOPE.get(), layer)))

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        _SCOPE.reset(self._token)


def options(
    *,
    check: bool | None = None,
    cwd: str | os.PathLike[str] | None = None,
    env: Mapping[str, str | None] | None = None,
    timeout: float | None = None,
) -> Scope:
    """Set default process options for the current context.

    Applies immediately (handy at the top of a script); as a context manager it
    is undone on exit. Context-local, so threads and asyncio tasks don't leak
    into each other, unlike ``molt.cd``/``molt.export``, which change the process.

    Example:
        with molt.options(check=True, cwd="build"):
            molt.make()          # raises on failure, runs in ./build

    Args:
        check: Raise ``CalledProcessError`` on non-zero exits.
        cwd: Working directory for commands.
        env: Variables merged over the environment (None removes one).
        timeout: Seconds before commands are killed.
    """
    layer = {"_check": check, "_cwd": cwd, "_env": env, "_timeout": timeout}
    return Scope({k: v for k, v in layer.items() if v is not None})
