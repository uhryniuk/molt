# molt design

> A python sheds its shell.

**molt** turns every executable on `$PATH` into a Python object, composed with
operators. It's distributed as `python-molt` and imported as `molt`.

Status: **final draft**. This is a living document. Every behavioural change
either fits the invariants below or changes them **in this file, in the same
commit** (see [§7](#7-keeping-code-and-design-in-sync)).

## 1. Core feature

> Every executable on `$PATH` is an attribute of the `molt` module. Calling it
> runs the program with no shell in between and returns a plain `Result`.
> Operators compose commands the way a shell would, without a shell.

Everything else (pipes, redirection, builtins, JSON output) exists to
make that idea pleasant to write in Python. It's judged by whether it keeps
the core simple and predictable.

```python
import molt

molt.git.status(short=True)                  # git status --short
molt.ls() | molt.grep["py"] | molt.wc["-l"]  # pipes: eager and buffered
molt.cd("/tmp")                              # in-process builtin
molt["python3.12"]("-V")                     # names that aren't identifiers
molt.gh.api("user").json()                   # JSON output, parsed
```

### Non-goals

- **Being a shell.** No REPL, no script runner, no shell-syntax parsing (xonsh
  covers that).
- **Async, bytes-typed output, Windows.**
- **Re-implementing coreutils in Python** (bitfield/script, dax builtins).
- **Implicit laziness.** Calling runs. The only deferred things are inert
  bindings (`cmd[...]`, `cmd.sub`, `cmd @ dir`, `cmd | cmd`), which run when called.

## 2. Operators

Operator overloading is molt's primary interface, not decoration. Two rules
keep it coherent (see I11):

1. **An operator never creates a third kind of object.** It either *runs
   now* and returns a `Result`, or *binds* and returns an inert `Command`.
2. **Every operator is sugar for an explicit spelling** (an `_option`, a
   method or a builtin). The explicit spelling is what gets documented and
   type-checked first.

### The table

Decided by the operator spike (T010). Every row is pinned by `tests/functional/test_operators.py` (behaviour)
and `tests/unit/test_typing.py` (types).

| Expression | Meaning | Explicit spelling | Returns |
|---|---|---|---|
| `cmd(*args, **flags)` | run | n/a | `Result` |
| `cmd[a, b]` | bind args (inert) | n/a | `Command` |
| `cmd.sub` | bind subcommand (`_`→`-`) | `cmd["sub"]` | `Command` |
| `molt["name"]` | exact lookup | `molt.cmd("name")` | `Command` |
| `result \| cmd` | run `cmd` with stdout as stdin | `cmd(_in=result)` | `Result` |
| `"text" \| cmd`, `b"..." \| cmd` | run `cmd` with that data as stdin | `cmd(_in=data)` | `Result` |
| `Path("f") \| cmd` | run `cmd` with the file as stdin | `cmd(_in=Path("f"))` | `Result` |
| `cmd > "f"` | run, stdout → file | `cmd(_out="f")` | `Result` |
| `cmd >> "f"` | run, stdout appended to file | `cmd(_out="f", _append=True)` | `Result` |
| `cmd < "f"` | run, stdin ← file (str is a **path** here) | `cmd(_in=Path("f"))` | `Result` |
| `result > "f"` | write captured stdout to a file | `result.save("f")` | same `Result` |
| `result >> "f"` | append captured stdout to a file | `result.save("f", append=True)` | same `Result` |
| `for line in result` | iterate stdout lines | `result.lines()` | `str` items |
| `"x" in result` | substring of stdout | `"x" in result.stdout` | `bool` |
| `bool(result)` | exit status 0? | `result.ok` | `bool` |
| `str(result)` | stdout | `result.stdout` | `str` |
| `cmd \| cmd`, `pipeline \| cmd` | bind a streaming Pipeline (inert) | `molt.pipe(a, b)` | `Pipeline` |
| `pipeline()`, and `>`, `>>`, `<`, `data \|` on it | run all stages concurrently | as for a Command | `Result` |
| `for line in cmd` / `pipeline` | run, yielding lines as they arrive | `molt.stream(cmd)` | `str` items |
| `a() and b()` / `a() or b()` | shell `&&` / `\|\|`: plain Python short-circuit on `bool(result)`; no overload | n/a | `Result` |
| `cmd @ "dir"` | bind working directory (inert) | `molt.bake(cmd, _cwd="dir")` | `Command` |

**Rule of thumb:** on a `Command`, `[]`, `.attr`, `@` and `| cmd` *bind*; every
other operator *runs it*. A `Pipeline` is a bound value too, with the same
running operators. On a `Result`, operators never re-run anything; they feed it
onward (`|`) or write it out (`>`, `>>`).

### Rejected

- **`&` for `&&`.** Python's `and` already is `&&` (a Result is truthy iff it
  succeeded, and calls are eager, so `make() and make.install()` short-circuits
  exactly like a shell). `&` stays reserved; it means "background" in shells.
- **`^` / methods for `||`.** `or` covers it, for the same reason.
- **`len(result)`, `int(result)`, `result == "text"`.** Ambiguous: lines or
  bytes, returncode or parsed output. Dataclass equality is kept.
- **Env operators (`cmd % {...}`, `cmd + {...}`).** Unreadable; use
  `molt.bake(cmd, _env=...)` (T016) or `_env=` (T014).

### Hazards, and how they're handled

- **Precedence.** Python binds `>>` and `&` **tighter** than `|`, and
  comparisons (`<`, `>`, `in`) **looser**:
  - `a() | b > "f"` → `(a() | b) > "f"`. Reads like a shell. ✓
  - `a() | b >> "f"` → `a() | (b >> "f")`: `b` runs **without input**, and
    then `Result | Result` raises a `TypeError` telling you to write
    `(a() | b) >> "f"`. It's loud, never silent.
- **Chained comparisons.** `cmd < "in" > "out"` is Python's
  `(cmd < "in") and ("in" > "out")`: the output is silently **not** written.
  No library can intercept this. Write `(cmd < "in") > "out"`, or
  `cmd(_in=Path("in"), _out="out")`. The README calls this out.
- **`cmd < "f"` treats a str as a path, while `_in="f"` treats it as data.**
  `<` mirrors the shell (`sort < file`); `_in` mirrors sh. `"data" | cmd` is the
  operator for data.
- **Typing.** Every row is pinned with `assert_type` in
  `tests/unit/test_typing.py` and checked by mypy and pyright (I10). The
  prototype in T010 checked all of them in both checkers.

## 3. Invariants

These are the design contract. Each has an ID, and every test is tagged
with the IDs it verifies (`@pytest.mark.invariant("I3")`).
`tests/test_design.py` fails if an invariant has no tests or a test cites an
unknown ID.

### I1 Resolution
`molt.<name>` looks up `$PATH` via `shutil.which` **at access time** (no cache,
so `PATH` changes take effect immediately). If `name` isn't found, `name` with
`_` → `-` is tried. `molt.cmd("name")` (shorthand `molt["name"]`) looks up the
exact name only, and never returns a builtin. A miss raises
`CommandNotFoundError` (an `AttributeError`, so `hasattr` works). Dunder names never
resolve to commands.

### I2 No shell, ever
Commands run as an argv list straight to `exec`. No `/bin/sh`, no globbing,
no variable expansion, no quoting. Arguments are passed byte-for-byte, so shell
injection can't happen by construction. (zx/dax/Bun need careful escaping
because they parse a shell string; we don't parse one.)

### I3 Eager execution, inert binding
Calling a `Command` runs it to completion and returns a `Result`.
`Command[...]` and attribute access (`cmd.sub`, a bound subcommand with `_`→`-`)
bind arguments and **never run anything**. A Command's own fields are
underscore-prefixed (`_name`, `_path`, `_bound`) so they never collide with
subcommand names, and underscore attributes never bind. There is no lazy
or unevaluated state on `Result`.

### I4 Failures raise, unless you say otherwise
A non-zero exit raises `molt.CommandError` (a `CalledProcessError` whose
message ends with the stderr tail), so a problem is never silent. `_check`
chooses: `True` (the default) raises; `"warn"` prints the command and its
stderr and returns the `Result`; `False` quietly returns the `Result`, whose
`.ok` / `.returncode` / `bool(result)` are then yours to inspect. It is set per
call, baked, or scoped like any option. Checks apply once, to the final outcome:
after retries, at `Job.wait()`, at the end of a stream, after every host of a
group. A `_timeout` is not an exit code: the process is killed and
`subprocess.TimeoutExpired` is raised. A timed call runs in its own process
group (all stages of a pipeline share it), and a timeout, an error or Ctrl-C
kills the whole group, so processes that the command started die with it.
Untimed calls stay in the caller's process group. `_tty` calls are not grouped,
because an interactive program must stay in the terminal's foreground group;
their timeout kills only the program.

### I5 I/O defaults
stdin is `/dev/null` unless `_in=` (str | bytes | Result) is given. stdout and
stderr are captured and decoded as UTF-8 with `surrogateescape`: decoding never
fails, and `Result.stdout_bytes` (and piping) gives back the exact bytes. `_tty=True` instead inherits all three streams and
captures nothing (stdout/stderr are `""`).

Redirection: `_in` that is a **str/bytes/Result is data**; a **path or file
object is read from**. `_out=`/`_err=` take a path (str or PathLike; truncated,
or appended with `_append=True`), a file object (real fds are handed to the
process; in-memory files get the output written afterwards), or a **callable
that receives each line as it arrives** (newline stripped). `_err=molt.STDOUT`
merges stderr into stdout. Redirected streams are not captured (`""` in the
Result, `Result.captured` is False for stdout). `_tty` excludes all of these.

Dry run: with `_dry_run` in effect (per call, `molt.options(dry_run=True)`, or
`MOLT_DRY_RUN=1`) nothing starts. The shell-equivalent line (cwd, env, pipes,
redirects) is printed to stderr as `[dry-run] ...`, and the Result is empty and
successful. A missing program resolves to its bare name so it can still be
previewed.

Trace: with `_trace` in effect (per call, `options(trace=True)` or
`MOLT_TRACE=1`), each finished command prints `+ <line>  (0.42s, exit 0)` to
stderr, using the same renderer as dry run; failures and timeouts are traced
before they raise. Every command is also logged at DEBUG to the `molt` logger.

Background: `molt.spawn(cmd, *args, **flags)` starts a job and returns a `Job`
right away (`.wait()` gives the Result, plus `.kill()`, `.running`, `.pids`). Each
stage runs in its own process group so `kill()` (SIGTERM, then SIGKILL after a
grace period) takes children with it; `with` guarantees that, and jobs left
running at interpreter exit are killed. `_check` is applied at `wait()`, and an
intentional `kill()` is never a failure.

Process options, per call: `_cwd=` (working directory for this process only),
`_env=` (merged over the current environment; a `None` value removes a
variable), `_timeout=` (seconds; see I4).

### I6 Arguments
Argv is always `path, *bound, *flags, *positionals`, so flags follow bound
subcommands (`git status --short`), precede operands (BSD `ls -l dir`), and stay
before images in `docker run --rm img`. Keyword arguments become flags:
`x=True → -x`, `n=5 → -n 5`, `color="auto" → --color=auto`,
`dry_run=True → --dry-run`, `False`/`None` → omitted, and a trailing `_` for
Python keywords (`for_="Ready" → --for=Ready`). Keywords starting with
`_` are **reserved for molt options**. Unknown ones raise `TypeError`, and they
are never passed to the program.

### I7 Pipes
`Result | Command` runs the command with the left side's stdout as stdin
and returns a new `Result` (buffered: the left side already finished).
`Command | Command` binds an inert `Pipeline`; calling it starts **every stage
concurrently, connected by OS pipes** (so `yes | head` terminates). Its Result
carries the last stage's args, stdout and exit status (bash's default, not
pipefail) and every stage's stderr in order. `_in` feeds the first stage, `_out`
takes the last stage's stdout, `_err` every stage's stderr. `for line in cmd`
(or a pipeline), aka `molt.stream(cmd)`, yields stdout lines as they arrive;
leaving the loop early kills the process(es). `Result | Result` raises `TypeError` explaining to
use `cmd[...]`, because the right side already ran without input. Piping a
Result whose stdout wasn't captured (`_out`, `_tty`) raises `TypeError`.

