"""m.parallel (T036): concurrent, ordered, fail-fast with _check."""

import subprocess
import time
from pathlib import Path

import pytest

import molt as m
from molt.testing import fake


def test_results_in_input_order_and_concurrent():
    start = time.monotonic()
    results = m.parallel((m.sh["-c", f"sleep 0.{3 - i}; echo {i}"] for i in range(3)), jobs=3)
    assert [r.stdout for r in results] == ["0\n", "1\n", "2\n"]
    assert time.monotonic() - start < 0.55  # ran together, not 0.6s in a row


def test_jobs_limits_concurrency():
    start = time.monotonic()
    m.parallel([m.sleep["0.2"]] * 4, jobs=2)
    assert time.monotonic() - start >= 0.39


def test_failures_are_collected_without_check():
    results = m.parallel([m.true, m.false, m.true], _check=False)
    assert [r.ok for r in results] == [True, False, True]


def test_failures_raise_by_default():
    with pytest.raises(m.CommandError):
        m.parallel([m.true, m.false])


def test_warn_reports_every_failure(capsys):
    results = m.parallel([m.false, m.true, m.false], _check="warn")
    assert [r.ok for r in results] == [False, True, False]
    assert capsys.readouterr().err == "molt: false failed (exit 1)\n" * 2


def test_check_fails_fast_and_kills_the_rest():
    start = time.monotonic()
    with pytest.raises(subprocess.CalledProcessError) as e:
        m.parallel([m.sleep["30"], m.sh["-c", "sleep 0.1; exit 3"], m.sleep["30"]], jobs=2, _check=True)
    assert e.value.returncode == 3
    assert time.monotonic() - start < 5  # the sleeps were killed, the queue skipped


def test_scoped_options_reach_every_command(tmp_path):
    with m.options(cwd=tmp_path, check=True):
        results = m.parallel([m.pwd, m.pwd])
        with pytest.raises(subprocess.CalledProcessError):
            m.parallel([m.true, m.false])
    assert all(Path(r.stdout.strip()).resolve() == tmp_path.resolve() for r in results)


def test_options_and_pipelines():
    results = m.parallel([m.cat, m.cat | m.tr["a-z", "A-Z"]], _in="hi\n")
    assert [r.stdout for r in results] == ["hi\n", "HI\n"]


def test_under_fake():
    with fake() as sh:
        sh.on("curl").calls(lambda c: c.args[-1].upper())
        results = m.parallel(m.curl["-fsS", u] for u in ["a", "b", "c"])
    assert [r.stdout for r in results] == ["A", "B", "C"]
    assert len(sh.calls) == 3


def test_errors():
    with pytest.raises(ValueError, match="at least 1"):
        m.parallel([m.true], jobs=0)
    with pytest.raises(TypeError, match="_nope"):
        m.parallel([m.true], _nope=1)
    assert m.parallel([]) == []
