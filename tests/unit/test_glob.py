"""m.glob (T031): explicit, sorted, safe."""

from pathlib import Path

import pytest

import molt as m

inv = pytest.mark.invariant


@pytest.fixture
def tree(tmp_path, monkeypatch):
    for rel in ["b.py", "a.py", "notes.txt", ".hidden.py", "pkg/c.py", "pkg/deep/d.py"]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@inv("I2")
def test_sorted_matches(tree):
    assert m.glob("*.py") == ["a.py", "b.py"]
    assert m.glob("**/*.py") == ["a.py", "b.py", "pkg/c.py", "pkg/deep/d.py"]
    assert m.glob(Path("pkg") / "*.py") == ["pkg/c.py"]


def test_hidden_is_opt_in(tree):
    assert ".hidden.py" not in m.glob("*.py")
    assert m.glob("*.py", hidden=True)[0] == ".hidden.py"


def test_no_match_raises_unless_missing_ok(tree):
    with pytest.raises(m.NoMatchError, match=r"no files match '\*\.rs'"):
        m.glob("*.rs")
    assert issubclass(m.NoMatchError, FileNotFoundError)
    assert m.glob("*.rs", missing_ok=True) == []


def test_follows_scoped_cwd(tree, monkeypatch):
    monkeypatch.chdir("/")
    with m.options(cwd=tree / "pkg"):
        assert m.glob("*.py") == ["c.py"]
        with pytest.raises(m.NoMatchError, match="in "):
            m.glob("*.rs")
    assert m.glob(str(tree / "pkg" / "*.py")) == [str(tree / "pkg" / "c.py")]


def test_result_feeds_commands(tree):
    from molt.testing import fake

    with fake() as sh:
        sh.on("rm")
        m.rm(*m.glob("**/*.py"))
    assert sh.calls[0].args == ("a.py", "b.py", "pkg/c.py", "pkg/deep/d.py")