### I8 Builtins
All builtins live in `molt.__builtin__`. `cd` and `export` apply immediately
and, used with `with`, restore the previous directory or variables on exit (I12). Only builtins that **must** run
in-process (they mutate this process: `cd`, `export`) shadow `$PATH` at
`molt.<name>`. `molt.cmd("cd")` / `molt["cd"]` still reach the real executable. Everything else (`pwd`, `env`, `which`) still
resolves to the real executable.

### I9 Zero dependencies
`Result` is text. `.json()` parses stdout as JSON and `.table()` parses
column-aligned output (`ps`, `df`, `docker ps`, `kubectl get`, ...) into rows,
both with the standard library only. The package has **zero runtime
dependencies and no extras**.

### I10 Types match runtime
`src/molt/__init__.pyi` declares the full public API, and every operator
type-checks precisely. Type checkers can't express `molt["name"]`, which is a
known gap covered by `molt.cmd()`. `tests/unit/test_typing.py` pins the types
with `assert_type`, checked by both mypy and pyright.

### I11 Operators are sugar
Every operator either runs now (→ `Result`, or lines when iterating) or binds
(→ an inert `Command` or `Pipeline`), and
each one has an explicit, non-operator spelling with identical behaviour (§2).

### I12 Scoped defaults
Option precedence, highest first: a per-call `_option` > options baked into the
Command (`molt.bake(cmd, _opt=...)`, `cmd @ dir`) > the innermost
`molt.options(...)` scope > `MOLT_DRY_RUN` / `MOLT_TRACE` in the environment.
`_env` layers **merge** rather than replace.
`molt.options` is context-local (`contextvars`: threads and asyncio tasks are
isolated). `molt.cd`, `molt.export` and `molt.options` all share one shape:
**they apply when called, and `with` undoes them on exit.** `cd`/`export` change
the real process, like `contextlib.chdir`; `options(cwd=, env=)` is the
thread-safe alternative.

