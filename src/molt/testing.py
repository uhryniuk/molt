r"""Fake commands for testing molt scripts: no processes, no dependencies (DESIGN.md §8).

Example:
    from molt.testing import fake

    def test_deploy():
        with fake() as sh:
            sh.on("git", "rev-parse", "HEAD").returns("abc123\\n")
            sh.on("kubectl", "apply").returns("deployment configured\\n")
            sh.on("kubectl", "rollout", "status").fails(1, stderr="timed out")

            assert deploy() == 1

        assert sh.called("kubectl", "apply", f="k8s/")

Inside ``fake()`` nothing real runs: every command must match a rule
(``UnexpectedCommandError`` otherwise), ``molt.<name>`` only resolves programs
the test registered or allowed, and every rule must be used by the end of the
block. In pytest, the ``molt_fake`` fixture does all of this with no setup.
"""

from __future__ import annotations

import json as jsonlib
import os
import shutil
import sys
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import IO, Any, Final, Self, cast

from molt._secrets import redact
from molt.command import _arg, _Backend, _flag, _Stage, run_buffered, set_backend
from molt.result import decode, encode

__all__ = ["ANY", "Call", "Fake", "Reply", "Rule", "UnexpectedCommandError", "fake"]


class _Any:
    """Matches exactly one argv token."""

    def __repr__(self) -> str:
        return "ANY"


ANY: Final = _Any()
"""Wildcard for one token: ``sh.on("kubectl", ANY, "get", "pods")``."""

Token = str | _Any


class UnexpectedCommandError(AssertionError):
    """A command ran inside ``fake()`` that no rule matches (nothing real was run).

    See: python -m molt.examples strictness
    """


@dataclass(frozen=True, slots=True)
class Call:
    """One recorded invocation, as the process would have seen it.

    See: python -m molt.examples fake
    """

    argv: tuple[str, ...]
    stdin_bytes: bytes = b""
    cwd: str | None = None
    env: Mapping[str, str | None] = field(default_factory=dict[str, str | None])
    """Only the ``_env`` overrides (merged across layers), not the whole environment."""
    timeout: float | None = None
    host: str | None = None
    """The remote target's label (``web1``), or None for a local command."""

    @property
    def program(self) -> str:
        """Basename of ``argv[0]``, e.g. ``"git"``."""
        return Path(self.argv[0]).name

    @property
    def args(self) -> tuple[str, ...]:
        """Everything after the program."""
        return self.argv[1:]

    @property
    def stdin(self) -> str:
        """The stdin it received, decoded like process output (lossless UTF-8)."""
        return decode(self.stdin_bytes)

    def __str__(self) -> str:
        """Shell-like rendering, for error messages (secrets redacted)."""
        return redact(" ".join((self.program, *self.args)))

    def __repr__(self) -> str:
        """Dataclass-style repr with secrets redacted."""
        return redact(
            f"Call(argv={self.argv!r}, stdin={self.stdin!r}, cwd={self.cwd!r}, env={self.env!r}, "
            f"timeout={self.timeout!r}, host={self.host!r})",
        )


@dataclass(frozen=True, slots=True)
class Reply:
    """What a faked process outputs and how it exits.

    See: python -m molt.examples replies
    """

    stdout: str | bytes = ""
    stderr: str | bytes = ""
    returncode: int = 0


def _bytes(data: str | bytes) -> bytes:
    return encode(data) if isinstance(data, str) else data


Responder = Callable[[Call], "str | bytes | Reply | None"]


