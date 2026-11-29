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
    assert bound.bound == ("a", "b", "c")
    assert molt.grep.bound == ()  # binding never mutates


@inv("I5")
def test_tty_and_in_exclusive():
    with pytest.raises(ValueError, match="exclusive"):
        molt.cat(_in="x", _tty=True)


def test_repr_shows_bound_args():
    assert "grep x" in repr(molt.grep["x"])
