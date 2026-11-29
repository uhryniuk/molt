"""The shipped examples (molt.examples): each runs and prints its # Output:, and together they cover every feature.

Like the design drift tests: adding an option, public name or testing API
without an example that shows it fails here.
"""

from __future__ import annotations

import inspect
import re

import pytest

import molt
import molt.testing
from molt._options import OPTION_NAMES
from molt.examples import Example, discover, find, matches, sandbox

EXAMPLES = discover()

#: Everything an example must show. A Covers: entry outside this list is a typo.
FEATURES: set[str] = (
    set(OPTION_NAMES)
    | {name for name in molt.__all__ if name != "__builtin__"}
    | {f"options({p})" for p in inspect.signature(molt.options).parameters}
    | {"cd", "export", "MOLT_DRY_RUN", "MOLT_TRACE", "MOLT_HOST", "molt.fleet"}
    | {"flags", "subcommands", "[]", "|", ">", ">>", "<", "@", "and", "or"}
    | {f"Result.{a}" for a in ("ok", "returncode", "stdout", "stderr", "stdout_bytes", "lines", "json", "table")}
    | {"Result.save", "Result.__iter__", "Result.__contains__"}
    | {f"Job.{a}" for a in ("wait", "kill", "pids", "running")}
    | {"Host.put", "Host.get", "GroupResult.ok", "GroupResult.failed"}
    | {name for name in molt.testing.__all__}
    | {f"Fake.{a}" for a in ("on", "allow", "called", "calls")}
    | {f"Rule.{a}" for a in ("returns", "fails", "calls", "raises", "then")}
    | {"molt_fake", "record", "optional", "exact", "assert_all_called"}
)

#: Features still waiting for an example (M11). Must shrink to empty, and
#: can't go stale: listing a covered feature here fails too.
NOT_YET: set[str] = set()


def ids(example: Example) -> str:
    return example.id


def test_every_feature_has_an_example():
    covered = {token for ex in EXAMPLES for token in ex.covers}
    assert covered <= FEATURES, f"unknown Covers: entries (typos?): {sorted(covered - FEATURES)}"
    assert FEATURES - covered == NOT_YET, (
        f"no example covers {sorted(FEATURES - covered - NOT_YET)}; "
        f"covered now, remove from NOT_YET: {sorted(NOT_YET & covered)}"
    )


def test_names_are_unique():
    # `python -m molt.examples NAME` must be unambiguous.
    names = [ex.name for ex in EXAMPLES]
    assert len(names) == len(set(names)), sorted(n for n in names if names.count(n) > 1)


@pytest.mark.parametrize("example", [ex for ex in EXAMPLES if ex.category != "recipes"], ids=ids)
def test_examples_say_what_they_print(example: Example):
    assert example.expected is not None or example.is_test, f"{example.id} has no # Output: block"


@pytest.mark.e2e
@pytest.mark.parametrize("example", [ex for ex in EXAMPLES if ex.expected is not None or ex.is_test], ids=ids)
def test_example_output(example: Example):
    if missing := example.missing():
        pytest.skip(f"needs {', '.join(missing)}")
    with sandbox() as cwd:
        result = example.run(cwd)
    assert result.returncode == 0, result.stdout
    if example.expected is not None:
        assert matches(example.expected, result.stdout), (
            f"{example.id} printed:\n{result.stdout}\nexpected:\n{example.expected}"
        )


# The catalog itself ------------------------------------------------------------------


def test_matches_wildcards():
    assert matches("a\nb ... d\n", "a\nb c d\n")
    assert matches("start\n...\nend", "start\n1\n2\nend\n")
    assert matches("start\n...\nend", "start\nend")
    assert matches("x   \n", "x\n")  # trailing spaces don't count
    assert not matches("a\nb", "a\nb\nc")
    assert not matches("exit ...", "exit 1\nmore")


def test_find(tmp_path):
    def ex(category: str, name: str) -> Example:
        return Example(category, name, tmp_path / f"{name}.py", "", (), (), None)

    catalog = [ex("basics", "run"), ex("basics", "results"), ex("remote", "remote")]
    assert find("run", catalog).id == "basics/run"
    assert find("basics/results", catalog).id == "basics/results"
    assert find("resu", catalog).id == "basics/results"
    assert find("remote", catalog).id == "remote/remote"  # an exact name beats a partial one
    with pytest.raises(LookupError, match="several"):
        find("basics/r", catalog)
    with pytest.raises(LookupError, match="no example"):
        find("nope", catalog)


def test_parse_header_and_output(tmp_path):
    from molt.examples import parse

    path = tmp_path / "demo.py"
    path.write_text('"""Say hi.\n\nCovers: |, >\nRequires: git\n"""\nprint("hi")\n# Output:\n# hi\n#\n# bye\n')
    example = parse(path, "basics")
    assert example is not None
    assert (example.summary, example.covers, example.requires) == ("Say hi.", ("|", ">"), ("git",))
    assert example.expected == "hi\n\nbye"
    path.write_text('"""A helper, not an example."""\n')
    assert parse(path, "basics") is None
    path.write_text('"""X.\n\nCovers: |\n"""\n# Output:\nprint(1)\n')
    example = parse(path, "basics")
    assert example is not None
    assert example.expected is None  # "# Output:" followed by code isn't a block


