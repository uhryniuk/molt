"""Remote execution (T037/T038): I14 with stand-in transports that really execute.

The fake `ssh` runs the forwarded string with a real `sh`, exactly as sshd would,
so quoting is tested end to end. The fake `docker`/`kubectl` run the argv after
their own options, like `exec` does.
"""

import re
import subprocess

import pytest

import molt as m
from molt.remote import Exec, Ssh, transport
from molt.testing import fake

inv = pytest.mark.invariant

SSH = 'echo "$*" >> "${REMOTE_LOG:-/dev/null}"; while [ "$1" != "--" ]; do shift; done; shift; exec sh -c "$1"'
DOCKER = 'shift; while case "$1" in -*) true;; *) false;; esac; do shift; done; shift; exec "$@"'
KUBECTL = 'while [ "$1" != "--" ]; do shift; done; shift; exec "$@"'


@pytest.fixture(autouse=True)
def transports(fake_bin, tmp_path, monkeypatch):
    fake_bin("ssh", SSH)
    fake_bin("docker", DOCKER)
    fake_bin("kubectl", KUBECTL)
    monkeypatch.setenv("REMOTE_LOG", str(tmp_path / "ssh.log"))
    return tmp_path / "ssh.log"


ARGS = ["$HOME", "*", "a;b", "`id`", "$(id)", "x > y", "it's", 'say "hi"', "back\\slash", ""]


@inv("I2", "I14")
@pytest.mark.parametrize("target", ["web1", "deploy@web1", "ssh://deploy@web1:2222", "docker://api", "kubectl://pod"])
def test_arguments_arrive_literally(target):
    with m.remote(target):
        assert m.printf("%s\\n", *ARGS).lines() == ARGS


@inv("I5", "I14")
@pytest.mark.parametrize("target", ["web1", "docker://api", "kubectl://pod?namespace=ns"])
def test_cwd_env_stdin_and_exit_status(target, tmp_path):
    with m.remote(target):
        assert m.pwd(_cwd=tmp_path).stdout.strip().endswith(tmp_path.name)
        r = m.sh("-c", 'echo "$A-${GONE:-unset}"', _env={"A": "1 2", "GONE": None})
        assert r.stdout == "1 2-unset\n"
        assert ("in\n" | m.cat).stdout == "in\n"
        assert m.sh("-c", "echo err >&2; exit 3").returncode == 3
        assert m.sh("-c", "echo err >&2; exit 3").stderr == "err\n"


@inv("I14")
def test_host_handle_and_with(transports):
    web = m.host("deploy@web1")
    assert web.echo("hi").stdout == "hi\n"
    assert web["printf"]("x").stdout == "x"
    with web:
        assert m.echo("scoped").stdout == "scoped\n"
    assert repr(web) == "<molt.Host web1>"
    assert "deploy@web1 --" in transports.read_text()


@inv("I12", "I14")
def test_per_call_override_and_no_local_lookup():
    with m.remote("web1"):
        assert m.surely_not_a_local_tool().returncode == 127  # looked up remotely, not here
        assert m.echo("there", _remote="docker://api").stdout == "there\n"
    with pytest.raises(m.CommandNotFoundError):
        _ = m.surely_not_a_local_tool


def test_command_as_exec_prefix():
    with m.remote(m.docker.exec["-i", "api"]):
        assert m.echo("via prefix").stdout == "via prefix\n"


def test_pipelines_run_each_stage_remotely():
    with m.remote("web1"):
        assert (m.printf["b\\na\\n"] | m.sort)().lines() == ["a", "b"]


@inv("I14")
def test_trace_and_dry_run_show_the_target_side(capsys, tmp_path):
    with m.remote("deploy@web1"), m.options(trace=True):
        m.echo("hi", _cwd=tmp_path, _env={"A": "1"})
    with m.remote("docker://api"), m.options(dry_run=True):
        m.git.pull()
    lines = [re.sub(r"\(\d+\.\d\ds,", "(T,", x) for x in capsys.readouterr().err.splitlines()]
    assert lines == [f"+ [web1] cd {tmp_path} && A=1 echo hi  (T, exit 0)", "[dry-run] [api] git pull"]


@inv("I13", "I14")
def test_fakes_see_the_target_side_command():
    with fake() as sh:
        sh.on("git", "pull").returns("Already up to date.\n")
        with m.remote("deploy@web1"):
            assert m.git.pull(_cwd="/srv").stdout == "Already up to date.\n"
    [call] = sh.calls
    assert (call.argv, call.host, call.cwd) == (("git", "pull"), "web1", "/srv")


def test_secrets_are_redacted_in_the_ssh_string(capsys):
    token = m.secret("remote-token-123")
    with m.remote("web1"), m.options(trace=True):
        m.echo(token)
    err = capsys.readouterr().err
    assert "remote-token-123" not in err
    assert "***" in err
    from molt import _secrets

    _secrets._values.clear()


def test_check_raises_with_the_target_command():
    with m.remote("web1"), pytest.raises(subprocess.CalledProcessError) as e:
        m.false(_check=True)
    assert e.value.cmd[0] == "ssh"


# transport parsing and argv shapes --------------------------------------------------


def test_parsing():
    assert transport("web1") == Ssh("web1")
    assert transport("ssh://deploy@web1:2222?identity=~/k") == Ssh("deploy@web1", 2222, "~/k")
    assert transport("deploy@web1", port=22, identity="k") == Ssh("deploy@web1", 22, "k")
    assert transport("docker://api") == Exec(("docker", "exec", "-i", "api"), "api")
    assert transport("podman://api") == Exec(("podman", "exec", "-i", "api"), "api")
    k = transport("kubectl://pod?namespace=ns&container=c&context=prod")
    assert k == Exec(("kubectl", "--context=prod", "exec", "-i", "pod", "-n", "ns", "-c", "c", "--"), "pod")
    ssh = Ssh("web1")
    assert transport(ssh) is ssh
    with pytest.raises(ValueError, match="unknown remote scheme"):
        transport("ftp://x")
    with pytest.raises(TypeError, match="expected a host"):
        transport(3)