### I13 Fakes are faithful
Under `molt.testing.fake()` a script can't tell it isn't talking to real
processes by molt's behaviour: the same `Result` fields, sinks (files, file
objects, callbacks, `_err=STDOUT`), `_check` and scopes, pipe, pipeline and
iteration semantics, and byte-exact data. `tests/functional/test_parity.py`
runs every scenario against real programs and against Python stand-ins, with
one expected answer for both.

### I14 Remote keeps the guarantees
A command run through a remote transport (`_remote`, `molt.remote`, `molt.host`)
behaves as if run on the target: arguments arrive literally (shell transports
such as ssh `shlex.quote` every token into the one string they forward; exec
transports such as `docker`/`kubectl exec` pass the argv list), `_cwd`/`_env`
apply on the target, and stdin, stdout, stderr and exit status are the
target's. Trace, dry run and test fakes see the target-side command and its
host, never the transport plumbing.

## 4. Architecture

```
src/molt/
  __init__.py   module __getattr__/__dir__, _MoltModule (for molt[...]), exports
  __init__.pyi  type stub: the public API as type checkers see it
  command.py    Command, Pipeline, pipe(), stream(), bake(), resolve(); the only place processes start
  result.py     Result (text, ok, lines, json, parse, save, operators)
  _options.py   options() scopes, precedence merge (I12)
  _helpers.py   glob() and require(): in-process helpers; require probes through Command
  _secrets.py   secret(): value registry; redact() is applied wherever molt displays a command
  _table.py     parse_table(): gutter-based column detection for Result.table()
  testing.py    fake(): rules, replies, recorded calls; plugs into _execute()/resolve() (§8)
  remote.py     transports (Ssh, Exec), remote(), host(); wrap a command for its target (§9)
  _builtins.py  cd, pwd, export, env, which, path_executables, SHADOWED
```