def test_missing_tools(tmp_path):
    example = Example("x", "y", tmp_path / "y.py", "", (), ("surely-not-installed", "sh"), None)
    assert example.missing() == ["surely-not-installed"]


def test_sandbox_has_the_files_examples_use():
    with sandbox() as root:
        assert (root / "in.txt").read_text().splitlines() == ["banana", "apple", "cherry", "apple"]
        assert (root / "app.log").is_file()
        assert (root / "src" / "pkg" / "util.py").is_file()
        log = molt.git.log(oneline=True, _cwd=root).lines()
    assert [line.split(" ", 1)[1] for line in log] == ["Add a sample log", "Add fruit", "Add the app"]
    assert not root.exists()


# python -m molt.examples ---------------------------------------------------------------


def cli(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    from molt.examples.__main__ import main

    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_cli_lists_by_category(capsys):
    code, out, _ = cli(capsys)
    assert code == 0
    assert out.startswith("basics/\n")
    assert "basics/failures" in out


def test_cli_shows_source(capsys):
    code, out, _ = cli(capsys, "failures")
    assert code == 0
    assert out.startswith(f"# {find('failures').path}\n")
    assert "# Output:" in out


def test_cli_runs_in_a_sandbox(capsys):
    code, out, _ = cli(capsys, "failures", "--run")
    assert code == 0
    assert "raised, exit 128" in out


def test_cli_covers_and_path(capsys):
    code, out, _ = cli(capsys, "--covers", "_check")
    assert code == 0
    assert "basics/failures" in out
    assert cli(capsys, "--covers", "nothing")[0] == 1
    code, out, _ = cli(capsys, "--path")
    assert out.strip() == str(find("failures").path.parent.parent)


def test_cli_errors(capsys, monkeypatch):
    code, _, err = cli(capsys, "nope")
    assert code == 1
    assert "no example matches 'nope'" in err
    with pytest.raises(SystemExit):
        cli(capsys, "failures", "--bogus")  # extra args only make sense with --run
    monkeypatch.setattr(Example, "missing", lambda self: ["docker"])
    code, _, err = cli(capsys, "failures", "--run")
    assert code == 1
    assert "needs docker" in err


def test_discover_skips_missing_categories_and_reads_tests(tmp_path):
    from molt.examples import discover as find_all

    (tmp_path / "testing").mkdir()
    (tmp_path / "testing" / "test_demo.py").write_text('"""Demo.\n\nCovers: fake\n"""\n\n\ndef test_ok():\n    pass\n')
    (tmp_path / "testing" / "plain.py").write_text('"""Plain.\n\nCovers: fake\n"""\nprint("plain")\n')
    found = find_all(tmp_path)
    assert [ex.id for ex in found] == ["testing/plain", "testing/test_demo"]
    plain, test = found
    assert (plain.expected, plain.is_test, test.is_test) == (None, False, True)
    assert "1 passed" in test.run(tmp_path).stdout  # test files run under pytest


def test_sandbox_without_git(monkeypatch):
    monkeypatch.setattr("molt.examples.shutil.which", lambda name: None)
    with sandbox() as root:
        assert not (root / ".git").exists()
        assert (root / "in.txt").is_file()


# Pointers from the code to the examples -----------------------------------------------

POINTED = (
    [(n, getattr(molt, n)) for n in molt.__all__ if n not in ("__builtin__", "STDOUT")]
    + [(n, getattr(molt.testing, n)) for n in molt.testing.__all__ if n != "ANY"]
    + [(n, getattr(molt.__builtin__, n)) for n in ("cd", "export")]
)


@pytest.mark.parametrize(("token", "obj"), POINTED, ids=[n for n, _ in POINTED])
def test_public_docstrings_point_at_an_example_that_covers_them(token: str, obj: object):
    doc = obj.__doc__ or ""
    pointers = re.findall(r"See: python -m molt\.examples (\S+)", doc)
    assert pointers, f"{token}'s docstring has no 'See: python -m molt.examples NAME' line"
    assert all(token in find(name).covers for name in pointers), f"{token}: {pointers} don't cover it"


def test_option_docs_point_at_examples():
    assert "python -m molt.examples --covers _retry" in (molt.Command.__call__.__doc__ or "")
    assert "python -m molt.examples --covers" in (molt.options.__doc__ or "")


def test_generated_index_and_llms_txt_are_current():
    from molt.examples._index import FILES

    for path, build in FILES.items():
        assert path.read_text() == build(), f"{path.name} is stale: run `make examples`"


def test_index_main_writes_the_files(tmp_path, monkeypatch, capsys):
    from molt.examples import _index

    monkeypatch.setattr(_index, "FILES", {tmp_path / "README.md": _index.readme})
    _index.main()
    assert (tmp_path / "README.md").read_text().startswith("# molt examples\n")
    assert "wrote" in capsys.readouterr().out


def test_cli_lists_one_category(capsys):
    code, out, _ = cli(capsys, "testing")
    assert code == 0
    assert out.startswith("testing/\n")
    assert "basics/" not in out
