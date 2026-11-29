"""I4/I7/I9: Result behaviour, built without running anything."""

import pytest

import molt
from tests.conftest import make_result

inv = pytest.mark.invariant


@inv("I4")
def test_truthiness_is_exit_status():
    assert make_result(returncode=0)
    assert not make_result(returncode=1)
    assert not make_result(returncode=1).ok


def test_text_helpers():
    r = make_result("a\nb\n", args=("/usr/bin/ls",))
    assert str(r) == "a\nb\n"
    assert r.lines() == ["a", "b"]
    assert r.command == "ls"


@inv("I7")
def test_pipe_into_result_errors():
    with pytest.raises(TypeError, match="brackets"):
        _ = make_result("x") | make_result("y")  # type: ignore[operator]


@inv("I7")
def test_pipe_into_other_types_unsupported():
    with pytest.raises(TypeError):
        _ = make_result("x") | 3  # type: ignore[operator]


@inv("I9")
def test_json():
    assert make_result('{"a": [1, 2]}').json() == {"a": [1, 2]}


@inv("I9")
def test_parse_with_jc():
    pytest.importorskip("jc")
    rows = make_result("127.0.0.1 localhost\n").parse("hosts")
    assert rows[0]["ip"] == "127.0.0.1"


@inv("I9")
def test_parse_defaults_to_command_name():
    pytest.importorskip("jc")
    rows = make_result("A=1\nB=2\n", args=("/usr/bin/env",)).parse()
    assert rows == [{"name": "A", "value": "1"}, {"name": "B", "value": "2"}]


@inv("I9")
def test_parse_without_jc_explains(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "jc", None)
    with pytest.raises(ImportError, match="structured"):
        make_result("x").parse("hosts")


def test_result_is_exported():
    assert molt.Result is type(make_result())


@inv("I5")
def test_decode_encode_round_trip():
    from molt.result import decode, encode

    raw = bytes(range(256))
    assert encode(decode(raw)) == raw
    assert make_result(decode(raw)).stdout_bytes == raw
