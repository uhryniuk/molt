"""Behavioural tests, grouped and tagged by invariant (see docs/DESIGN.md)."""

import os
import subprocess
import tomllib
from pathlib import Path

import pytest

import molt
from molt.command import _flag

ROOT = Path(__file__).resolve().parents[1]
inv = pytest.mark.invariant


# I1 Resolution ---------------------------------------------------------------


@inv("I1")
def test_attribute_resolves_path_executable():
    assert isinstance(molt.echo, molt.Command)
    assert molt.echo("hello").stdout == "hello\n"


@inv("I1")
def test_underscore_falls_back_to_dash(fake_bin):
    fake_bin("my-tool")
    assert molt.my_tool.name == "my-tool"


@inv("I1")
def test_subscript_is_exact(fake_bin):
    fake_bin("my-tool")
    with pytest.raises(molt.CommandNotFound):
        molt["my_tool"]
    assert molt["["]("1", "-eq", "1", "]").ok  # non-identifier name


@inv("I1")
def test_miss_raises_attribute_error():
    with pytest.raises(molt.CommandNotFound):
        molt.definitely_not_a_real_command_xyz
    assert not hasattr(molt, "definitely_not_a_real_command_xyz")


@inv("I1")
def test_path_changes_take_effect_immediately(fake_bin):
    assert not hasattr(molt, "brand_new_tool")
    fake_bin("brand_new_tool")
    assert hasattr(molt, "brand_new_tool")


@inv("I1")
def test_dunders_never_resolve():
    with pytest.raises(AttributeError):
        molt.__definitely_not__


# I2 No shell -----------------------------------------------------------------


@inv("I2")
def test_shell_metacharacters_are_literal():
    args = ["$HOME", "*", "a;b", "`id`", "$(id)", "x > y"]
    assert molt.printf("%s\\n", *args).lines() == args


# I3 Eager execution, inert binding -------------------------------------------


@inv("I3")
def test_binding_does_not_run(tmp_path):
    target = tmp_path / "f"
    bound = molt.touch[target]
    assert isinstance(bound, molt.Command)
    assert bound.bound == (str(target),)
    assert not target.exists()
    assert isinstance(bound(), molt.Result)
    assert target.exists()


# I4 Exit codes are data -------------------------------------------------------


@inv("I4")
def test_nonzero_returns_result():
    r = molt.false()
    assert r.returncode != 0 and not r.ok and not r


@inv("I4")
def test_check_raises():
    with pytest.raises(subprocess.CalledProcessError):
        molt.false(_check=True)


# I5 I/O defaults ---------------------------------------------------------------


@inv("I5")
def test_stdin_defaults_to_devnull():
    # would block forever if stdin were inherited from a terminal
    r = molt.cat()
    assert r.ok and r.stdout == ""


@inv("I5")
@pytest.mark.parametrize("data", ["hi", b"hi", molt.printf("hi")])
def test_stdin_from_str_bytes_result(data):
    assert molt.cat(_in=data).stdout == "hi"


@inv("I5")
def test_stderr_captured():
    assert "nope" in molt.ls("/nope/nope").stderr


@inv("I5")
def test_tty_inherits_and_captures_nothing(capfd):
    r = molt.echo("hi", _tty=True)
    assert r.ok and r.stdout == "" and r.stderr == ""
    assert capfd.readouterr().out == "hi\n"


@inv("I5")
def test_tty_and_in_exclusive():
    with pytest.raises(ValueError):
        molt.cat(_in="x", _tty=True)


# I6 Arguments -------------------------------------------------------------------


@inv("I6")
@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("a", True, ["-a"]),
        ("n", 5, ["-n", "5"]),
        ("color", "auto", ["--color=auto"]),
        ("dry_run", True, ["--dry-run"]),
        ("x", False, []),
        ("x", None, []),
    ],
)
def test_flag_mapping(key, value, expected):
    assert _flag(key, value) == expected


@inv("I6")
def test_flags_precede_positionals():
    r = molt.echo("x", n=True)
    assert r.args[1:] == ("-n", "x")
    assert r.stdout == "x"


@inv("I6")
def test_unknown_underscore_option_rejected():
    with pytest.raises(TypeError, match="_chek"):
        molt.echo("x", _chek=True)


# I7 Pipes ----------------------------------------------------------------------


@inv("I7")
def test_multistage_pipe():
    r = molt.printf("a.py\\nb.txt\\nc.py\\n") | molt.grep["py"] | molt.wc["-l"]
    assert isinstance(r, molt.Result)
    assert r.stdout.strip() == "2"


@inv("I7")
def test_pipe_into_result_errors():
    with pytest.raises(TypeError, match="brackets"):
        molt.echo("x") | molt.cat(_in="")


# I8 Builtins ------------------------------------------------------------------


@inv("I8")
def test_only_process_mutating_builtins_shadow():
    assert molt.cd is molt.__builtin__.cd
    assert molt["cd"] is molt.__builtin__.cd
    assert molt.export is molt.__builtin__.export
    assert isinstance(molt.pwd, molt.Command)
    assert isinstance(molt.env, molt.Command)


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


# I9 Structured output --------------------------------------------------------


@inv("I9")
def test_json():
    assert molt.echo('{"a": 1}').json() == {"a": 1}


@inv("I9")
def test_parse_with_jc():
    pytest.importorskip("jc")
    rows = molt.echo("127.0.0.1 localhost").parse("hosts")
    assert rows[0]["ip"] == "127.0.0.1"


@inv("I9")
def test_core_has_no_runtime_dependencies():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert meta["project"]["dependencies"] == []


# Single execution path (supports I2, I5, I6) ------------------------------------


@inv("I2", "I5", "I6")
def test_subprocess_only_used_in_command_module():
    users = {
        p.name
        for p in (ROOT / "src" / "molt").glob("*.py")
        if "subprocess.run" in p.read_text() or "Popen" in p.read_text()
    }
    assert users == {"command.py"}



# I11 Operators are sugar ---------------------------------------------------------


@inv("I11")
def test_pipe_operator_equals_explicit_in():
    left = molt.printf("b\\na\\n")
    piped = left | molt.sort
    explicit = molt.sort(_in=left)
    assert (piped.args, piped.stdout, piped.returncode) == (
        explicit.args,
        explicit.stdout,
        explicit.returncode,
    )


@inv("I11")
def test_operators_return_result_or_inert_command():
    assert isinstance(molt.grep["x"], molt.Command)
    assert isinstance(molt.echo("x") | molt.cat, molt.Result)
