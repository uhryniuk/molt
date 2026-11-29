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
