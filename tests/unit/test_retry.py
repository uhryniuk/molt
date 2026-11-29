"""Retries (T033): faked, so attempts are deterministic and instant."""

import re
import subprocess

import pytest

import molt as m
from molt.testing import fake

inv = pytest.mark.invariant
FAST = m.Retry(times=3, delay=0)


def test_retries_until_success():
    with fake() as sh:
        rule = sh.on("curl").fails(7).then.fails(7).then.returns("ok\n")
        r = m.curl("https://x", _retry=FAST)
    assert (r.ok, r.stdout, len(rule.hits)) == (True, "ok\n", 3)


def test_gives_up_after_times_retries():
    with fake() as sh:
        rule = sh.on("curl").fails(7)
        r = m.curl("x", _retry=m.Retry(times=2, delay=0), _check=False)
    assert (r.returncode, len(rule.hits)) == (7, 3)


def test_int_shorthand(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr("time.sleep", sleeps.append)
    with fake() as sh:
        sh.on("curl").fails(1)
        with pytest.raises(m.CommandError):  # the final attempt's failure is what's checked
            m.curl("x", _retry=2)
    assert sleeps == [1.0, 2.0]  # default delay 1s, backoff x2


def test_only_listed_exit_codes_retry():
    with fake() as sh:
        rule = sh.on("curl").fails(22).then.returns("never\n")
        r = m.curl("x", _retry=m.Retry(times=3, delay=0, on=frozenset({7, 28})), _check=False)
    assert (r.returncode, len(rule.hits)) == (22, 1)


@inv("I4")
def test_check_applies_to_the_final_attempt_only():
    with fake() as sh:
        sh.on("curl").fails(7).then.returns("ok\n")
        assert m.curl("x", _retry=FAST, _check=True).ok
    with fake() as sh:
        sh.on("curl").fails(7)
        with pytest.raises(subprocess.CalledProcessError):
            m.curl("x", _retry=m.Retry(times=1, delay=0), _check=True)


def test_timeouts_retry_unless_disabled():
    timeout = subprocess.TimeoutExpired(["curl"], 1)
    with fake() as sh:
        rule = sh.on("curl").raises(timeout).then.returns("ok\n")
        assert m.curl("x", _retry=FAST).ok
    assert len(rule.hits) == 2
    with fake() as sh:
        sh.on("curl").raises(timeout)
        with pytest.raises(subprocess.TimeoutExpired):
            m.curl("x", _retry=m.Retry(times=3, delay=0, timeouts=False))
    with fake() as sh:
        sh.on("curl").raises(timeout)
        with pytest.raises(subprocess.TimeoutExpired):
            m.curl("x", _retry=m.Retry(times=1, delay=0))


@inv("I12")
def test_scope_and_per_call_override():
    with fake() as sh, m.options(retry=FAST):
        rule = sh.on("curl", "x").fails(7).then.returns("ok\n")
        once = sh.on("curl", "y").fails(7).then.returns("ok\n")
        assert m.curl("x").ok
        assert not m.curl("y", _retry=0, _check=False).ok  # per call beats scope; 0 retries
    assert (len(rule.hits), len(once.hits)) == (2, 1)


def test_trace_shows_every_attempt(capsys):
    with fake() as sh, m.options(trace=True):
        sh.on("curl").fails(7).then.returns()
        m.curl("x", _retry=FAST)
    lines = [re.sub(r"\(\d+\.\d\ds,", "(T,", line) for line in capsys.readouterr().err.splitlines()]
    assert lines == ["+ curl x  (T, exit 7)", "+ curl x  (T, exit 0)"]


def test_pipelines_retry_as_a_whole():
    with fake() as sh:
        sh.on("producer").returns("data\n")
        sh.on("consumer").fails(1).then.calls(lambda c: c.stdin.upper())
        r = (m.producer | m.consumer)(_retry=FAST)
    assert r.stdout == "DATA\n"


def test_bad_retry_value():
    with fake() as sh:
        sh.on("curl", optional=True)
        with pytest.raises(TypeError, match=r"int or molt\.Retry"):
            m.curl(_retry="3")  # type: ignore[arg-type]


def test_dry_run_does_not_retry(capsys):
    with m.options(dry_run=True):
        m.false(_retry=FAST)
    assert capsys.readouterr().err.count("[dry-run]") == 1
