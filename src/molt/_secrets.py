"""Secrets: values molt passes to processes but never shows (T034).

Redaction is by *value*: ``m.secret(token)`` registers the string, and every
place molt displays a command (dry run, trace, logging, exceptions, reprs)
scrubs registered values out, so it survives f-strings like
``f"Authorization: Bearer {token}"``.
"""

from __future__ import annotations

import threading

MASK = "***"

_lock = threading.Lock()
_values: set[str] = set()


class Secret(str):
    """A str whose value molt redacts everywhere it shows commands.

    See: python -m molt.examples secret
    """

    __slots__ = ()

    def __repr__(self) -> str:
        """Never show the value, even in a debugger or a log of the object."""
        return f"Secret({MASK!r})"


def secret(value: str) -> Secret:
    """Mark ``value`` as secret: commands still receive it, molt never prints it.

    Example:
        token = m.secret(os.environ["DEPLOY_TOKEN"])
        m.curl(url, H=f"Authorization: Bearer {token}")   # trace shows Bearer ***

    See: python -m molt.examples secret
    """
    if value:
        with _lock:
            _values.add(str(value))
    return Secret(value)


def redact(text: str) -> str:
    """Replace every registered secret value in ``text`` with ``***``."""
    if not _values:
        return text
    with _lock:
        values = sorted(_values, key=len, reverse=True)  # longest first: no partial leaks
    for value in values:
        text = text.replace(value, MASK)
    return text


def redact_all(items: tuple[str, ...] | list[str]) -> list[str]:
    """``redact`` each item, e.g. an argv for an exception message."""
    return [redact(i) for i in items]
