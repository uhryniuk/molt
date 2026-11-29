"""fake(record=...): VCR-style record once, replay forever (T029)."""

import json

import pytest

import molt
from molt.testing import UnexpectedCommandError, fake


def script() -> list[str]:
    words = molt.printf("b\\na\\nb\\n")
    unique = words | molt.sort | molt.uniq
    return unique.lines()


def test_records_then_replays_without_real_programs(tmp_path, monkeypatch):
    cassette = tmp_path / "cassettes" / "words.json"

    with fake(record=cassette) as sh:
        assert sh.recording
        assert script() == ["a", "b"]
    data = json.loads(cassette.read_text())
    assert [c["argv"][0] for c in data["calls"]] == ["printf", "sort", "uniq"]
    assert data["calls"][1]["stdin"] == "b\na\nb\n"

    monkeypatch.setenv("PATH", str(tmp_path))  # the real programs are gone now
    with fake(record=cassette) as sh:
        assert not sh.recording
        assert script() == ["a", "b"]
    assert [c.program for c in sh.calls] == ["printf", "sort", "uniq"]


def test_replay_rejects_new_calls(tmp_path):
    cassette = tmp_path / "c.json"
    with fake(record=cassette):
        molt.echo("one")
    with fake(record=cassette) as sh:
        with pytest.raises(UnexpectedCommandError, match=r"isn't in .*c\.json .*re-record"):
            molt.echo("two")
        sh.unexpected.clear()
        molt.echo("one")


def test_replay_matches_stdin_and_sequences(tmp_path):
    cassette = tmp_path / "c.json"
    with fake(record=cassette):
        first = molt.cat(_in="x")
        second = molt.cat(_in="y")
        again = molt.cat(_in="x")
        assert (first.stdout, second.stdout, again.stdout) == ("x", "y", "x")
    with fake(record=cassette):
        assert molt.cat(_in="y").stdout == "y"
        assert molt.cat(_in="x").stdout == "x"
        assert molt.cat(_in="x").stdout == "x"


def test_replay_requires_every_recorded_call(tmp_path):
    cassette = tmp_path / "c.json"
    with fake(record=cassette):
        molt.echo("one")
        molt.echo("two")

    def replay_only_one() -> None:
        with fake(record=cassette):
            molt.echo("one")

    with pytest.raises(AssertionError, match="never called"):
        replay_only_one()


def test_failed_block_writes_no_cassette(tmp_path):
    cassette = tmp_path / "c.json"

    def failing() -> None:
        with fake(record=cassette):
            molt.echo("x")
            raise RuntimeError

    with pytest.raises(RuntimeError):
        failing()
    assert not cassette.exists()


def test_recording_keeps_rules_and_exact_bytes(tmp_path):
    cassette = tmp_path / "c.json"
    payload = bytes(range(256))
    with fake(record=cassette) as sh:
        sh.on("deploy").returns("faked\n")  # rules still win while recording
        assert molt.deploy().stdout == "faked\n"
        assert (payload | molt.cat).stdout_bytes == payload
        assert molt.false(_check=False).returncode == 1
    assert [c["argv"][0] for c in json.loads(cassette.read_text())["calls"]] == ["cat", "false"]
    with fake(record=cassette, assert_all_called=False):
        assert (payload | molt.cat).stdout_bytes == payload
        assert molt.false(_check=False).returncode == 1
        assert not hasattr(molt, "deploy")


def test_pytest_marker_records(pytester):
    pytester.makepyfile(
        """
        import pytest, molt

        @pytest.mark.molt_fake(record="cassettes/echo.json")
        def test_it(molt_fake):
            assert molt.echo("hi").stdout == "hi\\n"
        """,
    )
    pytester.runpytest().assert_outcomes(passed=1)
    assert (pytester.path / "cassettes" / "echo.json").exists()
    pytester.runpytest().assert_outcomes(passed=1)
