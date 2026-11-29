"""m.require (T032): fail fast on missing or old tools. Faked: no processes."""

import pytest

import molt as m
from molt.testing import fake


def test_everything_present():
    with fake() as sh:
        sh.on("git", optional=True)  # only needs to exist
        sh.on("kubectl", "version", "--client").returns("Client Version: v1.29.3\nKustomize Version: v5.0.4\n")
        sh.on("docker", "--version").returns("Docker version 27.3.1, build ce12230\n")
        found = m.require("git", "kubectl>=1.28", "docker == 27.3.1")
    assert found == {"git": None, "kubectl": "1.29.3", "docker": "27.3.1"}
    assert not sh.called("git")  # existence only: no probe


def test_all_problems_reported_at_once():
    with fake() as sh:
        sh.on("kubectl").returns("Client Version: v1.27.0\n")
        sh.on("weird").returns("no digits here\n")
        sh.on("java", "-version").returns(stderr='openjdk version "21.0.2" 2024-01-16\n')  # versions on stderr
        with pytest.raises(m.MissingToolError) as e:
            m.require("docker", "kubectl>=1.28", "weird>1.0", "java>=17", "helm")
    assert str(e.value).splitlines() == [
        "requirements not met:",
        "  docker: not found",
        "  kubectl: 1.27.0 found, >=1.28 required",
        "  weird: couldn't determine its version (needs >1.0)",
        "  helm: not found",
    ]


@pytest.mark.parametrize(
    ("spec", "version", "ok"),
    [
        ("t<2", "1.9.9", True),
        ("t<2", "2.0", False),
        ("t!=1.0", "1.0.1", True),
        ("t!=1.0", "1.0.0", False),
        ("t>1.2", "1.2.1", True),
        ("t<=1", "1.0", True),
    ],
)
def test_operators(spec, version, ok):
    with fake() as sh:
        sh.on("t").returns(f"t {version}\n")
        if ok:
            m.require(spec)
        else:
            with pytest.raises(m.MissingToolError):
                m.require(spec)


def test_bad_spec():
    with pytest.raises(ValueError, match="can't parse"):
        m.require("kubectl >= ")


def test_dry_run_checks_existence_only(capsys):
    with m.options(dry_run=True):
        assert m.require("sh>=999") == {"sh": None}
    assert capsys.readouterr().err == ""


def test_real_tools():
    found = m.require("sh", "git>=1.0")
    assert found["git"] is not None
