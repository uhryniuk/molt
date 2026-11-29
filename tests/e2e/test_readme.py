"""Every ```python block in README.md runs, in order, so the docs can't drift."""

import contextlib
import re
from pathlib import Path

import pytest

import molt

ROOT = Path(__file__).resolve().parents[2]
BLOCKS = re.findall(r"```python\n(.*?)```", (ROOT / "README.md").read_text(), re.S)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """A git repo with a few commits and an in.txt, as the README assumes."""
    monkeypatch.chdir(tmp_path)
    git = molt.git["-c", "user.name=t", "-c", "user.email=t@example.com"]
    git.init(quiet=True, _check=True)
    for n in range(3):
        Path(f"f{n}.txt").write_text(f"{n}\n")
        git.add(f"f{n}.txt", _check=True)
        git.commit(m=f"commit {n}", quiet=True, _check=True)
    Path("in.txt").write_text("b\na\n")
    return tmp_path


def test_readme_has_python_blocks():
    assert len(BLOCKS) >= 3


def test_readme_blocks_run(sandbox, capsys):
    namespace: dict[str, object] = {}
    for i, block in enumerate(BLOCKS):
        # Remote examples name hosts that don't exist; show them, don't ssh.
        scope = molt.options(dry_run=True) if "m.remote(" in block else contextlib.nullcontext()
        try:
            with scope:
                exec(compile(block, f"README.md block {i}", "exec"), namespace)
        except Exception as e:  # pragma: no cover - the message is the point
            pytest.fail(f"README block {i} failed: {e!r}\n{block}")
    captured = capsys.readouterr()
    out = captured.out
    assert "[dry-run] [web1] cd /srv/app && git pull" in captured.err  # remote block: shown, not run
    assert "commit 2" in out  # the quickstart's git log loop printed
