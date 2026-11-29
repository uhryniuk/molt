"""I5/I7/I11: _in/_out/_err/_append redirection with real processes."""

import io
import sys
from pathlib import Path

import pytest

import molt

inv = pytest.mark.invariant


@inv("I5")
@pytest.mark.parametrize("as_path", [str, Path])
def test_out_to_file(tmp_path, as_path):
    target = tmp_path / "out.txt"
    r = molt.echo("hello", _out=as_path(target))
    assert r.ok
    assert r.stdout == ""
    assert not r.captured
    assert target.read_text() == "hello\n"


@inv("I5")
def test_out_truncates_and_append_appends(tmp_path):
    target = tmp_path / "log"
    molt.echo("one", _out=target)
    molt.echo("two", _out=target)
    molt.echo("three", _out=target, _append=True)
    assert target.read_text() == "two\nthree\n"


@inv("I5")
def test_out_binary_exact(tmp_path):
    target = tmp_path / "bin"
    payload = bytes(range(256))
    molt.cat(_in=payload, _out=target)
    assert target.read_bytes() == payload


@inv("I5")
def test_out_real_file_object(tmp_path):
    target = tmp_path / "f"
    with target.open("wb") as f:
        f.write(b"head\n")
        molt.echo("body", _out=f)
    assert target.read_bytes() == b"head\nbody\n"


@inv("I5")
def test_out_in_memory_file_objects():
    text, raw = io.StringIO(), io.BytesIO()
    molt.echo("t", _out=text)
    molt.echo("b", _out=raw)
    assert text.getvalue() == "t\n"
    assert raw.getvalue() == b"b\n"


@inv("I5")
def test_out_callback_gets_lines_in_order():
    lines: list[str] = []
    r = molt.printf("a\\nb\\nc", _out=lines.append)
    assert r.ok
    assert lines == ["a", "b", "c"]
    assert r.stdout == ""


@inv("I5")
def test_callback_streams_before_exit():
    # The first line must arrive while the process is still running.
    seen: list[str] = []
    script = "import sys, time; print('early', flush=True); time.sleep(5)"

    def on_line(line: str) -> None:
        seen.append(line)
        raise KeyboardInterrupt  # stop the 5s process as soon as we see a line

    with pytest.raises(KeyboardInterrupt):
        molt.cmd(sys.executable)("-c", script, _out=on_line)
    assert seen == ["early"]


@inv("I5")
def test_callback_with_stdin_data():
    lines: list[str] = []
    molt.sort(_in="b\na\n", _out=lines.append)
    assert lines == ["a", "b"]


@inv("I5")
def test_err_to_file_and_capture_stdout(tmp_path):
    target = tmp_path / "err"
    r = molt.ls(".", "/nope/nope", _err=target, _check=False)
    assert r.stderr == ""
    assert "nope" in target.read_text()
    assert r.captured


@inv("I5")
def test_err_merged_into_stdout():
    r = molt.sh("-c", "echo out; echo err >&2", _err=molt.STDOUT)
    assert sorted(r.lines()) == ["err", "out"]
    assert r.stderr == ""


@inv("I5")
def test_stdout_sentinel_only_for_err():
    with pytest.raises(ValueError, match="_err"):
        molt.echo("x", _out=molt.STDOUT)


@inv("I5")
def test_err_callback():
    lines: list[str] = []
    r = molt.sh("-c", "echo out; echo e1 >&2; echo e2 >&2", _err=lines.append)
    assert lines == ["e1", "e2"]
    assert r.stdout == "out\n"


@inv("I5")
def test_in_from_path(tmp_path):
    src = tmp_path / "in"
    src.write_bytes(b"z\ny\n")
    assert molt.sort(_in=src).stdout == "y\nz\n"


@inv("I5")
def test_in_from_file_objects(tmp_path):
    src = tmp_path / "in"
    src.write_text("2\n1\n")
    with src.open("rb") as f:
        assert molt.sort(_in=f).stdout == "1\n2\n"
    assert molt.sort(_in=io.StringIO("b\na\n")).stdout == "a\nb\n"
    assert molt.sort(_in=io.BytesIO(b"d\nc\n")).stdout == "c\nd\n"


@inv("I5")
def test_tty_excludes_redirection():
    with pytest.raises(ValueError, match="exclusive"):
        molt.echo("x", _tty=True, _out="f")


@inv("I7")
def test_piping_redirected_result_errors(tmp_path):
    r = molt.echo("x", _out=tmp_path / "f")
    with pytest.raises(TypeError, match="nothing to pipe"):
        _ = r | molt.cat


@inv("I11")
def test_check_still_applies(tmp_path):
    import subprocess

    with pytest.raises(subprocess.CalledProcessError):
        molt.false(_out=tmp_path / "f", _check=True)
