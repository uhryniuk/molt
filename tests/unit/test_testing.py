"""molt.testing.fake(): faked commands, no processes (DESIGN.md §8)."""

import io
import subprocess
import threading
from pathlib import Path

import pytest

import molt
from molt.testing import ANY, Reply, UnexpectedCommandError, fake

inv = pytest.mark.invariant


# basics and recording -----------------------------------------------------------


def test_returns_and_records():
    with fake() as sh:
        sh.on("git", "status").returns(" M a.py\n")
        r = molt.git.status(short=True)
    assert r.ok
    assert r.stdout == " M a.py\n"
    assert r.args == ("git", "status", "--short")
    assert sh.calls[0].argv == ("git", "status", "--short")
    assert sh.called("git", "status", short=True)
    assert not sh.called("git", "log")


def test_call_records_stdin_cwd_env_timeout(tmp_path):
    with fake() as sh:
        sh.on("sort")
        molt.sort(_in="b\na\n", _cwd=tmp_path, _env={"LC_ALL": "C", "GONE": None}, _timeout=3)
    [call] = sh.calls
    assert call.stdin == "b\na\n"
    assert call.cwd == str(tmp_path)
    assert call.env == {"LC_ALL": "C", "GONE": None}
    assert call.timeout == 3
    assert call.program == "sort"
    assert str(call) == "sort"


# hermetic resolution --------------------------------------------------------------


@inv("I1")
def test_resolution_is_hermetic():
    with fake() as sh:
        sh.on("definitely-not-installed-tool").returns("ok\n")
        assert molt.definitely_not_installed_tool().stdout == "ok\n"
        assert not hasattr(molt, "ls")  # real on this machine, but not registered
        assert not hasattr(molt, "docker")
    assert hasattr(molt, "ls")


@inv("I2")
def test_commands_resolved_before_the_fake_cannot_escape(tmp_path):
    touch = molt.touch[tmp_path / "f"]
    with pytest.raises(UnexpectedCommandError), fake():
        touch()
    assert not (tmp_path / "f").exists()


def test_unexpected_error_explains():
    with fake() as sh:
        sh.on("git", "log")
        with pytest.raises(UnexpectedCommandError, match=r"no fake matches `git status`; rules for git: on\(git log\)"):
            molt.git.status()
        sh.unexpected.clear()  # handled here; don't fail the block
        molt.git.log()


def sloppy_script() -> None:
    try:
        molt.git.status()
        molt.git.push()
    except Exception:  # swallows everything, including the fake's error
        pass


def test_swallowed_unexpected_still_fails_the_block():
    def body() -> None:
        with fake() as sh:
            sh.on("git", "status")
            sloppy_script()

    with pytest.raises(UnexpectedCommandError, match="unexpected command"):
        body()


def test_unregistered_program_hint():
    with fake() as sh:
        sh.on("git").returns()
        cmd = molt.git
        with pytest.raises(UnexpectedCommandError, match=r'add sh.on\("ls", ...\)'):
            molt.Command("ls", "/bin/ls")()
        sh.unexpected.clear()
        cmd()


# strictness about unused rules ---------------------------------------------------


def test_unused_rules_fail_the_block():
    with pytest.raises(AssertionError, match=r"never called: on\(git push\)"), fake() as sh:
        sh.on("git", "push")


def test_optional_rules_and_opt_out():
    with fake() as sh:
        sh.on("git", "push", optional=True)
    assert sh.unused == []
    with fake(assert_all_called=False) as sh:
        sh.on("git", "push")
    assert len(sh.unused) == 1


def test_exceptions_in_the_block_take_priority():
    def body() -> None:
        with fake() as sh:
            sh.on("git", "push")
            raise KeyError

    with pytest.raises(KeyError):
        body()


# matching -----------------------------------------------------------------------


def test_args_in_order_with_gaps_and_flags_anywhere():
    with fake() as sh:
        rule = sh.on("kubectl", "get", "pods", o="json").returns("{}")
        molt.kubectl["--context=prod"].get.pods(all_namespaces=True, o="json")
        molt.kubectl.get.pods(o="json")
    assert len(rule.hits) == 2


def test_order_matters_for_args():
    with fake() as sh:
        sh.on("git", "push", "origin", optional=True)
        sh.on("git").returns("fallback\n")
        assert molt.git("origin", "push").stdout == "fallback\n"


