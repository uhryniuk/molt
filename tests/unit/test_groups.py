"""Host groups (T039), tested with the fake: every call records its host."""

import pytest

import molt as m
from molt.testing import Reply, fake


def test_runs_everywhere_and_keys_by_host():
    with fake() as sh:
        sh.on("uptime").calls(lambda c: f"{c.host} up\n")
        web = m.hosts("web1", "deploy@web2", "docker://api")
        result = web.uptime()
    assert list(result) == ["web1", "web2", "api"]
    assert result["web2"].stdout == "web2 up\n"
    assert result.ok
    assert bool(result)
    assert sorted(str(c.host) for c in sh.calls) == ["api", "web1", "web2"]
    assert str(result) == "web1 | web1 up\nweb2 | web2 up\napi  | api up\n"
    assert len(web) == 3
    assert repr(web) == "<molt.Group web1, web2, api>"


def test_subcommands_args_flags_and_options():
    with fake() as sh:
        sh.on("systemctl", "restart", "api")
        m.hosts("a", "b").systemctl.restart["api"](no_block=True, _cwd="/srv")
    assert {c.argv for c in sh.calls} == {("systemctl", "restart", "api", "--no-block")}
    assert {c.cwd for c in sh.calls} == {"/srv"}


def test_failures_are_collected_not_stopped():
    with fake() as sh:
        sh.on("deploy").calls(lambda c: None if c.host != "b" else Reply(stderr="disk full\n", returncode=2))
        result = m.hosts("a", "b", "c").deploy(_check=False)
    assert not result.ok
    assert list(result.failed) == ["b"]
    assert len(sh.calls) == 3  # c still ran
    assert repr(result) == "<molt.GroupResult a: exit 0, b: exit 2, c: exit 0>"


def test_check_raises_after_all_hosts_ran():
    with fake() as sh:
        sh.on("deploy").calls(lambda c: Reply(stderr="first\nboom\n", returncode=1) if c.host == "b" else "")
        with pytest.raises(m.GroupError) as e:
            m.hosts("a", "b", "c").deploy(_check=True)
    assert str(e.value) == "failed on 1 of 3 hosts:\n  b: exit 1: boom"
    assert e.value.results["a"].ok
    assert len(sh.calls) == 3


def test_scoped_check_applies():
    with fake() as sh, m.options(check=True):
        sh.on("false").fails(1)
        with pytest.raises(m.GroupError):
            m.hosts("a")["false"]()


def test_hosts_accept_handles_and_reject_duplicate_labels():
    group = m.hosts(m.host("web1"), "docker://api")
    assert repr(group) == "<molt.Group web1, api>"
    with pytest.raises(ValueError, match="share a label: web1"):
        m.hosts("web1", "deploy@web1")


def test_reserved_attributes():
    group = m.hosts("a")
    with pytest.raises(AttributeError):
        _ = group._private
    with pytest.raises(AttributeError):
        _ = group.git._private


def test_failures_raise_after_every_host_by_default():
    with fake() as sh:
        sh.on("deploy").calls(lambda c: None if c.host != "b" else Reply(stderr="disk full\n", returncode=2))
        with pytest.raises(m.GroupError, match="b: exit 2: disk full"):
            m.hosts("a", "b", "c").deploy()
    assert len(sh.calls) == 3  # never stops halfway


def test_warn_prints_the_failed_hosts(capsys):
    with fake() as sh:
        sh.on("deploy").calls(lambda c: None if c.host != "b" else Reply(stderr="disk full\n", returncode=2))
        result = m.hosts("a", "b").deploy(_check="warn")
    assert list(result.failed) == ["b"]
    assert capsys.readouterr().err == "molt: failed on 1 of 2 hosts:\n  b: exit 2: disk full\n"
