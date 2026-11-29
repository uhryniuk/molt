"""Project-level guarantees that back several invariants."""

import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
inv = pytest.mark.invariant


@inv("I9")
def test_zero_dependencies_and_no_extras():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert meta["project"]["dependencies"] == []
    assert "optional-dependencies" not in meta["project"]


@inv("I2", "I5", "I6")
def test_processes_only_started_from_command_module():
    starters = ("subprocess.run", "Popen", "os.system", "os.exec", "os.spawn")
    users = {p.name for p in (ROOT / "src" / "molt").glob("*.py") if any(s in p.read_text() for s in starters)}
    assert users == {"command.py"}