def test_ssh_argv_shape():
    argv = Ssh("deploy@web1", 2222, "key", (("StrictHostKeyChecking", "no"),)).wrap(
        ("echo", "a b"), "/srv", (("A", "1"), ("B", None)), tty=True
    )
    assert argv[:2] == ["ssh", "-t"]
    assert "BatchMode=yes" in argv
    assert "ControlMaster=auto" in argv
    assert "StrictHostKeyChecking=no" in argv
    assert argv[-3:-1] == ["deploy@web1", "--"]
    assert argv[argv.index("-p") + 1] == "2222"
    assert argv[argv.index("-i") + 1] == "key"
    assert argv[-1] == "cd /srv && env -u B A=1 echo 'a b'"


def test_exec_tty_flag():
    argv = Exec(("docker", "exec", "-i", "api"), "api").wrap(("top",), None, (), tty=True)
    assert argv == ["docker", "exec", "-t", "-i", "api", "top"]


def test_host_reserves_underscore_attributes():
    with pytest.raises(AttributeError):
        _ = m.host("web1")._private


@inv("I14")
def test_locally_resolved_commands_run_by_name_remotely(transports):
    true = m.true  # resolved here, to an absolute local path
    assert true._path.startswith("/")
    assert true(_remote="web1").ok
    assert (m.printf["x"] | m.cat)(_remote="web1").stdout == "x"
    assert "-- true" in transports.read_text()
    assert m.cmd("/bin/echo")("abs", _remote="web1").stdout == "abs\n"  # an explicit path is the name


@inv("I14")
def test_group_over_real_quoting():
    result = m.hosts("web1", "deploy@web2").printf("%s\\n", *ARGS)
    assert result.ok
    assert all(r.lines() == ARGS for r in result.values())


# put / get (T040) ---------------------------------------------------------------

PAYLOAD = bytes(range(256)) * 64


@pytest.mark.parametrize("target", ["web1", "docker://api"])
def test_put_and_get_files_byte_exact(target, tmp_path):
    src = tmp_path / "app.bin"
    src.write_bytes(PAYLOAD)
    there = tmp_path / "remote" / "deep"
    web = m.host(target)

    web.put(src, f"{there}/")  # trailing slash keeps the name; parents created
    assert (there / "app.bin").read_bytes() == PAYLOAD
    web.put(src, str(there / "run.sh"), mode="755")
    assert (there / "run.sh").stat().st_mode & 0o777 == 0o755

    back = tmp_path / "back"
    web.get(str(there / "app.bin"), f"{back}/")
    assert (back / "app.bin").read_bytes() == PAYLOAD
    web.get(str(there / "app.bin"), back / "renamed.bin")
    assert (back / "renamed.bin").read_bytes() == PAYLOAD


def test_put_and_get_directories(tmp_path):
    src = tmp_path / "site"
    (src / "css").mkdir(parents=True)
    (src / "index.html").write_text("<h1>hi</h1>")
    (src / "css" / "a.css").write_text("a{}")
    web = m.host("web1")
    web.put(src, str(tmp_path / "remote" / "site"))
    assert (tmp_path / "remote" / "site" / "css" / "a.css").read_text() == "a{}"
    web.get(str(tmp_path / "remote" / "site"), tmp_path / "copy", recursive=True)
    assert (tmp_path / "copy" / "index.html").read_text() == "<h1>hi</h1>"


def test_transfer_works_inside_a_remote_scope(tmp_path):
    src = tmp_path / "f.txt"
    src.write_text("x")
    with m.remote("web1"):  # the local tar/cat side must stay local
        m.host("web2").put(tmp_path, str(tmp_path / "out"))
    assert (tmp_path / "out" / "f.txt").read_text() == "x"


def test_group_put_and_templated_get(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "conf").write_text("v=1")
    fleet = m.hosts("web1", "web2")
    result = fleet.put(tmp_path / "conf", str(tmp_path / "srv" / "conf"))
    assert list(result) == ["web1", "web2"]
    fleet.get(str(tmp_path / "srv" / "conf"))  # default "{host}/"
    assert (tmp_path / "web1" / "conf").read_text() == "v=1"
    assert (tmp_path / "web2" / "conf").read_text() == "v=1"
    with pytest.raises(m.GroupError, match="failed on 2 of 2 hosts"):
        fleet.get(str(tmp_path / "missing"), "{host}-copy/")


def test_transfers_are_visible_to_fakes_and_dry_run(tmp_path, capsys):
    src = tmp_path / "f.txt"
    src.write_text("content")
    with fake() as sh:
        sh.on("sh", "-c")
        m.host("web1").put(src, "/srv/f.txt")
    [call] = sh.calls
    assert (call.host, call.stdin, call.args[-1]) == ("web1", "content", "/srv/f.txt")
    with m.options(dry_run=True):
        m.host("web1").get("/var/log/app.log", f"{tmp_path}/logs/")
        m.host("web1").get("/srv/site", tmp_path / "site", recursive=True)
    err = capsys.readouterr().err
    assert f"[dry-run] [web1] cat /var/log/app.log > {tmp_path / 'logs' / 'app.log'}" in err
    assert not (tmp_path / "logs").exists()  # nothing created locally either
    assert not (tmp_path / "site").exists()