class Rule:
    """A registered fake. Build replies by chaining; a sequence repeats its last step.

    See: python -m molt.examples fake
    """

    def __init__(
        self,
        program: str,
        args: tuple[Token, ...],
        flags: tuple[tuple[str, ...], ...],
        *,
        exact: bool,
        optional: bool,
        stdin: bytes | None = None,
    ) -> None:
        """Use ``Fake.on()``; rules aren't built directly."""
        self.program = program
        self.stdin = stdin  # only replayed cassette rules constrain stdin
        self.args = args
        self.flags = flags
        self.exact = exact
        self.optional = optional
        self.hits: list[Call] = []
        """Calls this rule answered."""
        self._steps: list[Responder | BaseException] = []

    # building replies ------------------------------------------------------------

    def returns(
        self,
        stdout: str | bytes = "",
        *,
        stderr: str | bytes = "",
        returncode: int = 0,
        json: object = None,
    ) -> Self:
        """Exit with ``returncode`` (0) after writing ``stdout``; ``json=`` serializes it for you."""
        out = jsonlib.dumps(json) + "\n" if json is not None else stdout
        reply = Reply(out, stderr, returncode)
        self._steps.append(lambda _call: reply)
        return self

    def fails(self, returncode: int = 1, *, stdout: str | bytes = "", stderr: str | bytes = "") -> Self:
        """Exit non-zero (1 by default)."""
        return self.returns(stdout, stderr=stderr, returncode=returncode)

    def calls(self, fn: Responder) -> Self:
        """Compute the reply from the ``Call``: return stdout (str/bytes), a ``Reply``, or None."""
        self._steps.append(fn)
        return self

    def raises(self, exc: BaseException) -> Self:
        """Raise ``exc`` from the call, e.g. ``subprocess.TimeoutExpired`` or ``FileNotFoundError``."""
        self._steps.append(exc)
        return self

    @property
    def then(self) -> Self:
        """Readability for sequences: ``.fails(7).then.returns("ok")``."""
        return self

    # matching --------------------------------------------------------------------

    @property
    def specificity(self) -> int:
        """More tokens (or ``exact``) win when several rules match."""
        return len(self.args) + sum(len(f) for f in self.flags) + (1000 if self.exact else 0) + (self.stdin is not None)

    def matches(self, call: Call) -> bool:
        """Whether this rule applies to ``call``."""
        if call.program != self.program or (self.stdin is not None and call.stdin_bytes != self.stdin):
            return False
        rest = list(call.args)
        if self.exact:
            want = [*self.args, *(t for f in self.flags for t in f)]
            return len(want) == len(rest) and all(_token_eq(w, r) for w, r in zip(want, rest, strict=True))
        if not all(_contains_run(rest, f) for f in self.flags):
            return False
        it = iter(rest)  # positional tokens: in order, gaps allowed
        return all(any(_token_eq(want, got) for got in it) for want in self.args)

    def _respond(self, call: Call) -> Reply:
        self.hits.append(call)
        if not self._steps:
            return Reply()
        step = self._steps[min(len(self.hits), len(self._steps)) - 1]
        if isinstance(step, BaseException):
            raise step
        out = step(call)
        if isinstance(out, Reply):
            return out
        return Reply(out if out is not None else "")

    def __repr__(self) -> str:
        """Like the ``on(...)`` call that made it."""
        parts = [self.program, *map(str, self.args), *(t for f in self.flags for t in f)]
        return redact(f"on({' '.join(parts)}{', exact' if self.exact else ''})")


def _token_eq(want: Token, got: str) -> bool:
    return isinstance(want, _Any) or want == got


def _contains_run(tokens: list[str], run: tuple[str, ...]) -> bool:
    n = len(run)
    return any(tuple(tokens[i : i + n]) == run for i in range(len(tokens) - n + 1))


def _pattern(
    args: tuple[object, ...], flags: Mapping[str, object]
) -> tuple[tuple[Token, ...], tuple[tuple[str, ...], ...]]:
    tokens = tuple(a if isinstance(a, _Any) else _arg(a) for a in args)
    groups = tuple(tuple(_flag(k, v)) for k, v in flags.items())
    return tokens, tuple(g for g in groups if g)


