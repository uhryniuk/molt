from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from molt.command import Command


@dataclass(frozen=True, slots=True)
class Result:
    """Outcome of running an external command."""

    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def command(self) -> str:
        return Path(self.args[0]).name

    def lines(self) -> list[str]:
        return self.stdout.splitlines()

    def json(self) -> Any:
        """Parse stdout as JSON (for jq, gh, kubectl -o json, ...)."""
        return json.loads(self.stdout)

    def parse(self, parser: str | None = None) -> Any:
        """Parse stdout into structured data with `jc` (pip install 'molt[structured]').

        `parser` defaults to the command name, e.g. "ps", "df", "dig".
        Pass it explicitly for subcommands/files: "git_log", "hosts", ...
        """
        try:
            import jc
        except ImportError as e:
            raise ImportError("Result.parse() needs jc: uv add 'molt[structured]'") from e
        return jc.parse(parser or self.command.replace("-", "_"), self.stdout, quiet=True)

    def __or__(self, other: Command) -> Result:
        from molt.command import Command

        if isinstance(other, Command):
            return other(_in=self)
        if isinstance(other, Result):
            raise TypeError(
                "right side of | already ran; bind args with brackets instead: "
                f"... | molt.{other.command}[...]"
            )
        return NotImplemented

    def __str__(self) -> str:
        return self.stdout

    def __bool__(self) -> bool:
        return self.ok
