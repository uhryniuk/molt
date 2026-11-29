import pytest

import pysh


def test_runs_path_executable():
    r = pysh.echo("hello")
    assert r.ok
    assert str(r) == "hello\n"


def test_flags_from_kwargs():
    r = pysh.ls(a=True, _check=True)
    assert "." in r.lines()


def test_unknown_command():
    with pytest.raises(pysh.CommandNotFound):
        pysh.definitely_not_a_real_command_xyz


def test_builtin_namespace(tmp_path):
    assert pysh.__builtin__.cd(tmp_path) == tmp_path.resolve()
    assert pysh.__builtin__.pwd() == tmp_path.resolve()


def test_bind_does_not_run():
    cmd = pysh.grep["py"]
    assert isinstance(cmd, pysh.Command)
    assert cmd.bound == ("py",)


def test_pipe():
    r = pysh.printf("a.py\\nb.txt\\nc.py\\n") | pysh.grep["py"] | pysh.wc["-l"]
    assert r.stdout.strip() == "2"


def test_pipe_into_result_errors():
    with pytest.raises(TypeError, match="brackets"):
        pysh.echo("x") | pysh.cat(_in="")


def test_stdin_kwarg():
    assert str(pysh.cat(_in="hi")) == "hi"


def test_json():
    assert pysh.echo('{"a": 1}').json() == {"a": 1}


def test_parse_with_jc():
    pytest.importorskip("jc")
    rows = pysh.echo("127.0.0.1 localhost").parse("hosts")
    assert rows[0]["ip"] == "127.0.0.1"


def test_stdin_defaults_to_devnull():
    # would block forever if stdin were inherited from a terminal
    r = pysh.cat()
    assert r.ok and r.stdout == ""


def test_tty_inherits_and_captures_nothing(capfd):
    r = pysh.echo("hi", _tty=True)
    assert r.ok and r.stdout == ""
    assert capfd.readouterr().out == "hi\n"


def test_tty_and_in_exclusive():
    with pytest.raises(ValueError):
        pysh.cat(_in="x", _tty=True)


def test_flag_formatting():
    from pysh.command import _flag

    assert _flag("n", 5) == ["-n", "5"]
    assert _flag("a", True) == ["-a"]
    assert _flag("color", "auto") == ["--color=auto"]
    assert _flag("dry_run", True) == ["--dry-run"]
    assert _flag("x", False) == []


def test_cd_is_builtin(tmp_path):
    assert pysh.cd is pysh.__builtin__.cd
    pysh.cd(tmp_path)
    assert pysh.__builtin__.pwd() == tmp_path.resolve()


def test_subscript_lookup():
    assert pysh["echo"]("hi").stdout == "hi\n"
    assert pysh["["]("1", "-eq", "1", "]").ok  # non-identifier name
    assert pysh["cd"] is pysh.__builtin__.cd


def test_subscript_is_exact():
    with pytest.raises(pysh.CommandNotFound):
        pysh["git_definitely_not_real"]
