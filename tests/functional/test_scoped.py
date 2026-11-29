"""I8 (scoped cd/export) and I12 (option precedence)."""

import asyncio
import os
import subprocess
from pathlib import Path

import pytest

import molt
from molt._options import current

inv = pytest.mark.invariant


@pytest.fixture(autouse=True)
def _restore_cwd(monkeypatch):
    monkeypatch.chdir(Path.cwd())


# I8: cd / export as context managers --------------------------------------------


@inv("I8")
def test_cd_with_restores(tmp_path):
    before = Path.cwd()
    with molt.cd(tmp_path) as here:
        assert Path.cwd() == tmp_path.resolve() == here
    assert Path.cwd() == before


@inv("I8")
def test_cd_restores_after_exception_and_nests(tmp_path):
    before = Path.cwd()
    (tmp_path / "inner").mkdir()
    seen: list[Path] = []

    def nested() -> None:
        with molt.cd(tmp_path):
            with molt.cd("inner"):
                seen.append(Path.cwd())
            seen.append(Path.cwd())
            raise RuntimeError

    with pytest.raises(RuntimeError):
        nested()
    assert seen == [(tmp_path / "inner").resolve(), tmp_path.resolve()]
    assert Path.cwd() == before


@inv("I8")
def test_bare_cd_still_applies(tmp_path):
    assert molt.cd(tmp_path) == tmp_path.resolve()
    assert Path.cwd() == tmp_path.resolve()


@inv("I8")
def test_export_with_restores(monkeypatch):
    monkeypatch.setenv("MOLT_A", "old")
    monkeypatch.setenv("MOLT_B", "")
    monkeypatch.delenv("MOLT_B")
    with molt.export(MOLT_A="new", MOLT_B="b"):
        assert molt.printenv("MOLT_A").stdout == "new\n"
        assert os.environ["MOLT_B"] == "b"
    assert os.environ["MOLT_A"] == "old"
    assert "MOLT_B" not in os.environ


@inv("I8")
def test_export_none_unsets(monkeypatch):
    monkeypatch.setenv("MOLT_GONE", "x")
    with molt.export(MOLT_GONE=None):
        assert "MOLT_GONE" not in os.environ
    assert os.environ["MOLT_GONE"] == "x"


# I12: precedence ----------------------------------------------------------------


@inv("I12")
def test_scope_sets_check():
    with pytest.raises(subprocess.CalledProcessError):
        molt.false()  # no scope: failures raise
    with molt.options(check=False):
        assert not molt.false()
        with pytest.raises(subprocess.CalledProcessError):
            molt.false(_check=True)  # per call beats the scope
    with pytest.raises(subprocess.CalledProcessError):
        molt.false()


@inv("I12")
def test_per_call_beats_baked_beats_scope():
    lenient = molt.bake(molt.false, _check=False)
    with molt.options(check=True):
        assert not lenient()  # baked beats scope
        assert not molt.false(_check=False)  # per call beats scope
        with pytest.raises(subprocess.CalledProcessError):
            lenient(_check=True)  # per call beats baked


@inv("I12")
def test_env_layers_merge():
    cmd = molt.bake(molt.env, _env={"MOLT_BAKED": "b", "MOLT_OVER": "baked"})
    with molt.options(env={"MOLT_SCOPE": "s", "MOLT_OVER": "scope"}):
        lines = cmd(_env={"MOLT_CALL": "c"}).lines()
    for expected in ("MOLT_SCOPE=s", "MOLT_BAKED=b", "MOLT_CALL=c", "MOLT_OVER=baked"):
        assert expected in lines


@inv("I12")
def test_scope_cwd_is_context_local(tmp_path):
    before = Path.cwd()
    with molt.options(cwd=tmp_path):
        assert Path(molt.pwd().stdout.strip()).resolve() == tmp_path.resolve()
        assert Path.cwd() == before  # the process didn't move
    assert Path(molt.pwd().stdout.strip()).resolve() == before.resolve()


@inv("I12")
def test_options_apply_without_with():
    scope = molt.options(timeout=9)
    try:
        assert current()["_timeout"] == 9
    finally:
        scope.__exit__(None, None, None)
    assert "_timeout" not in current()


@inv("I12")
def test_asyncio_tasks_are_isolated():
    async def strict() -> bool:
        with molt.options(check=True):
            await asyncio.sleep(0.05)
            return bool(current().get("_check"))

    async def lenient() -> bool:
        await asyncio.sleep(0.01)
        return bool(current().get("_check"))

    async def main() -> tuple[bool, bool]:
        return await asyncio.gather(strict(), lenient())

    assert list(asyncio.run(main())) == [True, False]


# bake and @ ---------------------------------------------------------------------


@inv("I3", "I11")
def test_bake_binds_args_then_flags():
    cmd = molt.bake(molt.git, "status", short=True)
    assert cmd._bound == ("status", "--short")
    assert cmd == molt.git.status[("--short",)]


@inv("I11")
def test_at_is_sugar_for_bake_cwd(tmp_path):
    assert (molt.pwd @ tmp_path) == molt.bake(molt.pwd, _cwd=tmp_path)
    r = (molt.pwd @ tmp_path)()
    assert Path(r.stdout.strip()).resolve() == tmp_path.resolve()


@inv("I3")
def test_bake_is_inert_and_keeps_options_through_binding(tmp_path):
    target = tmp_path / "f"
    cmd = molt.bake(molt.touch, _cwd=tmp_path)
    assert not target.exists()
    cmd["f"]()
    assert target.exists()


def test_bake_rejects_unknown_options():
    with pytest.raises(TypeError, match="_nope"):
        molt.bake(molt.ls, _nope=1)


def test_baked_commands_stay_hashable():
    cmd = molt.bake(molt.env, _env={"A": "1"}, _check=True)
    assert hash(cmd) == hash(molt.bake(molt.env, _env={"A": "1"}, _check=True))
    assert "_check=True" in repr(cmd)


def test_at_rejects_other_types():
    with pytest.raises(TypeError):
        _ = molt.pwd @ 3  # type: ignore[operator]
