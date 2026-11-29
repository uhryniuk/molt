"""m.secret (T034): the process gets the value; nothing molt prints shows it."""

import logging
import subprocess

import pytest

import molt as m
from molt.testing import UnexpectedCommandError, fake

TOKEN = "s3cr3t-t0ken-value"


@pytest.fixture(autouse=True)
def _forget_secrets():
    """The registry is process-wide; don't let these values redact other tests' output."""
    from molt import _secrets

    yield
    _secrets._values.clear()


@pytest.fixture
def token() -> m.Secret:
    return m.secret(TOKEN)


def test_process_gets_the_real_value(token):
    with fake() as sh:
        sh.on("curl").calls(lambda c: " ".join(c.args))
        r = m.curl(H=f"Authorization: Bearer {token}")
    assert r.stdout == f"-H Authorization: Bearer {TOKEN}"
    assert sh.calls[0].argv[-1].endswith(TOKEN)


def test_secret_itself_never_reprs(token):
    assert repr(token) == "Secret('***')"
    assert str(token) == TOKEN  # it's still the value when used
    assert isinstance(token, str)


def test_dry_run_and_trace_redact(token, capsys, caplog):
    with m.options(dry_run=True):
        m.curl("https://api", H=f"Authorization: Bearer {token}", _env={"TOKEN": token})
    with fake() as sh, m.options(trace=True), caplog.at_level(logging.DEBUG, logger="molt"):
        sh.on("curl")
        m.curl(f"--token={token}")
    err = capsys.readouterr().err
    assert TOKEN not in err
    assert "Bearer ***" in err
    assert "TOKEN=***" in err
    assert "--token=***" in err
    assert all(TOKEN not in r.getMessage() for r in caplog.records)


def test_exceptions_redact(token):
    with fake() as sh:
        sh.on("deploy").fails(1, stdout=f"using {token}\n", stderr=f"bad token {token}\n")
        with pytest.raises(subprocess.CalledProcessError) as e:
            m.deploy(token, _check=True)
    assert TOKEN not in str(e.value)
    assert e.value.cmd == ["deploy", "***"]
    assert TOKEN not in e.value.stdout + e.value.stderr
    with fake() as sh:
        sh.on("deploy").raises(subprocess.TimeoutExpired(["deploy", TOKEN], 1))
        with pytest.raises(subprocess.TimeoutExpired) as t:
            m.deploy(token, _timeout=1)
    assert TOKEN not in str(t.value)


def test_reprs_redact(token):
    assert TOKEN not in repr(m.bake(m.sh, "-c", f"echo {token}"))
    with fake() as sh:
        sh.on("echo").calls(lambda c: c.args[0])
        r = m.echo(token)
    assert r.stdout == TOKEN  # data stays data
    assert TOKEN not in repr(r)
    assert TOKEN not in repr(sh.calls[0])
    assert TOKEN not in str(sh.calls[0])


def test_fake_errors_redact(token):
    with fake() as sh:
        sh.on("git", "push", optional=True)
        with pytest.raises(UnexpectedCommandError) as e:
            m.git.clone(f"https://user:{token}@host/repo")
        sh.unexpected.clear()
    assert TOKEN not in str(e.value)


def test_longest_secret_wins_and_empty_is_ignored():
    m.secret("abc")
    m.secret("abcdef-long")
    assert m.secret("") == ""
    from molt._secrets import redact

    assert redact("x abcdef-long y abc") == "x *** y ***"
