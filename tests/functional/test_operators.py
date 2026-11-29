"""I11: every operator equals its explicit spelling (DESIGN.md §2)."""

from pathlib import Path

import pytest

import molt

inv = pytest.mark.invariant


@inv("I11")
@pytest.mark.parametrize("as_path", [str, Path])
def test_command_gt_writes_file(tmp_path, as_path):
    target = tmp_path / "out"
    r = molt.echo["hi"] > as_path(target)
    assert isinstance(r, molt.Result)
    assert not r.captured
    assert target.read_text() == "hi\n"


@inv("I11")
def test_command_rshift_appends(tmp_path):
    target = tmp_path / "log"
    _ = molt.echo["a"] > target
    _ = molt.echo["b"] >> target
    assert target.read_text() == "a\nb\n"


@inv("I11")
def test_command_lt_reads_file_and_str_is_path(tmp_path):
    src = tmp_path / "in"
    src.write_text("b\na\n")
    assert (molt.sort < str(src)).stdout == "a\nb\n"
    assert (molt.sort < src).stdout == molt.sort(_in=src).stdout


@inv("I11")
def test_data_pipe_into_command(tmp_path):
    assert ("b\na\n" | molt.sort).stdout == "a\nb\n"
    assert (b"\xff\xfe" | molt.wc["-c"]).stdout.strip() == "2"
    src = tmp_path / "in"
    src.write_text("2\n1\n")
    assert (src | molt.sort).stdout == "1\n2\n"


@inv("I11")
def test_data_pipe_chains():
    r = "c\na\nb\n" | molt.sort | molt.head["-n", "2"]
    assert r.lines() == ["a", "b"]


@inv("I11")
def test_result_gt_and_rshift_save(tmp_path):
    target = tmp_path / "out"
    r = molt.printf("x\\n")
    assert (r > target) is r
    _ = r >> target
    assert target.read_text() == "x\nx\n"
    assert r.save(tmp_path / "other").stdout == "x\n"


@inv("I11")
def test_pipeline_then_redirect(tmp_path):
    target = tmp_path / "out"
    _ = molt.printf("a.py\\nb.txt\\n") | molt.grep["py"] > target
    assert target.read_text() == "a.py\n"


@inv("I11")
def test_save_binary_exact(tmp_path):
    payload = bytes(range(256))
    _ = (payload | molt.cat) > tmp_path / "bin"
    assert (tmp_path / "bin").read_bytes() == payload


@inv("I7", "I11")
def test_unparenthesized_append_in_pipeline_is_loud(tmp_path):
    with pytest.raises(TypeError, match="parenthesize"):
        _ = molt.printf("x") | molt.cat >> tmp_path / "f"
    _ = (molt.printf("x") | molt.cat) >> tmp_path / "g"
    assert (tmp_path / "g").read_text() == "x"


@inv("I11")
def test_save_uncaptured_errors(tmp_path):
    r = molt.echo("x", _out=tmp_path / "f")
    with pytest.raises(TypeError, match="nothing to save"):
        _ = r > tmp_path / "g"


@inv("I11")
def test_operators_reject_other_types():
    with pytest.raises(TypeError):
        _ = molt.echo > 3  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = 3 | molt.cat  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = molt.echo("x") > 3  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = molt.echo("x") >> 3  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = molt.echo >> 3  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = molt.sort < 3  # type: ignore[operator]


@inv("I11")
def test_iterate_lines():
    r = molt.printf("a\\nb\\n")
    assert list(r) == r.lines() == ["a", "b"]
    assert [line.upper() for line in r] == ["A", "B"]


@inv("I11")
def test_membership_is_substring_of_stdout():
    r = molt.echo("hello world")
    assert "lo wo" in r
    assert "nope" not in r
    assert ("lo wo" in r) == ("lo wo" in r.stdout)


@inv("I4")
def test_and_is_shell_and(tmp_path):
    marker = tmp_path / "ran"
    r = molt.false() and molt.touch(marker)
    assert not marker.exists()
    assert r.returncode != 0
    r = molt.true() and molt.touch(marker)
    assert marker.exists()
    assert r.ok


@inv("I4")
def test_or_is_shell_or():
    r = molt.false() or molt.echo("fallback")
    assert r.stdout == "fallback\n"
    r = molt.echo("first") or molt.echo("never")
    assert r.stdout == "first\n"


@inv("I11")
def test_command_pipe_command_is_reserved():
    with pytest.raises(TypeError, match="reserved"):
        _ = molt.echo | molt.cat  # type: ignore[operator]
