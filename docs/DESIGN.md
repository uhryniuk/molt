# pysh design

Status: living document. Every behavioural change either fits the invariants
below or changes them **in this file, in the same commit** (see
[Keeping code and design in sync](#keeping-code-and-design-in-sync)).

## 1. Core feature

> Every executable on `$PATH` is an attribute of the `pysh` module. Calling it
> runs the program with no shell in between and returns a plain `Result`.

That's the whole product. Everything else (pipes, builtins, structured output)
exists to make that one idea ergonomic, and is judged by whether it keeps the
core simple and predictable.

```python
import pysh

pysh.git["status"](short=True)              # git status --short (see T005)
pysh.ls() | pysh.grep["py"] | pysh.wc["-l"] # eager, buffered pipes
pysh.cd("/tmp")                             # in-process builtin
pysh["python3.12"]("-V")                    # names that aren't identifiers
pysh.ps("aux").parse()                      # structured rows via jc (optional)
```

### Non-goals (for now)

- **Being a shell.** No REPL, no script runner, no shell-syntax parsing (xonsh
  covers that).
- **Streaming or concurrent pipelines.** Pipes are buffered (see I7). If we need
  `yes | head`, we'll add a separate, explicit API rather than make calls lazy.
- **Async, bytes output, Windows.**
- **Re-implementing coreutils in Python** (bitfield/script, dax builtins).

## 2. Invariants

These are the design contract. Each has an ID, and every test is tagged
with the IDs it verifies (`@pytest.mark.invariant("I3")`).
`tests/test_design.py` fails if an invariant has no tests or a test cites an
unknown ID.

### I1 Resolution
`pysh.<name>` looks up `$PATH` via `shutil.which` **at access time** (no cache,
so `PATH` changes take effect immediately). If `name` isn't found, `name` with
`_` → `-` is tried. `pysh["name"]` looks up the exact name only. A miss raises
`CommandNotFound` (an `AttributeError`, so `hasattr` works). Dunder names never
resolve to commands.

### I2 No shell, ever
Commands run as an argv list straight to `exec`. No `/bin/sh`, no globbing,
no variable expansion, no quoting. Arguments are passed byte-for-byte, so shell
injection can't happen by construction. (zx/dax/Bun need careful escaping
because they parse a shell string; we don't parse one.)

### I3 Eager execution, inert binding
Calling a `Command` runs it to completion and returns a `Result`.
`Command[...]` binds arguments and **never runs anything**. There is no lazy
or unevaluated state on `Result`.

### I4 Exit codes are data
A non-zero exit does not raise by default; check `.ok` / `.returncode` /
`bool(result)`. `_check=True` opts into `CalledProcessError`.

### I5 I/O defaults
stdin is `/dev/null` unless `_in=` (str | bytes | Result) is given. stdout and
stderr are captured as text. `_tty=True` instead inherits all three streams and
captures nothing (stdout/stderr are `""`). `_in` and `_tty` are mutually
exclusive.

### I6 Arguments
Keyword arguments become flags, placed before positional arguments:
`x=True → -x`, `n=5 → -n 5`, `color="auto" → --color=auto`,
`dry_run=True → --dry-run`, `False`/`None` → omitted. Keywords starting with
`_` are **reserved for pysh options**. Unknown ones raise `TypeError`, and they
are never passed to the program.

### I7 Pipes
`Result | Command` runs the command with the left side's stdout as stdin
and returns a new `Result`. `Result | Result` raises `TypeError` explaining to
use `cmd[...]`, because the right side already ran without input.

### I8 Builtins
All builtins live in `pysh.__builtin__`. Only builtins that **must** run
in-process (they mutate this process: `cd`, `export`) shadow `$PATH` at
`pysh.<name>` and `pysh["name"]`. Everything else (`pwd`, `env`, `which`) still
resolves to the real executable.

### I9 Structured output is opt-in
`Result` is text. `.json()` parses stdout as JSON. `.parse(parser=None)` uses
the optional `jc` extra, defaulting to the command's name. The core package has
**zero runtime dependencies**.

### I10 Types match runtime
`src/pysh/__init__.pyi` declares the full public API. Type checkers can't
express `pysh["name"]`, which is a known gap.

## 3. Architecture

```
src/pysh/
  __init__.py   module __getattr__/__dir__, _PyshModule (for pysh[...]), exports
  __init__.pyi  type stub: the public API as type checkers see it
  command.py    Command (bind, call, flag mapping), resolve()
  result.py     Result (text, ok, lines, json, parse, | operator)
  _builtins.py  cd, pwd, export, env, which, path_executables, SHADOWED
```

The flow is `pysh.x` → `resolve()` → `Command` → `__call__` → `subprocess.run`
→ `Result`. All process execution goes through `Command.__call__`. There is no
second code path.

## 4. Prior art

| Project | Lang | How commands are reached | Pipes | Errors | Notes / what we take |
|---|---|---|---|---|---|
| [sh](https://sh.readthedocs.io/) | Py | `sh.ls()` dynamic `$PATH` lookup | `_in=` composition, sequential by default | raises on non-zero | Closest relative. `_`-prefixed special kwargs (we copy), `.bake()` for binding, `_out` callbacks for streaming. |
| [plumbum](https://plumbum.readthedocs.io/en/latest/local_commands.html) | Py | `local["ls"]`, `from plumbum.cmd import ls` | `ls["-l"] \| grep[".py"]`, lazy until called | raises | We copied `[]` binding. Its pipelines are lazy; ours are eager (I3). Also has `BG`, `TEE`, `FG` modifiers. |
| [xonsh](https://xon.sh/tutorial.html) | Py | full shell; unknown names run as subprocesses | real shell pipes | `$RAISE_SUBPROC_ERROR` | A language, not a library. Out of scope (non-goal). |
| [zx](https://github.com/google/zx) / [dax](https://github.com/dsherret/dax) / Bun `$` | JS/TS | `` $`cmd ${arg}` `` template strings | shell syntax, streaming | raises | They parse shell strings and must auto-escape. Our argv-only model avoids that (I2). dax ships cross-platform builtins. |
| [duct](https://docs.rs/duct) | Rust (+Py port) | `cmd!("ls")` expressions | real concurrent pipes | strict on non-zero | Separates *building* an expression from *running* it. That's the model if we ever add streaming. |
| [xshell](https://docs.rs/xshell) | Rust | `cmd!(sh, "...")` | none (defers to duct) | raises | A `Shell` object owns cwd and env. This is the argument for scoped `cd`/env instead of mutating the process. |
| [os-lib](https://docs.scala-lang.org/toolkit/os-run-process.html) | Scala | `os.proc(...).call()` / `.spawn()` | via spawn | raises by default (`check=true`) | Per-call `cwd`, `env`. A clean split between blocking and background. |
| [bitfield/script](https://github.com/bitfield/script) | Go | method chains re-implementing grep/head | in-process | error state | Same pipe feel, but without calling real programs. Not our model. |
| [nushell](https://www.nushell.sh/) / [PowerShell](https://www.nushell.sh/book/coming_from_powershell.html) | shells | native | tables / .NET objects | | The structured-output ideal. jc (I9) is our cheap approximation. |

### What this suggests for pysh

1. **Strict errors are the norm.** sh, plumbum, duct, os-lib and xshell all
   raise by default, and we deliberately don't (I4). Keep `_check`, and
   consider a module-level default (`pysh.config.check = True`) rather than
   flipping the invariant.
2. **Per-call `_cwd` / `_env`** (sh, os-lib, xshell) are cheap and avoid the
   global mutation of `cd`. They're the top candidate for the next feature.
3. **Scoped directory and env changes**: `with pysh.cd("/tmp"):` restoring the
   previous directory on exit (xshell's `push_dir`, plumbum's `local.cwd`).
4. **Streaming as a separate API**: if needed, add an explicit lazy pipeline
   type (duct/plumbum style) rather than making `Command()` lazy and breaking I3.
5. **Output redirection**: `_out="file"` / a callback (sh), for big outputs
   that shouldn't be buffered in memory.

## 5. Test plan

Tests live in `tests/` and are tagged with invariant IDs.

| ID | Must cover |
|---|---|
| I1 | attribute lookup; `_`→`-` fallback; `[]` exact (no fallback); miss → `CommandNotFound`; `hasattr` false on miss; PATH changes picked up without restart; dunders don't resolve |
| I2 | shell metacharacters (`$HOME`, `*`, `;`, `` ` ``) are passed literally |
| I3 | `[]` doesn't execute (use a command with a side effect, e.g. `touch`); call returns `Result` |
| I4 | non-zero → `Result` with `.ok` False and `bool()` False; `_check=True` raises `CalledProcessError` |
| I5 | `cat()` doesn't block (devnull); `_in` with str, bytes, Result; `_tty` captures nothing and output reaches the fd; `_in`+`_tty` → `ValueError` |
| I6 | `_flag` table; flags placed before positionals; unknown `_kw` → `TypeError` |
| I7 | multi-stage pipe; `Result \| Result` → `TypeError` mentioning brackets |
| I8 | `pysh.cd is __builtin__.cd`; `pysh["cd"]` too; `pysh.pwd` is a `Command` (not shadowed); `cd` changes cwd |
| I9 | `.json()`; `.parse()` with jc (skipped if jc missing); `pyproject` core deps empty |
| I10 | stub's public names == runtime's public names; mypy clean on `src tests` |

Tests that change process state (`cd`, `export`, PATH) must use `monkeypatch`
so they can't leak into other tests.

## 6. Keeping code and design in sync

Drift is caught mechanically where possible and by review elsewhere:

1. **Invariant traceability** (`tests/test_design.py`): parses the `### I<n>`
   headings in this file and the `invariant(...)` markers in `tests/`. It fails
   if an invariant has no test, or a test cites an invariant that doesn't exist.
   Removing or renumbering an invariant forces you to update tests, and vice versa.
2. **Stub parity** (I10 tests + `mypy src tests`): the public API can't change
   without the `.pyi` changing too.
3. **Single execution path**: a test asserts `subprocess.run` is referenced only
   in `command.py`, so new features can't bypass I2/I5/I6.
4. **Design-change rule**: a change that breaks an invariant must, in the same
   commit, edit the invariant here and add an entry to the decision log below.
   Commit messages for such changes start with `design:`.
5. **Pre-commit gate**: `uv run pytest && uv run mypy src tests` (CI later).

## 7. Decision log

Newest first. One line per decision, plus a reason.

- **2026-11-28: Reserve `_`-prefixed kwargs (I6).** A typo like `_chek=True`
  used to reach the program as `---chek`. This matches sh's convention.
- **2026-11-28: Type stub; `pysh[...]` stays untyped (I10).** mypy and pyright
  can't index modules even with a stub `__getitem__` (verified).
- **2026-11-28: `pysh["name"]` exact lookup (I1),** via a `ModuleType` subclass.
- **2026-11-28: Only `cd`/`export` shadow PATH (I8).** They can't work as
  subprocesses, and macOS ships a no-op `/usr/bin/cd`.
- **2026-11-28: `--flag=value` for long options; `-x value` for short (I6).**
  Some tools reject `--flag value`, and nearly all reject `-n=5`.
- **2026-11-28: stdin defaults to `/dev/null`; `_tty` for interactive use (I5).**
- **2026-11-28: Eager, buffered pipes with `[]` binding (I3, I7).** It's
  predictable (`pysh.rm(x)` always runs), at the cost of streaming.
- **2026-11-28: Non-zero exit returns `Result`, doesn't raise (I4).**
- **2026-11-28: Library only; Python ≥ 3.14; jc as an optional extra.**

## 8. Roadmap

Superseded by [PLAN.md](PLAN.md) and `docs/tickets/`. Summary:


1. Per-call `_cwd=` / `_env=` (I5 extension).
2. `cd` as a context manager that restores the old directory on exit.
3. Typed exact lookup `pysh.cmd("name")` to cover the I10 gap.
4. `_out=` file/callback redirection.
5. CI (GitHub Actions: pytest + mypy + pyright on 3.14).
6. Maybe: explicit streaming pipeline API (would need a new invariant).
