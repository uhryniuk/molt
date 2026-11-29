"""Trace mode (set -x): MOLT_TRACE=1, options(trace=True), _trace=True."""

import logging
import re
import subprocess

import pytest

import molt as m
from molt.testing import fake

inv = pytest.mark.invariant


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("MOLT_TRACE", raising=False)
    monkeypatch.delenv("MOLT_DRY_RUN", raising=False)


def traced(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return [re.sub(r"\(\d+\.\d\ds,", "(T,", line) for line in capsys.readouterr().err.splitlines()]


@inv("I12")
def test_per_call_and_scope(capsys):
    m.echo("quiet")
    m.echo("loud", _trace=True)
    with m.options(trace=True):
        m.false(_check=False)
        m.echo("not this", _trace=False)
    assert traced(capsys) == ["+ echo loud  (T, exit 0)", "+ false  (T, exit 1)"]


@inv("I12")
def test_env_var_traces_a_whole_script(monkeypatch, capsys):
    monkeypatch.setenv("MOLT_TRACE", "1")
    (m.printf["b\\na\\n"] | m.sort)()
    assert traced(capsys) == ["+ printf 'b\\na\\n' | sort  (T, exit 0)"]


def test_failures_and_timeouts_are_traced_then_raised(capsys):
    with m.options(trace=True):
        with pytest.raises(subprocess.CalledProcessError):
            m.false(_check=True)
        with pytest.raises(subprocess.TimeoutExpired):
            m.sleep(5, _timeout=0.1)
    assert traced(capsys) == ["+ false  (T, exit 1)", "+ sleep 5  (T, timed out)"]


def test_trace_shows_cwd_env_and_redirects(tmp_path, capsys):
    with m.options(trace=True):
        m.echo("x", _cwd=tmp_path, _env={"A": "1"}, _out=tmp_path / "f")
    assert traced(capsys) == [f"+ cd {tmp_path} && A=1 echo x > {tmp_path / 'f'}  (T, exit 0)"]


def test_trace_works_under_fake(capsys):
    with fake() as sh, m.options(trace=True):
        sh.on("kubectl").returns("ok\n")
        m.kubectl.apply(f="k8s/")
    assert traced(capsys) == ["+ kubectl apply -f k8s/  (T, exit 0)"]


def test_dry_run_wins_over_trace(capsys):
    with m.options(trace=True, dry_run=True):
        m.echo("x")
    assert traced(capsys) == ["[dry-run] echo x"]


def test_every_command_goes_to_the_molt_logger(caplog, capsys):
    with caplog.at_level(logging.DEBUG, logger="molt"):
        m.echo("logged")
    assert [r.getMessage().split("  (")[0] for r in caplog.records] == ["+ echo logged"]
    assert capsys.readouterr().err == ""  # logging alone doesn't print traces
