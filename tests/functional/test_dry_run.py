"""Dry run: print what would run, run nothing (I5), with I12 precedence."""

import subprocess
from pathlib import Path

import pytest

import molt
from molt.testing import fake

inv = pytest.mark.invariant


@pytest.fixture(autouse=True)
def _no_env_dry_run(monkeypatch):
    monkeypatch.delenv("MOLT_DRY_RUN", raising=False)


def printed(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return capsys.readouterr().err.splitlines()


@inv("I5")
def test_per_call_dry_run_runs_nothing(tmp_path, capsys):
    target = tmp_path / "made"
    r = molt.touch(target, _dry_run=True)
    assert not target.exists()
    assert (r.ok, r.stdout, r.stderr, r.captured) == (True, "", "", True)
    assert printed(capsys) == [f"[dry-run] touch {target}"]


@inv("I12")
def test_scope_and_per_call_override(tmp_path, capsys):
    with molt.options(dry_run=True):
        molt.touch(tmp_path / "a")
        molt.touch(tmp_path / "b", _dry_run=False)  # per call beats the scope: really runs
    assert not (tmp_path / "a").exists()
    assert (tmp_path / "b").exists()
    assert printed(capsys) == [f"[dry-run] touch {tmp_path / 'a'}"]


@inv("I12")
@pytest.mark.parametrize(("value", "dry"), [("1", True), ("true", True), ("0", False), ("false", False), ("", False)])
def test_env_var_turns_it_on_for_a_whole_script(monkeypatch, tmp_path, value, dry):
    monkeypatch.setenv("MOLT_DRY_RUN", value)
    molt.touch(tmp_path / "f")
    assert (tmp_path / "f").exists() is not dry


@inv("I12")
def test_scope_beats_env(monkeypatch, tmp_path):
    monkeypatch.setenv("MOLT_DRY_RUN", "1")
    with molt.options(dry_run=False):
        molt.touch(tmp_path / "f")
    assert (tmp_path / "f").exists()


@inv("I5")
def test_rendering(tmp_path, capsys):
    src = tmp_path / "in put"
    with molt.options(dry_run=True):
        (molt.cat | molt.sort["-r"])(_in=src, _out=tmp_path / "out", _err=molt.STDOUT)
        molt.echo("x", _out="log", _append=True, _err="errs")
        "hello world" | molt.cat
        ("x" * 50) | molt.cat
        molt.env(_cwd="/srv", _env={"A": "1 2", "GONE": None})
        molt.make(_out=print)
    assert printed(capsys) == [
        f"[dry-run] cat | sort -r < '{src}' > {tmp_path / 'out'} 2>&1",
        "[dry-run] echo x >> log 2>> errs",
        "[dry-run] cat <<< 'hello world'",
        f"[dry-run] cat <<< {'x' * 37}...",  # truncated; shlex only quotes when needed
        "[dry-run] cd /srv && env -u GONE A='1 2' env",
        "[dry-run] make",
    ]


@inv("I5")
def test_dry_run_semantics(tmp_path, capsys):
    lines: list[str] = []
    with molt.options(dry_run=True, check=True):
        assert molt.false().ok  # nothing ran, nothing failed
        r = molt.echo("x", _out=lines.append)
        assert not lines
        assert not r.captured
        assert molt.echo("x", _out=tmp_path / "f").captured is False
        assert not (tmp_path / "f").exists()
        assert list(molt.yes) == []
        assert (molt.echo("a") | molt.cat).ok
        assert molt.vim("x", _tty=True).captured is False
    assert len(printed(capsys)) == 7


def test_missing_tools_can_be_previewed(capsys):
    with molt.options(dry_run=True):
        assert molt.surely_not_installed_tool.version().ok
    assert printed(capsys) == ["[dry-run] surely-not-installed-tool version"]  # _ -> - as for lookups
    with pytest.raises(molt.CommandNotFoundError):
        _ = molt.surely_not_installed_tool


def test_dry_run_under_a_fake_records_nothing(capsys):
    with fake(assert_all_called=False) as sh, molt.options(dry_run=True):
        sh.on("git")
        molt.git.push()
    assert sh.calls == []
    assert printed(capsys) == ["[dry-run] git push"]


def test_whole_script_dry_run(run_example, monkeypatch, tmp_path):
    src = tmp_path / "project"
    src.mkdir()
    monkeypatch.setenv("MOLT_DRY_RUN", "1")
    r = run_example("backup", str(src), str(tmp_path))
    assert r.returncode == 0, r.stderr
    assert "[dry-run] COPYFILE_DISABLE=1 tar -czf" in r.stderr
    assert list(tmp_path.glob("*.tar.gz")) == []
    assert subprocess.run(["true"], check=False).returncode == 0  # sanity: real processes still fine
    assert Path(src).exists()


def test_file_objects_are_shown_by_name(tmp_path, capsys):
    import io

    with (tmp_path / "real.log").open("w") as f, molt.options(dry_run=True):
        molt.echo("x", _out=f)
        molt.echo("x", _out=io.StringIO())
    assert printed(capsys) == [f"[dry-run] echo x > {tmp_path / 'real.log'}", "[dry-run] echo x > <StringIO>"]
