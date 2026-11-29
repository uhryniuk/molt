"""Shared fixtures; marks tests by layer (unit/functional/e2e) from their directory."""

from __future__ import annotations

import os
import stat
from collections.abc import Callable
from pathlib import Path

import pytest

from molt import Result

TESTS = Path(__file__).parent
LAYERS = ("unit", "functional", "e2e")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        rel = Path(item.path).relative_to(TESTS)
        if rel.parts[0] in LAYERS:
            item.add_marker(getattr(pytest.mark, rel.parts[0]))


@pytest.fixture
def fake_bin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Path]:
    """Return a factory that puts executable scripts in a dir prepended to PATH."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")

    def make(name: str, body: str = 'echo "$0"') -> Path:
        p = bindir / name
        p.write_text(f"#!/bin/sh\n{body}\n")
        p.chmod(p.stat().st_mode | stat.S_IXUSR)
        return p

    return make


def make_result(stdout: str = "", returncode: int = 0, args: tuple[str, ...] = ("/bin/fake",)) -> Result:
    """Build a Result without running anything (for unit tests)."""
    return Result(args, returncode, stdout, "")
