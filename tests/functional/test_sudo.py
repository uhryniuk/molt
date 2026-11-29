"""sudo (T041): argv shape, env inside sudo, scopes, remote composition."""

import re

import pytest

import molt as m
from molt.testing import fake

SUDO = 'echo "$*" >> "$SUDO_LOG"; while [ "$1" != "--" ]; do shift; done; shift; exec "$@"'
SSH = 'while [ "$1" != "--" ]; do shift; done; shift; exec sh -c "$1"'


@pytest.fixture
def sudo_log(fake_bin, tmp_path, monkeypatch):
    fake_bin("sudo", SUDO)
    fake_bin("ssh", SSH)
    log = tmp_path / "sudo.log"
    monkeypatch.setenv("SUDO_LOG", str(log))
    return log


def test_argv_shapes():
    with fake() as sh:
        sh.on("sudo")
        for program in ("systemctl", "whoami", "env", "vim"):  # resolvable; sudo is what runs
            sh.on(program, optional=True)
        m.systemctl.restart("api", _sudo=True)
        m.whoami(_sudo="deploy")
        m.env(_sudo=True, _env={"A": "1", "GONE": None})
        m.vim("x", _sudo=True, _tty=True)
    assert [c.argv for c in sh.calls] == [
        ("sudo", "-n", "--", "systemctl", "restart", "api"),
        ("sudo", "-n", "-u", "deploy", "--", "whoami"),
        ("sudo", "-n", "--", "env", "-u", "GONE", "A=1", "env"),
        ("sudo", "--", "vim", "x"),  # with a terminal, sudo may prompt
    ]
    assert all(c.env == {} for c in sh.calls)  # env travels inside sudo, not around it


def test_runs_through_sudo_with_env_inside(sudo_log):
    r = m.sh("-c", 'echo "$A"', _sudo=True, _env={"A": "kept"})
    assert r.stdout == "kept\n"
    assert sudo_log.read_text().startswith("-n -- env A=kept ")  # then the resolved /path/to/sh


def test_scope_and_per_call_override(sudo_log):
    with m.options(sudo=True):
        m.true()
        m.true(_sudo=False)
    assert sudo_log.read_text().count("\n") == 1


def test_remote_sudo_composes_inside_the_ssh_string(sudo_log, capsys):
    with m.remote("web1"), m.options(trace=True):
        assert m.echo("hi", _sudo="www", _cwd="/").stdout == "hi\n"
    line = re.sub(r"\(\d+\.\d\ds,", "(T,", capsys.readouterr().err.strip())
    assert line == "+ [web1] cd / && sudo -n -u www -- echo hi  (T, exit 0)"


def test_pipelines_sudo_each_stage(sudo_log):
    assert (m.printf["b\\na\\n"] | m.sort)(_sudo=True).lines() == ["a", "b"]
    assert sudo_log.read_text().count("-n --") == 2


def test_dry_run_shows_sudo(capsys):
    with m.options(dry_run=True):
        m.apt_get.install("-y", "nginx", _sudo=True)
    assert capsys.readouterr().err == "[dry-run] sudo -n -- apt-get install -y nginx\n"


def test_resolved_programs_are_shown_by_name(capsys):
    with m.options(dry_run=True):
        m.sh("-c", "true", _sudo=True)  # sh resolves to an absolute path here
    assert capsys.readouterr().err == "[dry-run] sudo -n -- sh -c true\n"
