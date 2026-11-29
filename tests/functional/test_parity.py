"""I13: a script can't tell the fake from real processes.

Every scenario runs twice, against real programs and against molt.testing.fake()
with small Python stand-ins for them, and must give the same answer.
"""

import io
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

import molt
from molt.testing import Call, fake

inv = pytest.mark.invariant


def _cat(call: Call) -> str:
    files = [a for a in call.args if not a.startswith("-")]
    return "".join(Path(call.cwd or ".", f).read_text() for f in files) if files else call.stdin


def _stand_ins(sh) -> None:
    sh.on("echo", optional=True).calls(lambda c: " ".join(c.args) + "\n")
    sh.on("cat", optional=True).calls(_cat)
    sh.on("sort", optional=True).calls(lambda c: "".join(sorted(c.stdin.splitlines(True))))
    sh.on("tr", "a-z", "A-Z", exact=True, optional=True).calls(lambda c: c.stdin.upper())
    sh.on("false", optional=True).fails(1)
    sh.on("sh", "-c", "echo out; echo err >&2", optional=True).returns("out\n", stderr="err\n")


@pytest.fixture(params=["real", "fake"])
def mode(request) -> Iterator[str]:
    if request.param == "real":
        yield "real"
        return
    with fake() as sh:
        _stand_ins(sh)
        yield "fake"


def view(r: molt.Result) -> tuple[str, str, str, int, bool]:
    return (Path(r.args[0]).name, r.stdout, r.stderr, r.returncode, r.captured)


@inv("I13")
def test_capture(mode):
    assert view(molt.echo("hi")) == ("echo", "hi\n", "", 0, True)


@inv("I13")
def test_failure_is_data_and_check_raises(mode):
    assert view(molt.false()) == ("false", "", "", 1, True)
    with pytest.raises(subprocess.CalledProcessError) as e:
        molt.false(_check=True)
    assert e.value.returncode == 1
    with molt.options(check=True), pytest.raises(subprocess.CalledProcessError):
        molt.false()


@inv("I13")
def test_pipes_and_pipelines(mode):
    upper = molt.tr["a-z", "A-Z"]
    assert (molt.echo("b") | upper).stdout == "B\n"
    assert ("b\na\n" | molt.sort).stdout == "a\nb\n"
    assert view((molt.cat | molt.sort | upper)(_in="b\na\n")) == ("tr", "A\nB\n", "", 0, True)
    assert view((molt.false | molt.cat)()) == ("cat", "", "", 0, True)


@inv("I13")
def test_files(mode, tmp_path):
    src = tmp_path / "in"
    src.write_text("z\ny\n")
    assert (molt.sort < src).stdout == "y\nz\n"
    out = tmp_path / "out"
    r = molt.echo["one"] > out
    _ = molt.echo["two"] >> out
    assert out.read_text() == "one\ntwo\n"
    assert view(r) == ("echo", "", "", 0, False)
    _ = molt.echo("saved") > tmp_path / "saved"
    assert (tmp_path / "saved").read_text() == "saved\n"
    assert molt.cat("in", _cwd=tmp_path).stdout == "z\ny\n"


@inv("I13")
def test_sinks(mode, tmp_path):
    lines: list[str] = []
    molt.sort(_in="b\na\n", _out=lines.append)
    assert lines == ["a", "b"]
    buf = io.StringIO()
    molt.echo("buffered", _out=buf)
    assert buf.getvalue() == "buffered\n"
    merged = molt.sh("-c", "echo out; echo err >&2", _err=molt.STDOUT)
    assert (merged.stdout, merged.stderr) == ("out\nerr\n", "")
    split = molt.sh("-c", "echo out; echo err >&2", _err=tmp_path / "err")
    assert (split.stdout, split.stderr, (tmp_path / "err").read_text()) == ("out\n", "", "err\n")


@inv("I13")
def test_iteration(mode):
    assert list(molt.sort(_in="b\na\n")) == ["a", "b"]  # a Result's lines
    assert list(molt.stream(molt.sort, _in="b\na\n")) == ["a", "b"]
    assert list(molt.cat | molt.sort) == []  # a streamed pipeline with empty stdin


@inv("I13")
def test_binary_round_trip(mode):
    payload = bytes(range(256))
    assert (payload | molt.cat).stdout_bytes == payload
