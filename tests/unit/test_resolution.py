"""I1/I8: name resolution and builtin shadowing. No subprocesses."""

import pytest

import molt

inv = pytest.mark.invariant


@inv("I1")
def test_underscore_falls_back_to_dash(fake_bin):
    fake_bin("my-tool")
    assert molt.my_tool._name == "my-tool"


@inv("I1")
def test_exact_name_preferred_over_dash(fake_bin):
    fake_bin("my_tool")
    fake_bin("my-tool")
    assert molt.my_tool._name == "my_tool"


@inv("I1")
def test_subscript_is_exact(fake_bin):
    fake_bin("my-tool")
    with pytest.raises(molt.CommandNotFoundError):
        molt["my_tool"]  # type: ignore[index]
    assert molt["my-tool"]._name == "my-tool"  # type: ignore[index]
    assert molt["["]._name == "["  # type: ignore[index]


@inv("I1")
def test_miss_raises_attribute_error():
    with pytest.raises(molt.CommandNotFoundError):
        _ = molt.definitely_not_a_real_command_xyz
    assert not hasattr(molt, "definitely_not_a_real_command_xyz")
    assert issubclass(molt.CommandNotFoundError, AttributeError)


@inv("I1")
def test_path_changes_take_effect_immediately(fake_bin):
    assert not hasattr(molt, "brand_new_tool")
    fake_bin("brand_new_tool")
    assert hasattr(molt, "brand_new_tool")


@inv("I1")
def test_dunders_never_resolve():
    with pytest.raises(AttributeError):
        _ = molt.__definitely_not__


@inv("I1")
def test_dir_lists_path_executables(fake_bin):
    fake_bin("listed_tool")
    assert "listed_tool" in dir(molt)
    assert "Command" in dir(molt)


@inv("I8")
def test_only_process_mutating_builtins_shadow():
    assert molt.cd is molt.__builtin__.cd
    assert molt.export is molt.__builtin__.export
    assert isinstance(molt.pwd, molt.Command)
    assert isinstance(molt.env, molt.Command)


@inv("I1", "I8")
def test_exact_lookup_reaches_shadowed_executables(fake_bin):
    fake = fake_bin("cd")
    assert molt.cd is molt.__builtin__.cd
    assert molt.cmd("cd")._path == str(fake)
    assert molt["cd"]._path == str(fake)  # type: ignore[index]


@inv("I1")
def test_cmd_is_exact(fake_bin):
    fake_bin("my-tool")
    assert molt.cmd("my-tool")._name == "my-tool"
    with pytest.raises(molt.CommandNotFoundError):
        molt.cmd("my_tool")


@inv("I11")
def test_subscript_is_sugar_for_cmd(fake_bin):
    fake_bin("my-tool")
    assert molt["my-tool"] == molt.cmd("my-tool")  # type: ignore[index]
