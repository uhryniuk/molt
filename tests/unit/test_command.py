"""I3/I5/I6/I11: argument mapping and binding. No subprocesses."""

import pytest

import molt
from molt.command import _flag

inv = pytest.mark.invariant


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
        ("for_", "condition=Ready", ["--for=condition=Ready"]),
        ("class_", True, ["--class"]),
    ],
)
def test_flag_mapping(key, value, expected):
    assert _flag(key, value) == expected


@inv("I6")
def test_unknown_underscore_option_rejected():
    with pytest.raises(TypeError, match="_chek"):
        molt.echo("x", _chek=True)


@inv("I3", "I11")
def test_binding_returns_inert_command():
    bound = molt.grep["a", "b"]["c"]
    assert isinstance(bound, molt.Command)
    assert bound._bound == ("a", "b", "c")
    assert molt.grep._bound == ()  # binding never mutates


@inv("I5")
def test_tty_and_in_exclusive():
    with pytest.raises(ValueError, match="exclusive"):
        molt.cat(_in="x", _tty=True)


def test_repr_shows_bound_args():
    assert "grep x" in repr(molt.grep["x"])


@inv("I3", "I11")
def test_attribute_binds_subcommand():
    cmd = molt.git.status
    assert isinstance(cmd, molt.Command)
    assert cmd._bound == ("status",)
    assert molt.git.stash.list._bound == ("stash", "list")


@inv("I11")
def test_attribute_is_sugar_for_brackets():
    assert molt.git.cherry_pick == molt.git["cherry-pick"]
    assert molt.git.status == molt.git["status"]


def test_underscore_attributes_are_reserved():
    with pytest.raises(AttributeError):
        _ = molt.git._private
    with pytest.raises(AttributeError):
        _ = molt.git.__wat__


def test_commands_copy_and_pickle():
    import copy
    import pickle

    cmd = molt.git.status
    assert copy.deepcopy(cmd) == cmd
    assert pickle.loads(pickle.dumps(cmd)) == cmd


def test_stdout_sentinel_repr():
    assert repr(molt.STDOUT) == "molt.STDOUT"