class Fake(_Backend):
    """The active fake. Use ``fake()`` (or the ``molt_fake`` pytest fixture) to get one.

    See: python -m molt.examples fake
    """

    def __init__(self, *, assert_all_called: bool = True, record: str | os.PathLike[str] | None = None) -> None:
        """Use ``fake()``."""
        self.assert_all_called = assert_all_called
        self.cassette = Path(record) if record is not None else None
        self.recording = self.cassette is not None and not self.cassette.exists()
        self._recorded: list[dict[str, object]] = []
        self.rules: list[Rule] = []
        self.calls: list[Call] = []
        self.unexpected: list[Call] = []
        self._allowed: set[str] = set()
        self._lock = threading.Lock()
        self._previous: _Backend | None = None

    # registering -----------------------------------------------------------------

    def on(self, program: str, *args: object, exact: bool = False, optional: bool = False, **flags: object) -> Rule:
        """Fake ``program``. ``args`` must appear in order (gaps allowed); ``flags`` anywhere.

        Keyword flags map like calls do (I6): ``on("git", "log", n=3)`` matches
        ``git log -n 3 --oneline``. ``exact=True`` requires the whole argv.
        ``optional=True`` exempts the rule from the "every rule was used" check.
        """
        tokens, groups = _pattern(args, flags)
        rule = Rule(Path(program).name, tokens, groups, exact=exact, optional=optional)
        with self._lock:
            self.rules.append(rule)
        return rule

    def allow(self, *programs: str) -> Self:
        """Let these programs run for real (buffered) instead of being faked."""
        self._allowed.update(Path(p).name for p in programs)
        return self

    # asserting -------------------------------------------------------------------

    def called(self, program: str, *args: object, exact: bool = False, **flags: object) -> list[Call]:
        """Recorded calls matching like ``on()`` would; a list, so it's truthy when any did."""
        tokens, groups = _pattern(args, flags)
        probe = Rule(Path(program).name, tokens, groups, exact=exact, optional=True)
        return [c for c in self.calls if probe.matches(c)]

    @property
    def unused(self) -> list[Rule]:
        """Rules that never matched (excluding ``optional`` ones)."""
        return [r for r in self.rules if not r.hits and not r.optional]

    # backend (called by molt's _execute and resolve) -----------------------------

    def which(self, name: str) -> str | None:
        """Hermetic resolution: only registered or allowed programs exist."""
        if any(r.program == name for r in self.rules):
            return name
        if name in self._allowed or self.recording:
            return shutil.which(name)
        return None

    def run(
        self,
        stages: list[_Stage],
        stdin: int | IO[Any],
        data: bytes | None,
        timeout: float | None,
        *,
        tty: bool,
    ) -> tuple[int, bytes, bytes]:
        """Answer each stage from its rule, feeding stdout to the next stage."""
        if data is None:
            data = b"" if isinstance(stdin, int) else _bytes(cast("str | bytes", stdin.read()))
        returncode, stderr = 0, b""
        for stage in stages:
            cwd = stage.remote_cwd or (os.fspath(stage.proc.cwd) if stage.proc.cwd is not None else None)
            call = Call(stage.view or stage.argv, data, cwd, dict(stage.proc.overrides), timeout, stage.host)
            with self._lock:
                self.calls.append(call)
            if call.program in self._allowed or (self.recording and not self._matching(call)):
                stdin_bytes = data
                returncode, data, err = run_buffered(stage, data, timeout)
                if self.recording:
                    self._record(call, stdin_bytes, Reply(data, err, returncode))
            else:
                reply = self._match(call)._respond(call)
                returncode, data, err = reply.returncode, _bytes(reply.stdout), _bytes(reply.stderr)
            stderr += err
        if tty:
            sys.stdout.write(decode(data))
            sys.stdout.flush()
            return returncode, b"", b""
        return returncode, data, stderr

    def _matching(self, call: Call) -> list[Rule]:
        with self._lock:
            return [r for r in self.rules if r.matches(call)]

    def _record(self, call: Call, stdin: bytes, reply: Reply) -> None:
        entry: dict[str, object] = {
            "argv": [call.program, *call.args],  # basename: cassettes are portable
            "stdin": decode(stdin),
            "stdout": decode(_bytes(reply.stdout)),
            "stderr": decode(_bytes(reply.stderr)),
            "returncode": reply.returncode,
        }
        with self._lock:
            self._recorded.append(entry)

    def _replay(self, cassette: Path) -> None:
        """Turn each recorded call into an exact rule; repeated calls replay in order."""
        data = jsonlib.loads(cassette.read_text())
        rules: dict[tuple[tuple[str, ...], str], Rule] = {}
        for entry in data["calls"]:
            argv, stdin = tuple(entry["argv"]), entry["stdin"]
            rule = rules.get((argv, stdin))
            if rule is None:
                rule = Rule(argv[0], argv[1:], (), exact=True, optional=False, stdin=encode(stdin))
                rules[argv, stdin] = rule
                self.rules.append(rule)
            rule.returns(encode(entry["stdout"]), stderr=encode(entry["stderr"]), returncode=entry["returncode"])

    def _match(self, call: Call) -> Rule:
        candidates = self._matching(call)
        if candidates:
            # most specific wins; among equals, the latest registered
            return max(reversed(candidates), key=lambda r: r.specificity)
        with self._lock:
            self.unexpected.append(call)
        same = [repr(r) for r in self.rules if r.program == call.program]
        hint = f"; rules for {call.program}: {', '.join(same)}" if same else f'; add sh.on("{call.program}", ...)'
        if self.cassette is not None:
            hint = f"; it isn't in {self.cassette} (delete the cassette to re-record)"
        raise UnexpectedCommandError(f"no fake matches `{call}`{hint}")

    # context manager -------------------------------------------------------------

    def __enter__(self) -> Self:
        """Install this fake for the whole process (loading the cassette, if replaying)."""
        if self.cassette is not None and not self.recording:
            self._replay(self.cassette)
        self._previous = set_backend(self)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Uninstall, then fail on unexpected calls or unused rules."""
        self.close(verify=exc_type is None)

    def close(self, *, verify: bool = True) -> None:
        """Uninstall the fake; with ``verify``, fail on unexpected calls or unused rules."""
        set_backend(self._previous)
        if not verify:
            return
        if self.unexpected:
            # The script may have swallowed the error; the test must still fail.
            raise UnexpectedCommandError(f"unexpected command(s): {', '.join(f'`{c}`' for c in self.unexpected)}")
        if self.assert_all_called and self.unused:
            raise AssertionError(
                f"fake rule(s) never called: {', '.join(map(repr, self.unused))} (remove them, or pass optional=True)",
            )
        if self.recording and self.cassette is not None:
            self.cassette.parent.mkdir(parents=True, exist_ok=True)
            self.cassette.write_text(jsonlib.dumps({"version": 1, "calls": self._recorded}, indent=2) + "\n")


def fake(*, assert_all_called: bool = True, record: str | os.PathLike[str] | None = None) -> Fake:
    """Fake every command inside a ``with`` block; nothing real runs.

    Args:
        assert_all_called: Fail at the end of the block if a rule was never used.
        record: A JSON cassette path (VCR-style "once" mode). If it doesn't exist,
            commands without a rule run for real and are recorded, and the file is
            written when the block succeeds. If it exists, its calls replay as exact
            rules (argv and stdin) and anything new fails. Delete it to re-record.

    See: python -m molt.examples fake
    """
    return Fake(assert_all_called=assert_all_called, record=record)
