"""MOLT_HOST and python -m molt.fleet (T042): unmodified scripts against hosts."""

import os
import subprocess
import sys

import pytest

import molt as m

# Stand-in ssh: logs the destination, fails for $FAIL_HOST, else runs the command locally.
SSH = r"""
dest=""; while [ "$1" != "--" ]; do dest="$1"; shift; done; shift
echo "$dest $1" >> "$SSH_LOG"
[ "$dest" = "$FAIL_HOST" ] && { echo "connection refused" >&2; exit 255; }
exec sh -c "$1"
"""

SCRIPT = """
import molt as m
print(m.echo("hello from", m.hostname(_local=True).ok and "the script").stdout, end="")
m.true(_check=True)
"""


@pytest.fixture
def env(fake_bin, tmp_path, monkeypatch):
    fake_bin("ssh", SSH)
    monkeypatch.setenv("SSH_LOG", str(tmp_path / "ssh.log"))
    (tmp_path / "script.py").write_text(SCRIPT)
    return tmp_path


def run(*args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, env=os.environ | env, check=False)


def test_molt_host_runs_an_unmodified_script_there(env):
    r = run(str(env / "script.py"), MOLT_HOST="deploy@web1")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "hello from the script\n"
    log = (env / "ssh.log").read_text().splitlines()
    assert log == ["deploy@web1 echo 'hello from' 'the script'", "deploy@web1 true"]  # hostname ran locally


def test_scopes_and_local_beat_molt_host(env, monkeypatch):
    monkeypatch.setenv("MOLT_HOST", "web1")
    with m.options(remote="web2"):
        m.true()
    m.true(_local=True)
    m.true()
    assert (env / "ssh.log").read_text().splitlines() == ["web2 true", "web1 true"]


def test_several_hosts_need_the_runner(monkeypatch):
    monkeypatch.setenv("MOLT_HOST", "web1,web2")
    with pytest.raises(ValueError, match=r"python -m molt.fleet web1,web2 script\.py"):
        m.true()


def test_fleet_runs_once_per_host_with_prefixed_output(env):
    r = run("-m", "molt.fleet", "web1,deploy@web22", str(env / "script.py"))
    assert r.returncode == 0, r.stderr
    assert sorted(r.stdout.splitlines()) == ["web1  | hello from the script", "web22 | hello from the script"]
    assert len((env / "ssh.log").read_text().splitlines()) == 4


def test_fleet_reports_failed_hosts(env):
    r = run("-m", "molt.fleet", "-j", "1", "good,bad", str(env / "script.py"), FAIL_HOST="bad")
    assert r.returncode == 1
    assert "good | hello from the script" in r.stdout
    assert "failed on 1 of 2 hosts: bad" in r.stderr
    assert "bad  | " in r.stderr  # the failing run's traceback, prefixed


def test_fleet_main_in_process(env, capfd, monkeypatch):
    from molt import fleet

    monkeypatch.setenv("FAIL_HOST", "bad")
    assert fleet.main(["web1", str(env / "script.py")]) == 0
    assert fleet.main(["-j", "2", "web1,bad", str(env / "script.py")]) == 1
    out, err = capfd.readouterr()
    assert out.count("web1 | hello from the script") == 2
    assert "failed on 1 of 2 hosts: bad" in err


def test_fleet_under_dry_run_runs_the_script_and_dry_runs_its_commands(env):
    r = run("-m", "molt.fleet", "-j", "1", "web1,web2", str(env / "script.py"), MOLT_DRY_RUN="1")
    assert r.returncode == 0, r.stderr
    assert "web1 | [dry-run] [web1] echo 'hello from' 'the script'" in r.stderr  # the script ran...
    assert "web2 | [dry-run] [web2] true" in r.stderr
    assert not (env / "ssh.log").exists()  # ...and nothing reached a host
