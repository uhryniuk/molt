"""Run real executables: I2, I3, I4, I5, I6, I7, I8, I11."""

import subprocess
from pathlib import Path

import pytest

import molt

inv = pytest.mark.invariant


@inv("I1")
def test_attribute_call_runs_program():
    assert molt.echo("hello").stdout == "hello\n"


@inv("I2")
def test_shell_metacharacters_are_literal():
    args = ["$HOME", "*", "a;b", "`id`", "$(id)", "x > y"]
    assert molt.printf("%s\\n", *args).lines() == args


@inv("I3")
def test_binding_does_not_run_until_called(tmp_path):
    target = tmp_path / "f"
    bound = molt.touch[target]
    assert not target.exists()
    assert isinstance(bound(), molt.Result)
    assert target.exists()


@inv("I4")
def test_nonzero_raises_by_default():
    with pytest.raises(molt.CommandError) as e:
        molt.ls("/nope/nope")
    assert "nope" in str(e.value)  # the stderr tail is in the message


def test_nonzero_returns_result_with_check_false():
    r = molt.false(_check=False)
    assert r.returncode != 0
    assert not r


def test_warn_prints_and_returns(capsys):
    r = molt.ls("/nope/nope", _check="warn")
    assert r.returncode != 0
    err = capsys.readouterr().err.splitlines()
    assert err[0] == f"molt: ls /nope/nope failed (exit {r.returncode})"
    assert "nope" in err[1]
    assert err[1].startswith("  ")


def test_check_rejects_other_values():
    with pytest.raises(ValueError, match="warn"):
        molt.true(_check="yes")  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]


@inv("I4")
def test_check_raises():
    with pytest.raises(subprocess.CalledProcessError):
        molt.false(_check=True)


@inv("I5")
def test_stdin_defaults_to_devnull():
    # would block forever if stdin were inherited from a terminal
    r = molt.cat()
    assert r.ok
    assert r.stdout == ""


@inv("I5")
@pytest.mark.parametrize("data", ["hi", b"hi", molt.Result(("/bin/x",), 0, "hi", "")])
def test_stdin_from_str_bytes_result(data):
    assert molt.cat(_in=data).stdout == "hi"


@inv("I5")
def test_stderr_captured():
    assert "nope" in molt.ls("/nope/nope", _check=False).stderr


@inv("I5")
def test_tty_inherits_and_captures_nothing(capfd):
    r = molt.echo("hi", _tty=True)
    assert r.ok
    assert (r.stdout, r.stderr) == ("", "")
    assert capfd.readouterr().out == "hi\n"


@inv("I6")
def test_flags_precede_positionals():
    r = molt.echo("x", n=True)
    assert r.args[1:] == ("-n", "x")
    assert r.stdout == "x"


@inv("I6")
def test_bound_args_precede_flags(tmp_path):
    r = molt.git["-C", tmp_path, "init"](quiet=True)
    assert r.args[1:] == ("-C", str(tmp_path), "init", "--quiet")
    assert r.ok


@inv("I7")
def test_multistage_pipe():
    r = molt.printf("a.py\\nb.txt\\nc.py\\n") | molt.grep["py"] | molt.wc["-l"]
    assert isinstance(r, molt.Result)
    assert r.stdout.strip() == "2"


@inv("I8")
def test_cd_changes_process_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(Path.cwd())  # restore cwd after the test
    assert molt.cd(tmp_path) == tmp_path.resolve()
    assert molt.__builtin__.pwd() == tmp_path.resolve()
    assert Path(molt.pwd().stdout.strip()).resolve() == tmp_path.resolve()


@inv("I8")
def test_export_visible_to_children(monkeypatch):
    # setenv first so monkeypatch records the original state and restores it
    monkeypatch.setenv("MOLT_TEST_VAR", "")
    monkeypatch.delenv("MOLT_TEST_VAR")
    molt.export(MOLT_TEST_VAR="42")
    assert molt.printenv("MOLT_TEST_VAR").stdout == "42\n"


@inv("I8")
def test_builtin_helpers():
    assert molt.__builtin__.which("sh")
    assert "PATH" in molt.__builtin__.env()


@inv("I11")
def test_pipe_operator_equals_explicit_in():
    left = molt.printf("b\\na\\n")
    piped = left | molt.sort
    explicit = molt.sort(_in=left)
    assert (piped.args, piped.stdout, piped.returncode) == (explicit.args, explicit.stdout, explicit.returncode)


@inv("I5")
def test_non_utf8_output_does_not_raise():
    r = molt.printf("\\377\\376ok")  # octal escapes: BSD printf has no \x
    assert r.ok
    assert r.stdout_bytes == b"\xff\xfeok"
    assert r.stdout.endswith("ok")


@inv("I5", "I7")
def test_binary_survives_pipe():
    payload = bytes(range(256))
    r = molt.cat(_in=payload) | molt.cat
    assert r.stdout_bytes == payload


@inv("I5")
def test_non_utf8_stdin_bytes():
    assert molt.wc["-c"](_in=b"\xff\xfe").stdout.strip() == "2"


@inv("I6")
def test_subcommand_flags_follow_subcommand(tmp_path):
    molt.git["-C", tmp_path].init(quiet=True)
    r = molt.git["-C", tmp_path].status(short=True, branch=True)
    assert r.ok, r.stderr
    assert r.args[-3:] == ("status", "--short", "--branch")
