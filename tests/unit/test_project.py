"""Project-level guarantees that back several invariants."""

import tomllib
from pathlib import Path

import pytest

import molt as m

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


def test_every_option_is_registered_everywhere():
    """Drift check: an _option accepted somewhere must be accepted everywhere.

    OPTION_NAMES gates bake/spawn/parallel/stream; a call parameter missing from
    it once made `_sudo` work per call but fail in bake (T041).
    """
    import inspect

    from molt._options import OPTION_NAMES, options
    from molt.command import Command, Pipeline

    call = {p for p in inspect.signature(Command.__call__).parameters if p.startswith("_")}
    assert call == set(OPTION_NAMES)
    pipeline = {p for p in inspect.signature(Pipeline.__call__).parameters if p.startswith("_")}
    assert pipeline <= set(OPTION_NAMES)
    assert {"_" + p for p in inspect.signature(options).parameters} <= set(OPTION_NAMES)


def test_sudo_and_local_work_through_bake_spawn_and_parallel():
    from molt.testing import fake

    with fake() as sh:
        sh.on("sudo")
        sh.on("true", optional=True)
        m.bake(m.true, _sudo=True)()
        m.spawn(m.true, _sudo=True).wait()
        m.parallel([m.true], _sudo=True, _local=True)
    assert [c.program for c in sh.calls] == ["sudo", "sudo", "sudo"]
