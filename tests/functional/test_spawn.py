"""Background jobs (T035): m.spawn() and guaranteed cleanup."""

import os
import subprocess
import time

import pytest

import molt as m
from molt.testing import fake


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def gone(pid: int, within: float = 3) -> bool:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        if not alive(pid):
            return True
        time.sleep(0.02)
    return False


def test_returns_immediately_and_waits():
    start = time.monotonic()
    job = m.spawn(m.sh["-c", "sleep 0.3; echo done"])
    assert job.running
    assert time.monotonic() - start < 0.25
    r = job.wait()
    assert (r.ok, r.stdout, job.running) == (True, "done\n", False)


def test_with_block_kills_the_job_and_its_children():
    child: list[str] = []
    with m.spawn(m.sh["-c", "sleep 30 & echo $!; wait"], _out=child.append) as job:
        while not child:
            time.sleep(0.01)
        [pid] = job.pids
    assert gone(pid)
    assert gone(int(child[0]))  # the grandchild, killed via the process group
    assert not job.running


def test_exception_in_the_block_still_cleans_up():
    def body() -> int:
        with m.spawn(m.sleep[30]) as job:
            pid = job.pids[0]
            raise RuntimeError(pid)

    with pytest.raises(RuntimeError) as e:
        body()
    assert gone(e.value.args[0])


def test_kill_is_not_a_failure_even_with_check():
    job = m.spawn(m.sleep[30], _check=True)
    r = job.kill()
    assert r.returncode < 0  # terminated by a signal
    assert not job.running


def test_check_applies_on_wait():
    with pytest.raises(subprocess.CalledProcessError):
        m.spawn(m.false, _check=True).wait()
    with m.options(check=True):
        job = m.spawn(m.false)
    with m.options(check=True), pytest.raises(subprocess.CalledProcessError):
        job.wait()
    assert not m.spawn(m.false).wait().ok


def test_wait_timeout():
    with m.spawn(m.sleep[30]) as job, pytest.raises(TimeoutError):
        job.wait(timeout=0.05)


def test_live_output_and_args():
    lines: list[str] = []
    job = m.spawn(m.printf, "a\\nb\\n", _out=lines.append)
    assert job.wait().stdout == ""
    assert lines == ["a", "b"]


def test_pipelines_spawn():
    assert m.spawn(m.yes | m.head["-n", "2"]).wait().lines() == ["y", "y"]


def test_errors_surface_on_wait(tmp_path):
    with pytest.raises(TypeError, match="_nope"):
        m.spawn(m.echo, _nope=1)
    job = m.spawn(m.echo, _cwd=tmp_path / "missing")
    with pytest.raises(FileNotFoundError):
        job.wait()


def test_fake_and_dry_run_finish_immediately(capsys):
    with fake() as sh:
        sh.on("server").returns("up\n")
        job = m.spawn(m.server, port=8080)
        assert job.wait().stdout == "up\n"
        assert job.pids == []
    assert sh.calls[0].args == ("--port=8080",)
    with m.options(dry_run=True):
        assert m.spawn(m.sleep[30]).wait().ok
    assert "[dry-run] sleep 30" in capsys.readouterr().err


def test_repr():
    job = m.spawn(m.true)
    job.wait()
    assert repr(job).startswith("<molt.Job done pids=[")


def test_kill_escalates_to_sigkill():
    import sys

    stubborn = (
        "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('ready', flush=True); time.sleep(30)"
    )
    ready: list[str] = []
    job = m.spawn(m.cmd(sys.executable)["-c", stubborn], _out=ready.append)
    while not ready:
        time.sleep(0.01)
    start = time.monotonic()
    r = job.kill(grace=0.2)
    assert r.returncode == -9
    assert time.monotonic() - start < 3


def test_with_block_after_the_job_finished():
    with m.spawn(m.true) as job:
        job.wait()
    assert not job.running