The flow is `molt.x` → `resolve()` → `Command` (or a `Pipeline` of them) →
`_execute()` → `subprocess` → `Result`. A single command is a one-stage job:
plain `subprocess.run` when nothing streams, otherwise the Popen engine (one
thread per pipe read). All process execution goes through `_execute()` in
`command.py`. There is no second code path.

## 5. Project conventions (based on armature)

molt follows the layout and tooling of
[armature](https://github.com/uhryniuk/armature), with the improvements marked ★.

| Area | Convention |
|---|---|
| Naming | distribution `python-molt`, import `molt`, `__version__` read from `importlib.metadata` |
| Python | `>=3.14` |
| Dependencies | zero at runtime, no extras. ★ Dev tools in uv `[dependency-groups]`, not published extras |
| Lint | ruff, with armature's rule set (`I F COM N W E UP PLE PLW ANN G D B904`, google docstrings) ★ plus `B SIM RUF PT` |
| Types | mypy `strict` ★ plus pyright strict, a `.pyi` stub, and stub-parity tests |
| Tests | `tests/unit`, `tests/functional`, `tests/e2e` with markers, branch coverage (`coverage run -m pytest`) ★ plus invariant tags, design drift tests, and `tests/integration` (real docker + a kind cluster in CI) |
| Commands | `Makefile`: `check`, `test`, `lint`, `fmt` ★ `make check` is the one gate |
| CI | GitHub Actions on ubuntu and macos ★ plus a job without jc installed (proves I9) |
| Release | python-semantic-release, conventional commits ★ GitHub releases with the wheel and sdist attached (no PyPI) |
| Examples | Shipped in the package (`molt/examples/`, `python -m molt.examples`): one small script per feature with a Go-style `# Output:` block that tests check, a `Covers:` header that a test requires to cover every feature, and `recipes/` (whole scripts, each with `test_<name>.py` using `molt_fake`) |
| License | GPL-3.0 (from the GitHub repo) |

## 6. Prior art

| Project | Lang | How commands are reached | Pipes | Errors | Notes / what we take |
|---|---|---|---|---|---|
| [sh](https://sh.readthedocs.io/) | Py | `sh.ls()` dynamic `$PATH` lookup | `_in=` composition, sequential by default | raises on non-zero | Closest relative. `_`-prefixed special kwargs (we copy), `.bake()` for binding, `_out` callbacks for streaming. |
| [plumbum](https://plumbum.readthedocs.io/en/latest/local_commands.html) | Py | `local["ls"]`, `from plumbum.cmd import ls` | `ls["-l"] \| grep[".py"]`, lazy until called | raises | The operator-heavy precedent: `[]`, `\|`, `>`, `<`, `>>`, `& BG`. Lazy; we're eager (I3). |
| [xonsh](https://xon.sh/tutorial.html) | Py | full shell; unknown names run as subprocesses | real shell pipes | `$RAISE_SUBPROC_ERROR` | A language, not a library. Non-goal. |
| [zx](https://github.com/google/zx) / [dax](https://github.com/dsherret/dax) / Bun `$` | JS/TS | `` $`cmd ${arg}` `` template strings | shell syntax, streaming | raises | They parse shell strings and must auto-escape. Our argv-only model avoids that (I2). |
| [duct](https://docs.rs/duct) | Rust (+Py port) | `cmd!("ls")` expressions | real concurrent pipes | strict on non-zero | Separates *building* an expression from *running* it. The model for T019. |
| [xshell](https://docs.rs/xshell) | Rust | `cmd!(sh, "...")` | none (defers to duct) | raises | A `Shell` object owns cwd and env, which is the case for scoped `cd`/env (T015). |
| [os-lib](https://docs.scala-lang.org/toolkit/os-run-process.html) | Scala | `os.proc(...).call()` / `.spawn()` | via spawn | raises by default | Per-call `cwd`, `env` (T014). |
| [bitfield/script](https://github.com/bitfield/script) | Go | method chains re-implementing grep/head | in-process | error state | Same pipe feel without real programs. Not our model. |
| [nushell](https://www.nushell.sh/) / [PowerShell](https://www.nushell.sh/book/coming_from_powershell.html) | shells | native | tables / .NET objects | | The structured-output ideal. Out of scope; `.json()` covers tools that already emit JSON. |

## 7. Keeping code and design in sync

1. **Invariant traceability** (`tests/test_design.py`): every `### I<n>`
   heading needs at least one tagged test, and tests may only cite existing IDs.
2. **Plan integrity**: the local tickets (gitignored, see PLAN.md) are
   validated with `uv run pytest docs/tickets`.
3. **Stub parity** (I10 tests + mypy/pyright): the public API can't change
   without the `.pyi` changing too.
4. **Docs execute**: every ```python block in README.md runs in order in
   `tests/e2e/test_readme.py`, and every example's output is checked (`tests/test_examples.py`),
   so the docs can't describe an API that doesn't exist.
5. **Single execution path**: a test asserts processes are only started from
   `command.py`, so new features can't bypass I2/I5/I6.
6. **Design-change rule**: a commit that changes an invariant must also update
   this file and the decision log, and carry a `Design-Change: I<n>` footer.
   Commits use conventional-commit types (which semantic-release reads) with
   the ticket as scope: `feat(T014): per-call _cwd/_env`.
7. **Gate**: `make check` runs exactly what CI runs (`.github/workflows/ci.yml`): ruff
   format/lint, mypy and pyright strict, and pytest on Linux and macOS. Every change lands through a PR with green CI.

## 8. Testing scripts (`molt.testing`)

Goal: **testing a molt script should take fewer lines than the script.** No fake
binaries, no `$PATH` tricks, no patching `subprocess`, and no dependencies. It
works the same in plain `unittest`, in pytest, and on any machine.

```python
from molt.testing import fake

def test_report():
    with fake() as sh:
        sh.on("kubectl", "get", "pods").returns(json={"items": []})
        sh.on("kubectl", "logs").returns("panic: db down\n")
        sh.on("docker", "build").fails(1, stderr="no space left on device")
        sh.on("sort").calls(lambda call: "".join(sorted(call.stdin.splitlines(True))))

        assert main("--context", "prod") == 0

    assert sh.called("kubectl", "get", "pods", o="json")
    assert sh.calls[0].argv == ("kubectl", "--context=prod", "get", "nodes", "-o", "json")
```

### How it works: one seam

Every execution already goes through `_execute()` (I2), so `fake()` replaces
that one function's backend. Everything above it is unchanged and keeps working
under test: `[]`, `.sub`, `@`, `bake`, `|`, `>`, `<`, `data |`, pipelines,
iteration, `_out` callbacks and files, `_err=STDOUT`, `_check`, and
`molt.options` scopes. Nothing is monkeypatched.

### Decisions (spike T024)

| Question | Decision | Prior art |
|---|---|---|
| Registering | `sh.on(program, *args, **flags)`; kwargs map to flags with the same rules as calls (I6), so the test reads like the script. | molt's own I6 |
| Matching | `program` is matched by basename. `args` must appear **in order** in the argv (gaps allowed), so `on("kubectl", "get", "pods")` matches `kubectl --context=x get pods -o json`. `exact=True` for whole-argv equality. `molt.testing.ANY` matches one token. | pytest-subprocess `any()` |
| Several matching rules | The **most specific wins** (most tokens), then the latest registered, so a general `on("git")` fallback coexists with specific rules. | responses' registries |
| Replies | `.returns(stdout="", *, stderr="", returncode=0, json=None)`, `.fails(returncode=1, stderr="")`, `.calls(fn)` (fn gets a `Call`, returns str, a `Reply` or a dict), `.raises(exc)`. Chaining replies makes a sequence (`.fails(7).then.returns("ok")`); the last step repeats. `rule.hits` lists the calls a rule answered. | respx side effects |
| Unmatched calls | **Strict**: `UnexpectedCommandError` (an `AssertionError`) showing the argv and the closest rules. Nothing real runs unless `sh.allow("ls")` opts that program in. | pytest-subprocess, responses |
| Unused rules | `fake(assert_all_called=True)` by default: leaving the block with a rule never hit fails, so stale stubs don't pile up. `sh.on(..., optional=True)` opts one rule out. | responses, RESPX |
| Resolution | **Hermetic**: inside `fake()`, `molt.<name>` resolves only programs that are registered or allowed. `hasattr(molt, "docker")` is True only if the test says so, whatever the machine has. Commands resolved before the block still route through the fake. | the CI `/usr/bin/docker` bug |
| Recorded calls | `sh.calls`: a list of `Call(argv, stdin, cwd, env, timeout)`, where `env` holds only the overrides. `sh.called(...)` returns the matching calls (truthy), using the same matching as `on`. | `unittest.mock` call records |
| Pipelines | Stages run in order in-process; each stage's stdout is the next one's `call.stdin`. Exit status and stderr follow I7. | n/a |
| Threads | One process-wide active fake (not a contextvar), so worker threads in a script see it too. Nesting is supported. | n/a |
| pytest | The `molt_fake` fixture is auto-registered through a `pytest11` entry point. It needs no conftest and no extra dependency; pytest is imported only by the plugin. | RESPX's `respx_mock` |
| Record/replay | `fake(record="cassette.json")`: if the file is missing, commands without a rule run for real (buffered) and are recorded when the block succeeds; if it exists, each call replays as an exact rule on argv **and stdin** (repeats replay in order), and new or unused calls fail. Programs are stored by basename and cwd isn't matched, so cassettes are portable. | VCR / Betamax "once" |

### Faithfulness

Guaranteed by invariant I13 and checked by `tests/functional/test_parity.py`.

## 9. Remote execution (`molt.remote`)

```python
import molt as m

with m.remote("deploy@web1"):                # every command in here runs on web1
    m.git.pull(_cwd="/srv/app")
    m.systemctl.restart("api")

web = m.host("web1")                         # explicit handle
web.df("-h")
api = m.host("docker://api")                 # docker/podman/kubectl exec too
```

| Question | Decision |
|---|---|
| Shape | `_remote` is an ordinary option, so `with m.remote(...)` is an options scope, `m.host(...)` returns Commands with it baked in, and `_remote=` per call overrides (I12). |
| Targets | `"web1"`, `"user@web1"`, `"ssh://user@web1:2222?identity=..."`, `"docker://c"`, `"podman://c"`, `"kubectl://pod?namespace=&container=&context="`, a bound Command used as an exec prefix, or a `Transport` object. One string format, which `MOLT_HOST` (T042) will reuse. |
| Quoting | ssh forwards one string to a remote shell: every token is `shlex.quote`d (I2 holds remotely; a POSIX login shell is assumed). exec transports keep the argv; a cwd uses a constant `sh -c 'cd "$1" && shift && exec "$@"'` with values as parameters. |
| cwd / env | `_cwd`/`_env` apply on the target (`cd X && env -u Y K=V cmd`); nothing local changes. `m.cd`/`m.export` stay local builtins. |
| Lookup | Inside a remote scope, names aren't looked up locally; use `m.require(...)` to check the target. |
| Speed | OpenSSH connection sharing (`ControlMaster=auto`, `ControlPersist=60s`), plus `BatchMode=yes` so scripts never hang on a prompt. No paramiko. |
| Pipelines | Each stage runs on the target; data between stages flows through this machine (one transport process per stage). |
| Fakes, dry run, trace | All show the target-side command and `[host]`; `Call.host` records the target. Secrets are redacted in the forwarded string's display. |
| Groups | `m.hosts(...)` returns a `Group`; calling a command on it runs every host concurrently (`jobs`) and returns a `GroupResult` (host to Result; `.ok`, `.failed`, prefixed `str()`). A group never stops halfway, since interrupting a fleet mid-change is worse; a failure raises `GroupError` listing every failed host afterwards (as Fabric does); `_check="warn"` prints that list instead, `False` stays quiet. |
| Files | `host.put(local, remote, mode=)` / `host.get(remote, local, recursive=)`, plus group versions (`get` defaults to `"{host}/"`). Built from molt commands (`cat > path`, `tar` piped over the transport), so they work for every transport, are byte-exact, and show up in fakes, dry run and trace. `put` and `get` are the only non-command attributes on a Host. |
| sudo | `_sudo=True` / `_sudo="user"` / `options(sudo=...)` gives `sudo -n [-u user] -- [env K=V] cmd`. `_env` goes *inside* sudo because sudo resets the environment; `-n` never prompts unless `_tty`. It composes with remote (`cd X && sudo ...` on the target) and pipelines (each stage). |
| Whole scripts | `MOLT_HOST=target` is the lowest option layer (like `MOLT_DRY_RUN`): an unmodified script's commands run on the target while its Python runs here; `_local=True` keeps a call local. Several hosts can't mean "fan out every call" (a script expects one Result), so `MOLT_HOST=a,b` raises and points to `python -m molt.fleet a,b script.py`, which runs the script once per host in parallel with prefixed output. |
| Known limits | Killing a local ssh doesn't always stop the remote process without a pty (`_tty`); the ssh command line (and so any secret in it) is visible in local `ps`. |

## 10. Decision log

Newest first. One line per decision, plus a reason.

- **2026-12-03: A timeout kills the process group (I4).** `subprocess.run`
  kills only the direct child, so a grandchild (a shell's background job, a
  tool's helper) outlived the timeout, and could hold the stdout pipe open.
  Timed calls now start in a new process group with `process_group=0`, not
  `start_new_session`, so they keep the controlling terminal. They go through
  the streaming path, which kills the group on a timeout, an error or Ctrl-C.
  Ctrl-C no longer reaches a timed call's group directly, so molt kills it. Only
  timed calls are grouped, which leaves Ctrl-C as it was for everything else.

- **2026-11-29: Examples ship in the package, Go-style (M11).** An agent working
  in a user's project only sees molt in site-packages, so the examples live in
  `molt/examples/` with `python -m molt.examples` to list, read and run them.
  Each ends with an `# Output:` block that tests check (like Go's testable
  examples), and a `Covers:` header; a test requires every option, public name,
  operator and testing API to be covered, every public docstring to point at
  its example, and the generated index and `llms.txt` to be current.
- **2026-11-29: Failures raise by default; `_check="warn"` prints (I4).** A
  failing command used to return quietly, so `git log` outside a repo printed
  nothing at all. Errors now propagate like any Python error and the user
  decides to hide them: `_check=False` for a Result, `"warn"` to print and
  continue. `and`/`or` chaining and `if cmd():` tests need `_check=False`.
- **2026-11-29: Release to GitHub, not PyPI.** Install from the tag
  (`uv add git+https://github.com/uhryniuk/molt@vX.Y.Z`) or the release's wheel;
  no publisher accounts or tokens to manage.
- **2026-11-29: `Result.table()` by gutters (spike T043, T044).** Columns are
  positions blank on every line, anchored to header words; a segment with no
  header joins its left neighbour, and an all-empty segment one space after a
  header word is that header's second word (`NOMINATED NODE`). Overflowing
  values (`ps`) fall back to whitespace splitting. Validated on a corpus
  (`tests/fixtures/tables/`) plus real local `ps`/`df`. Hand-typed fixtures
  were rejected: real tools always pad consistently.
- **2026-11-29: `MOLT_HOST` and `molt.fleet` (T042).** One host means an env
  option layer; many hosts means running the script per host, which keeps a
  single Result per call. The fleet runner is written with molt itself. Also
  fixed: `_sudo` was missing from `OPTION_NAMES` (so `bake(_sudo=...)` failed);
  a drift test now ties call parameters, `options()` and `OPTION_NAMES` together.
- **2026-11-29: sudo as an option (T041).** No `sudo sh -c "..."` string building:
  the argv is prefixed, so I2 holds. The locally resolved path is kept
  (explicit, independent of root's PATH). Fixed alongside: names that aren't
  resolved (remote, dry run) map `_` to `-` like lookups do (`apt_get` gives `apt-get`).
- **2026-11-29: put/get from molt's own pieces (T040).** `cat`/`tar` over the
  transport instead of scp/`docker cp`/`kubectl cp`: one code path for every
  transport, nothing extra installed, and fakes and dry run see it. Local
  stages bake `_remote=None` so they stay local inside `m.remote()`. Dry run
  creates no local directories.
- **2026-11-29: Host groups (T039).** Built on the same `_fan_out` engine as
  `parallel()`, but never fail-fast: a half-deployed fleet is the worst outcome.
  `GroupError` lists every failed host with its last stderr line.
- **2026-11-29: `CommandError` shows stderr.** `_check` failures raise
  `molt.CommandError`, a `CalledProcessError` subclass whose message ends with
  the last 10 lines of (redacted) stderr, because a bare "exit status 125" in CI
  told us nothing.
- **2026-11-29: Remote execution as an option (spike T037, T038; I14).** Reusing
  the option machinery gives scoping, baking, precedence, trace, dry run,
  secrets and fakes for free. Transports only answer "what local argv runs this
  there". Plain OpenSSH, not paramiko: zero dependencies, real `~/.ssh/config`.
- **2026-11-29: `m.parallel()` (T036).** Built on `spawn` (each item is a Job),
  so cancellation can kill running work. Scoped options reach worker threads
  via `contextvars.copy_context`. With `_check` on (the default) it fails fast:
  the first failure kills the running jobs, skips the queue and is raised. Host groups (T039)
  will reuse this.
- **2026-11-29: `molt.spawn()` instead of `_bg=True` (T035).** A flag that changes
  the return type needs triplicated overloads of `__call__` to type precisely;
  `spawn(cmd)` is the explicit spelling and reads well in a `with`. `&` stays
  reserved. Process groups (`start_new_session`) make cleanup include
  grandchildren.
- **2026-11-29: Secrets are redacted by value (T034).** A `Secret` str subclass
  alone would lose its type in `f"Bearer {token}"`, so `m.secret()` registers
  the value and `redact()` scrubs it (longest first) in dry run, trace, logging,
  `CalledProcessError`/`TimeoutExpired`, and `Command`/`Result`/`Call` reprs.
  Process output stays data: `Result.stdout` is not altered.
- **2026-11-29: Retries (T033).** `_retry=N` means N retries (N+1 runs), with
  `m.Retry(times, delay, backoff, on, timeouts)` for control. It wraps the whole
  job (pipelines retry as a unit) inside `_execute`, so trace shows each
  attempt, fakes see each attempt, and `_check` judges only the final outcome.
  Dry run never retries.
- **2026-11-29: `m.glob`, `m.require` (T031, T032).** glob resolves relative to
  the scoped `options(cwd=)` so it agrees with where commands run, and raises on
  no match (bash's `failglob`), since a silent empty list would make `m.rm(*[])`
  do something surprising. require reports every problem at once, compares
  versions zero-padded (`1.0 == 1`), and its probes go through Command, so fakes
  and dry run apply.
- **2026-11-29: Trace mode (T030).** Printed *after* each command, so it can show
  duration and exit status. It shares `_render()` with dry run. The stdlib
  `logging` hook is free when unused (it checks `isEnabledFor` first).
- **2026-11-29: House style is `import molt as m`.** It keeps resolution lazy
  (I1), so `hasattr(m, "docker")` checks and fakes work. `from molt import git`
  works too, but resolves at import time and so fails on machines without the
  tool. `from molt import *` exports only the API, never executables: on macOS,
  `open`, `id`, `test` and `time` on `$PATH` would shadow Python names.
- **2026-11-29: The README leads with `from molt import git`.** It reads as
  plain Python and uses one calling style at first glance. `import molt as m`
  stays the style for the rest of the docs and for scripts whose tools may be
  missing, and the README says why in the section right after the quickstart.
- **2026-11-29: Dry run (I5, I12).** Just another option, so it gets scoping and
  precedence for free: `_dry_run=False` on one call runs a read-only lookup
  inside a dry-run script. `MOLT_DRY_RUN=1` turns it on with no code changes.
  It's checked first in `_execute()`, so it also beats an active test fake.
- **2026-11-28: Record/replay cassettes (T029); coverage starts before pytest.**
  Cassettes match on argv and stdin, not cwd, so they work on any machine. The
  `molt_fake` entry point imports molt before pytest-cov could start, so
  `make test` uses `coverage run -m pytest`.
- **2026-11-28: I13 Fakes are faithful; `molt_fake` pytest fixture (T026, T027).**
  The fixture is auto-registered via `pytest11` and verifies at teardown only
  when the test itself passed, so failures aren't buried under "unused rule".
- **2026-11-28: `molt.testing` design (spike T024).** One seam in `_execute()`,
  strict in both directions by default, hermetic resolution, kwargs as flags in
  matchers, most-specific-wins rules, and process-global so threads see it. See §8.
- **2026-11-28: Removed jc and `Result.parse()` (I9).** Zero dependencies, with
  no extras. Nothing used it, and vendoring it would mean 98k unchecked lines.
  `.json()` covers tools that already print JSON; anyone can call
  `jc.parse(name, result.stdout)` themselves.
- **2026-11-28: Streaming: `cmd | cmd` → Pipeline, `for line in cmd` (I7, I11; spike T019, T020).**
  Go, because `yes | head` and `tail -f | grep` are real needs that callbacks
  don't cover. A Pipeline is an inert binding like `cmd[...]`, so I3 and I11
  hold without a third kind of value. Exit status follows bash's default (last
  stage) rather than pipefail, so SIGPIPE'd producers don't fail the pipeline.
- **2026-11-28: Scoped defaults, new invariant I12 (spike T015; T016, T017).**
  One shape for `cd`/`export`/`options`: apply when called, `with` undoes.
  `cd`/`export` stay real process changes (matching `contextlib.chdir`, and
  what "cd" means); `options` uses contextvars for the thread-safe case.
  `molt.bake` binds args, flags and options; `@` is `bake(_cwd=)`.
- **2026-11-28: `_cwd`, `_env`, `_timeout` (I4, I5; T014, T018).** `_env` merges
  (sh replaces, which surprises people); `None` removes a variable, so no
  separate "replace" flag is needed. A timeout raises: it's molt killing the
  process, not the program reporting a status.
- **2026-11-28: Operator table decided (I11; spike T010).** Command operators
  run (except `[]`, `.attr`, `@`, which bind); Result operators feed or write.
  `and`/`or` are `&&`/`||` for free, so `&`/`^` stay unused. `a() | b >> f` is
  a loud TypeError rather than a binding, which keeps "operators on a Command
  run" without exceptions.
- **2026-11-28: Redirection options `_out`/`_err`/`_append`/`_in=Path` (I5, I7; T009).**
  Same convention as sh: str to `_in` is data, str to `_out` is a path. Line
  callbacks use Popen with a thread per pipe; still only inside `command.py`.
  `Result.captured` makes "nothing to pipe" an explicit error.
- **2026-11-28: `molt.cmd(name)`; `molt[name]` is exact and never a builtin (I1, I8, I11).**
  Typed spelling for the untypeable `molt[...]`, and an escape hatch to reach
  executables that builtins shadow.
- **2026-11-28: Attribute access binds subcommands (I3, I11; spike T006).**
  `molt.git.status(short=True)` → `git status --short`. The flags-placement bug
  was really "where does the subcommand go"; bound args come first, so no
  `_flags_last` escape hatch is needed. Command fields became `_name/_path/_bound`
  (the `namedtuple._fields` trick) so no public name is taken.
- **2026-11-28: Lossless UTF-8 decoding (I5).** Binary output crashed `Command.__call__`.
  `surrogateescape` keeps `.stdout: str` while preserving the bytes.
- **2026-11-28: `CommandNotFound` → `CommandNotFoundError` (I1).** PEP 8 / ruff N818;
  pre-release, so no alias.
- **2026-11-28: Every change lands via PR; CI is presubmit (PRs) and post-submit (main).**
- **2026-11-28: Operators are the primary interface; new invariant I11.**
  The user prefers operator-driven APIs. I11 keeps every operator either
  "run" or "bind", with an explicit equivalent.
- **2026-11-28: Conventions follow armature, with improvements (§5).**
- **2026-11-28: Name is molt, distributed as `python-molt`.** Every short bare
  name is taken on PyPI, and this matches armature's `python-armature`.
- **2026-11-28: GPL-3.0 license and `github.com/uhryniuk/molt` as origin.**
- **2026-11-28: Tickets are local only (`docs/tickets/`, gitignored).** The
  repo carries the design, the plan summary and the library; tickets are clutter.
- **2026-11-28: Reserve `_`-prefixed kwargs (I6).** A typo like `_chek=True`
  used to reach the program as `---chek`. This matches sh's convention.
- **2026-11-28: Type stub; `molt[...]` stays untyped (I10).** mypy and pyright
  can't index modules even with a stub `__getitem__` (verified).
- **2026-11-28: `molt["name"]` exact lookup (I1),** via a `ModuleType` subclass.
- **2026-11-28: Only `cd`/`export` shadow PATH (I8).** They can't work as
  subprocesses, and macOS ships a no-op `/usr/bin/cd`.
- **2026-11-28: `--flag=value` for long options; `-x value` for short (I6).**
  Some tools reject `--flag value`, and nearly all reject `-n=5`.
- **2026-11-28: stdin defaults to `/dev/null`; `_tty` for interactive use (I5).**
- **2026-11-28: Eager, buffered pipes with `[]` binding (I3, I7).** It's
  predictable (`molt.rm(x)` always runs), at the cost of streaming.
- **2026-11-28: Non-zero exit returns `Result`, doesn't raise (I4).** Reversed 2026-11-29.
- **2026-11-28: Library only; Python ≥ 3.14; jc as an optional extra.**