def test_exact_and_any():
    with fake() as sh:
        exact = sh.on("git", "status", exact=True).returns("exact\n")
        sh.on("git", ANY, "commit").returns("any\n")
        sh.on("git").returns("other\n")
        assert molt.git.status().stdout == "exact\n"
        assert molt.git.status(short=True).stdout == "other\n"
        assert molt.git("commit").stdout == "other\n"  # ANY needs a token before commit
        assert molt.git("--no-pager", "commit").stdout == "any\n"
    assert len(exact.hits) == 1


def test_most_specific_wins_then_latest():
    with fake() as sh:
        sh.on("git").returns("general\n")
        sh.on("git", "log").returns("old\n").then.returns("unused\n")
        sh.on("git", "log").returns("new\n")
        sh.on("git", "log", n=1).returns("specific\n")
        assert molt.git.log(n=1).stdout == "specific\n"
        assert molt.git.log().stdout == "new\n"
        assert molt.git.status().stdout == "general\n"
        sh.rules[1].hits.append(sh.calls[0])  # mark the shadowed rule as used for this test


def test_matching_uses_basename_of_resolved_paths():
    with fake() as sh:
        sh.on("ls").returns("x\n")
        assert molt.Command("ls", "/usr/bin/ls")().stdout == "x\n"


# replies ------------------------------------------------------------------------


def test_reply_kinds():
    with fake() as sh, molt.options(check=False):  # replies as data
        sh.on("kubectl").returns(json={"items": [1, 2]})
        sh.on("docker", "build").fails(2, stderr="no space\n")
        sh.on("tr").calls(lambda call: call.stdin.upper())
        sh.on("cat").calls(lambda call: Reply(b"raw\xff", "warn\n", 3))
        sh.on("true").calls(lambda call: None)
        sh.on("sleep").raises(subprocess.TimeoutExpired(["sleep"], 1))

        assert molt.kubectl.get.pods(o="json").json() == {"items": [1, 2]}
        failed = molt.docker.build(".")
        assert (failed.returncode, failed.stderr, failed.ok) == (2, "no space\n", False)
        assert ("hello\n" | molt.tr).stdout == "HELLO\n"
        r = molt.cat()
        assert (r.stdout_bytes, r.stderr, r.returncode) == (b"raw\xff", "warn\n", 3)
        assert molt.true().stdout == ""
        with pytest.raises(subprocess.TimeoutExpired):
            molt.sleep(5, _timeout=1)


def test_sequences_repeat_the_last_step():
    with fake() as sh:
        sh.on("curl").fails(7).then.fails(7).then.returns("ok\n")
        codes = [molt.curl("x", _check=False).returncode for _ in range(4)]
    assert codes == [7, 7, 0, 0]


def test_rule_without_replies_succeeds_silently():
    with fake() as sh:
        sh.on("true")
        assert molt.true() == molt.Result(("true",), 0, "", "")


# everything above _execute keeps working ----------------------------------------


@inv("I7")
def test_pipelines_feed_stages_in_process():
    with fake() as sh:
        sh.on("printf").returns("b\na\nb\n")
        sh.on("sort").calls(lambda c: "".join(sorted(c.stdin.splitlines(True))))
        sh.on("uniq").calls(lambda c: "".join(dict.fromkeys(c.stdin.splitlines(True))))
        sh.on("false").returns(stderr="err1\n").then.fails(stderr="err2\n")
        assert (molt.printf | molt.sort | molt.uniq)().lines() == ["a", "b"]
        assert (molt.printf() | molt.sort).lines() == ["a", "b", "b"]
        r = (molt.false | molt.false)(_check=False)
        assert (r.returncode, r.stderr) == (1, "err1\nerr2\n")
    assert [c.program for c in sh.calls[:3]] == ["printf", "sort", "uniq"]


