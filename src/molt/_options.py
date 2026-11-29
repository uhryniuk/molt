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
from typing import Literal, Self, cast

OPTION_NAMES = frozenset(
    {
        "_in",
        "_out",
        "_err",
        "_append",
        "_cwd",
        "_env",
        "_timeout",
        "_tty",
        "_check",
        "_dry_run",
        "_trace",
        "_retry",
        "_remote",
        "_sudo",
        "_local",
    },
)

CheckMode = bool | Literal["warn"]


def check_mode(value: object) -> CheckMode:
    """Resolve ``_check``: unset (None) means True, so failures raise by default (I4)."""
    if value is None:
        return True
    if isinstance(value, bool):
        return value
    if value == "warn":
        return "warn"
    raise ValueError(f'_check takes True, False or "warn", not {value!r}')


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
    """The options in effect for this context (thread / asyncio task).

    ``MOLT_DRY_RUN=1``, ``MOLT_TRACE=1`` and ``MOLT_HOST=web1`` in the environment
    are the lowest layer of all, so a whole script can be dry-run, traced or run
    against a host without touching its code.
    """
    scope = _SCOPE.get()
    from_env: dict[str, object] = {
        opt: True for var, opt in _ENV_SWITCHES.items() if opt not in scope and _truthy(os.environ.get(var))
    }
    if "_remote" not in scope and (target := os.environ.get("MOLT_HOST", "").strip()):
        if "," in target:
            raise ValueError(
                f"MOLT_HOST names several hosts ({target}); run the script once per host with: "
                f"python -m molt.fleet {target} script.py",
            )
        from_env["_remote"] = target
    return MappingProxyType({**scope, **from_env}) if from_env else scope


_ENV_SWITCHES = {"MOLT_DRY_RUN": "_dry_run", "MOLT_TRACE": "_trace"}


def _truthy(value: str | None) -> bool:
    return (value or "").lower() not in ("", "0", "false", "no")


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
    check: bool | Literal["warn"] | None = None,
    cwd: str | os.PathLike[str] | None = None,
    env: Mapping[str, str | None] | None = None,
    timeout: float | None = None,
    dry_run: bool | None = None,
    trace: bool | None = None,
    retry: object = None,
    remote: object = None,
    sudo: bool | str | None = None,
) -> Scope:
    """Set default process options for the current context.

    Applies immediately (handy at the top of a script); as a context manager it
    is undone on exit. Context-local, so threads and asyncio tasks don't leak
    into each other, unlike ``molt.cd``/``molt.export``, which change the process.
    Each one has a runnable example: ``python -m molt.examples --covers "options(retry)"``.

    Example:
        with molt.options(check=False, cwd="build"):
            molt.make()          # a failure is returned as a Result; runs in ./build

    Args:
        check: What a failed command does: raise ``molt.CommandError`` (True, the
            default), print its stderr and return the Result (``"warn"``), or just
            return the Result (False).
        cwd: Working directory for commands.
        env: Variables merged over the environment (None removes one).
        timeout: Seconds before commands are killed.
        dry_run: Print commands instead of running them (``MOLT_DRY_RUN=1`` does
            this for a whole script).
        trace: Print each command with its duration and exit status after it runs,
            like ``set -x`` (``MOLT_TRACE=1`` does this for a whole script).
        retry: Retry failing commands: a number of retries or ``molt.Retry(...)``.
        remote: Run commands on another machine or container (see ``molt.remote``).
        sudo: Run commands as root (``True``) or as a user (``"deploy"``).

    See: python -m molt.examples failures
    """
    layer = {
        "_check": check,
        "_cwd": cwd,
        "_env": env,
        "_timeout": timeout,
        "_dry_run": dry_run,
        "_trace": trace,
        "_retry": retry,
        "_remote": remote,
        "_sudo": sudo,
    }
    return Scope({k: v for k, v in layer.items() if v is not None})
