"""Drift checks between docs/DESIGN.md and the code/tests. See DESIGN.md §6."""

import ast
import re
from pathlib import Path

import molt
from molt import _builtins

import pytest

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs" / "DESIGN.md"
TESTS = ROOT / "tests"
STUB = ROOT / "src" / "molt" / "__init__.pyi"


def design_invariants() -> set[str]:
    return set(re.findall(r"^### (I\d+)\b", DESIGN.read_text(), flags=re.M))


def cited_invariants() -> dict[str, set[str]]:
    """Map invariant ID -> test names citing it, via pytest.mark.invariant / inv(...)."""
    cited: dict[str, set[str]] = {}
    for path in TESTS.glob("test_*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.FunctionDef):
                continue
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call):
                    continue
                f = dec.func
                name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
                if name not in {"invariant", "inv"}:
                    continue
                for arg in dec.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        cited.setdefault(arg.value, set()).add(f"{path.name}::{node.name}")
    return cited


def test_design_doc_declares_invariants():
    assert design_invariants(), "no '### I<n>' headings found in DESIGN.md"


def test_every_invariant_is_tested():
    missing = design_invariants() - cited_invariants().keys()
    assert not missing, f"invariants with no tests: {sorted(missing)}"


def test_tests_only_cite_real_invariants():
    unknown = cited_invariants().keys() - design_invariants()
    assert not unknown, f"tests cite invariants not in DESIGN.md: {sorted(unknown)}"


# I10 Types match runtime -------------------------------------------------------


def stub_public_names() -> set[str]:
    names: set[str] = set()
    for node in ast.parse(STUB.read_text()).body:
        if isinstance(node, ast.ImportFrom):
            names |= {a.asname or a.name for a in node.names}
        elif isinstance(node, ast.FunctionDef):
            names.add(node.name)
    return {n for n in names if not n.startswith("__")}


def runtime_public_names() -> set[str]:
    return {n for n in molt.__all__ if not n.startswith("__")} | set(_builtins.SHADOWED)





@pytest.mark.invariant("I10")
def test_stub_matches_runtime_public_api():
    assert stub_public_names() == runtime_public_names()
    for name in stub_public_names():
        assert getattr(molt, name) is not None


@pytest.mark.invariant("I10")
def test_stub_all_matches_runtime_all():
    tree = ast.parse(STUB.read_text())
    stub_all = next(
        ast.literal_eval(n.value)
        for n in tree.body
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "__all__" for t in n.targets)
    )
    assert sorted(stub_all) == sorted(molt.__all__)