@inv("I5")
def test_sinks_work_like_real_processes(tmp_path):
    lines: list[str] = []
    buf = io.StringIO()
    with fake() as sh:
        sh.on("echo").calls(lambda c: " ".join(c.args) + "\n")
        sh.on("sh").returns("out\n", stderr="err\n")
        _ = molt.echo["one"] > tmp_path / "f"
        _ = molt.echo["two"] >> tmp_path / "f"
        molt.echo("three", _out=lines.append)
        molt.echo("four", _out=buf)
        with (tmp_path / "g").open("w") as text_file:
            molt.echo("five", _out=text_file)
        merged = molt.sh("-c", "x", _err=molt.STDOUT)
        err_lines: list[str] = []
        molt.sh("-c", "x", _err=err_lines.append)
    assert (tmp_path / "f").read_text() == "one\ntwo\n"
    assert lines == ["three"]
    assert buf.getvalue() == "four\n"
    assert (tmp_path / "g").read_text() == "five\n"
    assert merged.stdout == "out\nerr\n"
    assert err_lines == ["err"]


@inv("I5")
def test_stdin_from_files_and_data(tmp_path):
    src = tmp_path / "in"
    src.write_text("from file\n")
    with fake() as sh:
        sh.on("cat").calls(lambda c: c.stdin)
        assert (molt.cat < src).stdout == "from file\n"
        with src.open("rb") as f:
            assert molt.cat(_in=f).stdout == "from file\n"
        assert molt.cat(_in=io.StringIO("memory\n")).stdout == "memory\n"
        assert (b"bytes\n" | molt.cat).stdout == "bytes\n"
        assert molt.cat().stdout == ""


def test_check_and_scopes():
    with fake() as sh:
        sh.on("make").fails(2, stderr="boom")
        assert not molt.make(_check=False)
        with pytest.raises(subprocess.CalledProcessError) as e:
            molt.make()
        assert e.value.returncode == 2
        with molt.options(check=False):
            assert not molt.make()


def test_iteration_and_stream():
    with fake() as sh:
        sh.on("tail").returns("a\nb\nc\n")
        assert list(molt.tail["-f", "log"]) == ["a", "b", "c"]
        for line in molt.stream(molt.tail):
            assert line == "a"
            break


def test_tty_writes_to_stdout(capsys):
    with fake() as sh:
        sh.on("vim").returns("drawn\n", returncode=0)
        r = molt.vim("x", _tty=True)
    assert (r.ok, r.captured, r.stdout) == (True, False, "")
    assert capsys.readouterr().out == "drawn\n"
    with fake() as sh:
        sh.on("vim").fails(3)
        with pytest.raises(subprocess.CalledProcessError):
            molt.vim(_tty=True, _check=True)


def test_threads_see_the_fake():
    results: list[str] = []
    with fake() as sh:
        sh.on("hostname").returns("box\n")
        t = threading.Thread(target=lambda: results.append(molt.hostname().stdout))
        t.start()
        t.join()
    assert results == ["box\n"]


def test_nesting_restores_the_outer_fake():
    with fake() as outer:
        outer.on("git").returns("outer\n")
        with fake() as inner:
            inner.on("git").returns("inner\n")
            assert molt.git().stdout == "inner\n"
        assert molt.git().stdout == "outer\n"


def test_called_supports_exact_and_lists():
    with fake() as sh:
        sh.on("git")
        molt.git.status()
        molt.git.status(short=True)
    assert len(sh.called("git", "status")) == 2
    assert len(sh.called("git", "status", exact=True)) == 1
    assert repr(ANY) == "ANY"
    assert "exact" in repr(sh.on("x", exact=True))


def test_bake_and_at_under_fake(tmp_path):
    with fake() as sh:
        sh.on("kubectl")
        kubectl = molt.bake(molt.kubectl, context="prod") @ tmp_path
        kubectl.get.nodes()
    assert sh.calls[0].argv == ("kubectl", "--context=prod", "get", "nodes")
    assert sh.calls[0].cwd == str(tmp_path)
    assert Path(sh.calls[0].cwd).exists()


def test_check_errors_show_stderr():
    with fake() as sh:
        sh.on("docker").fails(125, stderr="line1\ndocker: Error response from daemon: port is already allocated.\n")
        with pytest.raises(molt.CommandError) as e:
            molt.docker.run("img", _check=True)
        sh.on("true").fails(1)
        with pytest.raises(subprocess.CalledProcessError) as quiet:
            molt.true(_check=True)
    assert str(e.value).endswith("stderr:\n  line1\n  docker: Error response from daemon: port is already allocated.")
    assert isinstance(e.value, subprocess.CalledProcessError)
    assert "stderr" not in str(quiet.value)
