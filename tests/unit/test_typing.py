"""I10: the public API type-checks precisely.

Checked statically by mypy (all tests) and pyright (this file); assert_type is a
no-op at runtime, so pytest only confirms the expressions evaluate.
"""

from typing import assert_type

import pytest

import molt

inv = pytest.mark.invariant


@inv("I10")
def test_public_api_types() -> None:
    assert_type(molt.ls, molt.Command)
    assert_type(molt.cmd("ls"), molt.Command)
    assert_type(molt.git.status, molt.Command)
    assert_type(molt.grep["x"], molt.Command)
    assert_type(molt.echo("x"), molt.Result)
    assert_type(molt.echo("x") | molt.cat, molt.Result)
    assert_type(molt.echo("x").stdout_bytes, bytes)
    assert_type(molt.echo("x").lines(), list[str])
