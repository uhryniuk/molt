"""Results: the outcome of a finished process, and the operators on it."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from molt._secrets import redact

if TYPE_CHECKING:
    from molt.command import Command, Pipeline


# Output is decoded as UTF-8 with surrogateescape: never raises, and invalid
# bytes survive a round trip through ``encode`` (I5).
ENCODING = "utf-8"
ERRORS = "surrogateescape"


def decode(data: bytes) -> str:
    """Decode process output losslessly."""
    return data.decode(ENCODING, ERRORS)


def encode(text: str) -> bytes:
    """Inverse of ``decode``: recovers the original bytes exactly."""
    return text.encode(ENCODING, ERRORS)


@dataclass(frozen=True, slots=True)
class Result:
    """Outcome of running an external command.

    Failed commands raise by default (I4); with ``_check=False`` the failure comes
    back as a Result: check ``ok`` or ``bool(result)``.

    See: python -m molt.examples run
    """

    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    captured: bool = True
    """False when stdout went elsewhere (``_out``, ``_tty``), so ``stdout`` is empty."""

    @property
    def ok(self) -> bool:
        """Whether the process exited with status 0."""
        return self.returncode == 0

    @property
    def command(self) -> str:
        """Basename of the program that ran, e.g. ``"ls"``."""
        return Path(self.args[0]).name

    @property
    def stdout_bytes(self) -> bytes:
        """The exact bytes the process wrote to stdout, even if they weren't UTF-8."""
        return encode(self.stdout)

    def lines(self) -> list[str]:
        """Stdout split into lines, without line endings."""
        return self.stdout.splitlines()

    def json(self) -> Any:  # noqa: ANN401 - JSON is untyped by nature
        """Parse stdout as JSON (for jq, gh, kubectl -o json, ...)."""
        return json.loads(self.stdout)

    def table(self, columns: Sequence[str] | None = None) -> list[dict[str, str]]:
        """Parse column-aligned stdout (``ps``, ``df``, ``docker ps``, ``kubectl get``, ...) into rows.

        Keys come from the header line, or from ``columns`` (renaming, in order).
        Multi-word headers ("Mounted on", "CONTAINER ID") and values with spaces
        ("Up 2 hours", "7 (2m ago)") are kept whole; empty cells are ``""``;
        rows stop at the first blank line, skipping footers. Values are strings.

        Example:
            for pod in m.kubectl.get.pods().table():
                if pod["STATUS"] != "Running": ...
        """
        from molt._table import parse_table

        return parse_table(self.stdout, columns)

    def save(self, path: str | os.PathLike[str], *, append: bool = False) -> Result:
        """Write the captured stdout (exact bytes) to a file; returns this Result.

        ``result > path`` and ``result >> path`` are shorthand for this.

        Raises:
            TypeError: stdout wasn't captured (it was redirected with ``_out`` or ``_tty``).
        """
        if not self.captured:
            raise TypeError(f"nothing to save: {self.command}'s stdout was redirected, not captured")
        with open(path, "ab" if append else "wb") as f:
            f.write(self.stdout_bytes)
        return self

    def __gt__(self, path: str | os.PathLike[str]) -> Result:
        """``result > "f"``: same as ``result.save(path)``."""
        if not isinstance(path, (str, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self.save(path)

    def __rshift__(self, path: str | os.PathLike[str]) -> Result:
        """``result >> "f"``: same as ``result.save(path, append=True)``."""
        if not isinstance(path, (str, os.PathLike)):  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return self.save(path, append=True)

    def __or__(self, other: Command | Pipeline) -> Result:
        """Pipe: run ``other`` with this result's stdout as its stdin (I7)."""
        from molt.command import Command, Pipeline  # circular import

        # Annotated for type checkers; still check at runtime for untyped callers.
        if isinstance(other, (Command, Pipeline)):  # pyright: ignore[reportUnnecessaryIsInstance]
            if not self.captured:
                raise TypeError(f"nothing to pipe: {self.command}'s stdout was redirected, not captured")
            return other(_in=self)
        if isinstance(other, Result):
            raise TypeError(
                f"right side of | already ran without input. Bind args with brackets (... | molt.{other.command}[...])"
                " and parenthesize redirections ((a() | b) >> 'file').",
            )
        return NotImplemented

    def __iter__(self) -> Iterator[str]:
        """``for line in result``: same as iterating ``result.lines()``."""
        return iter(self.lines())

    def __contains__(self, text: str) -> bool:
        """``"x" in result``: same as ``"x" in result.stdout``."""
        return text in self.stdout

    def __repr__(self) -> str:
        """Like the dataclass repr, with secrets redacted (``m.secret``)."""
        return redact(
            f"Result(args={self.args!r}, returncode={self.returncode!r}, stdout={self.stdout!r}, "
            f"stderr={self.stderr!r}, captured={self.captured!r})",
        )

    def __str__(self) -> str:
        """Stdout."""
        return self.stdout

    def __bool__(self) -> bool:
        """Same as ``ok``."""
        return self.ok
