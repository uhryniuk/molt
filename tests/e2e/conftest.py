"""Run examples/ as real scripts, the way a user would."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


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
