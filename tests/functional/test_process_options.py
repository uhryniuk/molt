"""I5: per-call _cwd, _env and _timeout."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

import molt

inv = pytest.mark.invariant


@inv("I5")
def test_cwd_is_per_call(tmp_path):
    before = Path.cwd()
    r = molt.pwd(_cwd=tmp_path)
    assert Path(r.stdout.strip()).resolve() == tmp_path.resolve()
    assert Path.cwd() == before


@inv("I5")
def test_cwd_missing_directory_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        molt.pwd(_cwd=tmp_path / "nope")


@inv("I5")
def test_env_merges_over_environment(monkeypatch):
    monkeypatch.setenv("MOLT_KEEP", "kept")
    monkeypatch.setenv("MOLT_DROP", "dropped")
    r = molt.env(_env={"MOLT_NEW": "new", "MOLT_DROP": None})
    lines = r.lines()
    assert "MOLT_NEW=new" in lines
    assert "MOLT_KEEP=kept" in lines
    assert not any(line.startswith("MOLT_DROP=") for line in lines)
    assert "MOLT_NEW" not in os.environ
    assert os.environ["MOLT_DROP"] == "dropped"


@inv("I5")
def test_timeout_kills_and_raises():
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        molt.sleep(5, _timeout=0.2)
    assert time.monotonic() - start < 3


@inv("I5")
def test_timeout_with_streaming_callback():
    lines: list[str] = []
    script = "import time; print('tick', flush=True); time.sleep(5)"
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        molt.cmd(sys.executable)("-c", script, _out=lines.append, _timeout=0.5)
    assert lines == ["tick"]
    assert time.monotonic() - start < 3


@inv("I5")
def test_timeout_not_hit():
    assert molt.true(_timeout=5).ok
    assert molt.true(_timeout=5, _out=lambda _line: None).ok


@inv("I5")
def test_options_apply_to_tty(tmp_path, capfd):
    r = molt.pwd(_tty=True, _cwd=tmp_path)
    assert r.ok
    assert Path(capfd.readouterr().out.strip()).resolve() == tmp_path.resolve()


def test_fake_allow_runs_real_programs():
    from molt.testing import fake

    with fake() as sh:
        sh.allow("printf", "sort")
        sh.on("uniq").calls(lambda c: "".join(dict.fromkeys(c.stdin.splitlines(True))))
        r = (molt.printf["b\\na\\nb\\n"] | molt.sort | molt.uniq)()
    assert r.lines() == ["a", "b"]
    assert [c.program for c in sh.calls] == ["printf", "sort", "uniq"]
    assert sh.calls[1].stdin == "b\na\nb\n"
