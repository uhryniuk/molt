"""I10: the public API type-checks precisely.

Checked statically by mypy (all tests) and pyright (this file); assert_type is a
no-op at runtime, so pytest only confirms the expressions evaluate.
"""

from collections.abc import Iterator
from typing import assert_type

import pytest

import molt
from molt._options import Scope
from molt.testing import Call, Fake, Rule, fake

inv = pytest.mark.invariant


@inv("I10")
def test_public_api_types(tmp_path: object, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(str(tmp_path))  # the redirection rows write a file named "f"
    assert_type(molt.ls, molt.Command)
    assert_type(molt.cmd("ls"), molt.Command)
    assert_type(molt.git.status, molt.Command)
    assert_type(molt.grep["x"], molt.Command)
    assert_type(molt.echo("x"), molt.Result)
    assert_type(molt.echo("x") | molt.cat, molt.Result)
    assert_type(molt.echo("x").stdout_bytes, bytes)
    assert_type(molt.echo("x").lines(), list[str])
    assert_type(molt.echo > "f", molt.Result)
    assert_type(molt.echo >> "f", molt.Result)
    assert_type(molt.sort < "f", molt.Result)
    assert_type("data" | molt.cat, molt.Result)
    assert_type(b"data" | molt.cat, molt.Result)
    assert_type(molt.echo("x") > "f", molt.Result)
    assert_type(molt.echo("x") >> "f", molt.Result)
    assert_type(molt.echo("x") | molt.grep["x"] > "f", molt.Result)
    assert_type(list(molt.echo("x")), list[str])
    assert_type("x" in molt.echo("x"), bool)
    assert_type(molt.false(_check=False) or molt.echo("x"), molt.Result)
    assert_type(molt.pwd @ "d", molt.Command)
    assert_type(molt.yes | molt.head["-n", "1"], molt.Pipeline)
    assert_type((molt.yes | molt.head["-n", "1"])(), molt.Result)
    assert_type(molt.echo("x") | (molt.cat | molt.cat), molt.Result)
    assert_type(list(molt.printf["x"]), list[str])
    assert_type(molt.stream(molt.cat, _in="x"), Iterator[str])
    assert_type(molt.bake(molt.ls, "x", l=True, _check=True), molt.Command)
    with molt.options(check=False) as scope:
        assert_type(scope, Scope)
    with molt.cd(".") as here:
        assert_type(here, molt.__builtin__.DirChange)
    with molt.export(MOLT_TYPING="1") as change:
        assert_type(change, molt.__builtin__.EnvChange)


@inv("I10")
def test_testing_api_types() -> None:
    with fake(assert_all_called=False) as sh:
        assert_type(sh, Fake)
        assert_type(sh.on("git", "status", short=True).returns("x"), Rule)
        assert_type(sh.on("git").fails(2).then.calls(lambda call: call.stdin), Rule)
        assert_type(sh.called("git"), list[Call])
        assert_type(sh.calls, list[Call])
