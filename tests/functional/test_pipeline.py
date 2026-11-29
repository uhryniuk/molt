"""I7/I11: streaming pipelines (cmd | cmd) and iteration (for line in cmd)."""

import subprocess
import sys
import time
from pathlib import Path

import pytest

import molt

inv = pytest.mark.invariant
PY = molt.cmd(sys.executable)


@inv("I3", "I11")
def test_command_pipe_command_is_inert(tmp_path):
    marker = tmp_path / "ran"
    p = molt.touch[marker] | molt.cat
    assert isinstance(p, molt.Pipeline)
    assert not marker.exists()
    assert p == molt.pipe(molt.touch[marker], molt.cat)
    p()
    assert marker.exists()


@inv("I7")
def test_pipeline_runs_and_returns_last_stage():
    r = (molt.printf["b\\na\\nb\\n"] | molt.sort | molt.uniq)()
    assert r.lines() == ["a", "b"]
    assert Path(r.args[0]).name == "uniq"


@inv("I7")
def test_pipeline_streams_concurrently():
    # yes never ends on its own: only works if stages run concurrently with SIGPIPE.
    start = time.monotonic()
    r = (molt.yes | molt.head["-n", "3"])()
    assert r.lines() == ["y", "y", "y"]
    assert r.ok  # exit status is the last stage's (bash default)
    assert time.monotonic() - start < 5


@inv("I7")
def test_pipeline_exit_status_is_last_stage():
    assert not (molt.true | molt.false)(_check=False)
    assert (molt.false | molt.true)()


@inv("I7")
def test_pipeline_stderr_from_every_stage():
    r = (molt.sh["-c", "echo one >&2; echo x"] | molt.sh["-c", "cat; echo two >&2"])()
    assert r.stdout == "x\n"
    assert r.stderr == "one\ntwo\n"


@inv("I7", "I11")
def test_pipeline_operators(tmp_path):
    p = molt.sort | molt.head["-n", "1"]
    assert ("b\na\n" | p).stdout == "a\n"
    assert (molt.printf("z\\ny\\n") | p).stdout == "y\n"
    src = tmp_path / "in"
    src.write_text("2\n1\n")
    assert (p < src).stdout == "1\n"
    _ = p < src
    _ = (molt.cat | molt.sort)(_in=src, _out=tmp_path / "out")
    assert (tmp_path / "out").read_text() == "1\n2\n"
    _ = (molt.echo["a"] | molt.cat) > tmp_path / "o2"
    _ = (molt.echo["b"] | molt.cat) >> tmp_path / "o2"
    assert (tmp_path / "o2").read_text() == "a\nb\n"


@inv("I7")
def test_pipeline_extends():
    p = molt.printf["c\\nb\\na\\n"] | molt.sort
    longer = p | molt.head["-n", "2"]
    assert len(longer._stages) == 3
    assert (p | (molt.head["-n", "1"] | molt.cat))().stdout == "a\n"
    assert "printf" in repr(longer)


@inv("I12")
def test_pipeline_stage_options_and_check(tmp_path):
    (tmp_path / "f").write_text("hi\n")
    r = (molt.cat["f"] @ tmp_path | molt.tr["a-z", "A-Z"])()
    assert r.stdout == "HI\n"
    with pytest.raises(subprocess.CalledProcessError):
        (molt.true | molt.false)(_check=True)
    with molt.options(check=True), pytest.raises(subprocess.CalledProcessError):
        (molt.true | molt.false)()


@inv("I7")
def test_pipeline_timeout_kills_all_stages():
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        (molt.sleep["5"] | molt.cat)(_timeout=0.3)
    assert time.monotonic() - start < 3


def test_pipe_needs_two_stages():
    with pytest.raises(ValueError, match="two"):
        molt.pipe(molt.cat)


def test_pipeline_rejects_other_types():
    with pytest.raises(TypeError):
        _ = molt.cat | 3  # type: ignore[operator]
    p: object = molt.cat | molt.cat
    for bad in (lambda: p | 3, lambda: 3 | p, lambda: p > 3, lambda: p >> 3, lambda: p < 3):  # type: ignore[operator]
        with pytest.raises(TypeError):
            bad()


# streaming iteration ----------------------------------------------------------------


@inv("I7", "I11")
def test_iterating_a_command_streams_lines():
    assert list(molt.printf["a\\nb\\n"]) == ["a", "b"]
    assert list(molt.stream(molt.printf["a\\nb\\n"])) == ["a", "b"]


@inv("I7")
def test_iteration_yields_before_exit_and_break_kills():
    script = "import time\nfor i in range(100):\n    print(i, flush=True)\n    time.sleep(0.05)"
    start = time.monotonic()
    for line in PY["-c", script]:
        if line == "2":
            break
    assert time.monotonic() - start < 2  # didn't wait for all 5 seconds


@inv("I7")
def test_iterating_a_pipeline():
    assert list(molt.yes | molt.head["-n", "2"]) == ["y", "y"]


@inv("I7", "I12")
def test_stream_options_and_errors(tmp_path):
    assert list(molt.stream(molt.cat, _in="x\ny\n")) == ["x", "y"]
    with pytest.raises(subprocess.CalledProcessError):
        list(molt.stream(molt.false, _check=True))
    with pytest.raises(TypeError, match="owns stdout"):
        list(molt.stream(molt.cat, _out=tmp_path / "f"))
    with pytest.raises(TypeError, match="_nope"):
        list(molt.stream(molt.cat, _nope=1))
    with molt.options(cwd=tmp_path):
        assert [Path(p).resolve() for p in molt.pwd] == [tmp_path.resolve()]


@inv("I7")
def test_pipeline_start_failure_kills_started_stages(tmp_path):
    with pytest.raises(FileNotFoundError):
        (molt.yes | molt.cat @ (tmp_path / "missing"))()


@inv("I7")
def test_breaking_after_process_finished():
    for line in molt.printf["a\\nb\\n"]:
        assert line == "a"
        time.sleep(0.2)  # printf has exited by now; breaking must not fail
        break
