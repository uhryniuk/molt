"""Shared fixtures; marks tests by layer (unit/functional/e2e) from their directory."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from molt import Result

pytest_plugins = ["pytester"]

TESTS = Path(__file__).parent
ROOT = TESTS.parent
LAYERS = ("unit", "functional", "e2e", "integration")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        path = Path(item.path)
        if path.is_relative_to(ROOT / "examples"):
            item.add_marker(pytest.mark.unit)  # example tests fake every command: no processes
        elif path.is_relative_to(TESTS) and (layer := path.relative_to(TESTS).parts[0]) in LAYERS:
            item.add_marker(getattr(pytest.mark, layer))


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


@pytest.fixture
def run_example() -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(name: str, *args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
        env = os.environ | {"PYTHONPATH": os.pathsep.join(filter(None, [str(ROOT), os.environ.get("PYTHONPATH")]))}
        return subprocess.run(
            [sys.executable, "-m", f"examples.{name}", *args],
            capture_output=True,
            text=True,
            env=env,
            cwd=cwd,
            check=False,
            stdin=subprocess.DEVNULL,
        )

    return run
