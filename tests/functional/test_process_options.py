"""I5: per-call _cwd, _env and _timeout."""

import contextlib
import os
import signal
import subprocess
import sys
import threading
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


# A child that starts a grandchild (sharing its stdout pipe), records both pids, then waits.
TREE = """
import os, subprocess, sys, time
g = subprocess.Popen(["sleep", "30"])
with open(sys.argv[1], "w") as f:
    f.write(f"{os.getpid()} {g.pid}")
time.sleep(30)
"""


def _pids(path: Path) -> list[int]:
    deadline = time.monotonic() + 5
    while not path.exists() or not path.read_text().strip():
        assert time.monotonic() < deadline, "the child never wrote its pids"
        time.sleep(0.02)
    return [int(p) for p in path.read_text().split()]


def _gone(pid: int, wait: float = 5.0) -> bool:
    """True once pid has exited (a zombie counts: it runs nothing and holds no pipe)."""
    deadline = time.monotonic() + wait
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], check=False, capture_output=True, text=True)
        if state.stdout.strip().startswith("Z"):
            return True
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)


def _reap(pids: list[int]) -> None:
    for pid in pids:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)


@inv("I4")
@pytest.mark.parametrize("streaming", [False, True], ids=["captured", "callback"])
def test_timeout_kills_the_whole_process_group(tmp_path, streaming):
    path = tmp_path / "pids"
    sink = (lambda _line: None) if streaming else None  # None: captured, the plain path
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        molt.cmd(sys.executable)("-c", TREE, path, _timeout=1, _out=sink)
    pids = _pids(path)
    try:
        assert time.monotonic() - start < 10  # the grandchild held stdout; we didn't wait on it
        assert all(_gone(pid) for pid in pids), "a process the command started outlived the timeout"
    finally:
        _reap(pids)


@inv("I4")
def test_pipeline_timeout_kills_what_its_stages_started(tmp_path):
    path = tmp_path / "pids"
    with pytest.raises(subprocess.TimeoutExpired):
        (molt.cmd(sys.executable)["-c", TREE, path] | molt.cat)(_timeout=1)
    pids = _pids(path)
    try:
        assert all(_gone(pid) for pid in pids)
    finally:
        _reap(pids)


@inv("I4")
def test_interrupt_during_a_timed_call_kills_the_group(tmp_path):
    # A timed call leaves the terminal's foreground group, so Ctrl-C reaches only us.
    path = tmp_path / "pids"
    timer = threading.Timer(1.0, os.kill, (os.getpid(), signal.SIGINT))
    timer.start()
    try:
        with pytest.raises(KeyboardInterrupt):
            molt.cmd(sys.executable)("-c", TREE, path, _timeout=30)
    finally:
        timer.cancel()
    pids = _pids(path)
    try:
        assert all(_gone(pid) for pid in pids)
    finally:
        _reap(pids)


@inv("I5")
def test_only_timed_calls_get_their_own_process_group():
    script = "import os; print(os.getpid(), os.getpgrp())"
    pid, group = map(int, molt.cmd(sys.executable)("-c", script).stdout.split())
    assert group == os.getpgrp()  # untimed: still in the foreground group, so Ctrl-C reaches it
    pid, group = map(int, molt.cmd(sys.executable)("-c", script, _timeout=30).stdout.split())
    assert group == pid  # timed: leads its own group
