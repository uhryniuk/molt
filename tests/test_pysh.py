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
