# molt implementation plan

Status: **final draft.** Design contract: [DESIGN.md](DESIGN.md).
Tickets live locally in `docs/tickets/` (gitignored, one file per ticket)
and are not part of the repo. This file is the public summary.

## How the plan is organized

- **Milestones** (M0–M10) are shippable checkpoints with exit criteria.
- **Tickets** are numbered in dependency order: a ticket only depends on
  lower-numbered tickets, so taking them in order is always valid. Tickets
  without a dependency between them can be done in parallel.
- **Spikes** are time-boxed investigations. They produce a decision (a
  decision log entry in DESIGN.md, plus any invariant changes) and rescope the
  tickets that depend on them. A spike may conclude "don't build it".
- `uv run pytest docs/tickets` validates the local tickets: dependencies
  exist, are lower-numbered and are never in a later milestone, and a `done`
  ticket has only `done` dependencies.

### Ticket workflow

1. Pick the lowest-numbered `todo` ticket whose dependencies are `done`.
2. Set `status: in-progress`, then implement it with tests tagged by invariant.
3. If an invariant changes, update DESIGN.md and its decision log in the same
   commit, and add a `Design-Change: I<n>` footer.
4. Gate: `make check` locally, then a PR. Merge once CI is green.
5. Set `status: done`. Use a conventional commit with the ticket as scope:
   `feat(T014): per-call _cwd/_env`.

## Dependency graph

```
M0 Foundation        T001 ✓ ── T002 ✓ ─┬─ T003 ── T004
                                       └─ T005
M1 Lookup & args     T002 ── T006 ── T007
                     T002 ── T008
M2 Operators         T005 ── T009
                     T006, T009 ── T010 ─┬─ T011  redirection operators
                                         ├─ T012  Result protocol
                                         └─ T013  conditional chaining
M3 Process context   T002 ── T014 ── T015 ─┬─ T016  scoped cd/env (+ @ if T010 accepts it)
                                           └─ T017  configurable defaults
                     T002 ── T018
M4 Streaming         T009, T010 ── T019 ── T020   (not required for v0.1.0)
M5 Docs              T007 T008 T011 T012 T013 T016 T017 T018 ── T021
M6 Release           T004 ── T022 ── T023 ◄── T021
M7 Testability       T020 ── T024 ── T025 ─┬─ T026  pytest fixture
                                         ├─ T027  fake/real parity suite (I13)
                                         ├─ T028  dogfood + README "Testing"
                                         └─ T029  record/replay cassettes
M8 Power-ups         T029 ── T030 trace ─┬─ T032 require
                                         ├─ T033 retry
                                         └─ T034 secrets
                     T029 ── T031 glob
                     T029 ── T035 background jobs ── T036 parallel
M9 Remote            T030,T034,T035 ── T037 ── T038 ─┬─ T039 host groups (+T036) ─┐
                                                     ├─ T040 put/get ───────────┼─ T042 MOLT_HOST=web1
                                                     └─ T041 sudo ──────────────┘
M10 Tables           T029 ── T043 ── T044
```

## Milestones

### M0 Foundation
- **T001** Design doc and invariant drift checks *(done)*
- **T002** Rename to molt / `python-molt` *(done)*
- **T003** Tooling at armature parity, plus improvements
- **T004** CI on GitHub Actions
- **T005** Bug: non-UTF-8 output raises `UnicodeDecodeError`

**Exit:** `make check` is the single gate, CI is green on Linux and macOS, and
binary output can't crash molt.

### M1 Lookup and arguments
- **T006** Spike: argument ordering and subcommand syntax
- **T007** Subcommand access, `molt.git.status(short=True)`
- **T008** Typed exact lookup, `molt.cmd("name")`

**Exit:** git/docker/uv-style CLIs work naturally, and every lookup form type-checks.

### M2 Operators
- **T009** Redirection options `_out=` / `_err=` / `_in=Path`, the explicit spellings
- **T010** Spike: operator algebra
- **T011** Redirection operators (`>`, `>>`, `<`)
- **T012** Result protocol (iteration, `in`, and the rest of the dunder surface)
- **T013** Conditional chaining (`&` and friends)

**Exit:** every row of the DESIGN.md §2 operator table is shipped or explicitly
rejected, everything type-checks, and I11 holds.

### M3 Process context
- **T014** Per-call `_cwd=` / `_env=`
- **T015** Spike: scoped defaults mechanism
- **T016** Scoped `cd` / `env` (and `@` cwd binding, if T010 accepts it)
- **T017** Configurable defaults (`with molt.options(check=True)`)
- **T018** `_timeout=`

**Exit:** a script can run commands with a different directory, env or
strictness without affecting the rest of the process.

### M4 Streaming (gated by spike)
- **T019** Spike: streaming pipelines
- **T020** Streaming pipeline API *(conditional)*

### M5 Docs
- **T021** README, examples and docs, with executed code samples. The README
  stays short and is only rewritten here, once the features have landed.

### M6 Release
- **T022** Release pipeline (semantic-release + GitHub releases)
- **T023** Release v0.1.0

**Exit:** `uv add git+https://github.com/uhryniuk/molt@v0.1.0` works.

### M7 Testability
The biggest gap in scripting: scripts are never tested. molt should make a
script's test as short as the script.
- **T024** Spike: the testing API (DESIGN.md §8)
- **T025** `molt.testing.fake()`: one seam in `_execute()`, rules, replies, recorded calls, hermetic resolution
- **T026** Zero-config pytest fixture `molt_fake` (an entry point; pytest is still not a dependency)
- **T027** Parity suite: identical scenarios against real processes and the fake (new invariant I13)
- **T028** Dogfood: the examples' tests use `fake()`; a "Testing your scripts" section in the README
- **T029** Record/replay: run once against real tools, then replay from a JSON cassette

**Exit:** testing a molt script needs no fake binaries, no `$PATH` tricks and
no subprocess patching, and passes the same way on any machine.

Order is by payoff: quick, daily-useful wins first. Each also builds a piece the
big remote milestone needs (trace's renderer, secret redaction, background jobs,
the parallel engine).

### M8 Everyday power-ups
- **T030** Trace mode (`MOLT_TRACE=1`, like `set -x`)
- **T031** `m.glob()`: molt never expands `*`, so make it explicit and safe
- **T032** `m.require("docker", "kubectl>=1.28")`: fail fast
- **T033** Retries (`_retry=3`, `m.Retry(...)`)
- **T034** `m.secret()`, redacted in dry run, trace and errors
- **T035** Background processes (`_bg=True`) with guaranteed cleanup
- **T036** `m.parallel()`: fan out with ordered Results

**Exit:** the daily papercuts of scripting (`set -x`, globs, flaky commands,
leaked tokens, `&` cleanup, `xargs -P`) each have a one-liner that's tested and
faked like everything else.

### M9 Remote: Ansible-style reach with molt's guarantees
plumbum/Fabric/pyinfra parity (remote machines, groups, put/get, sudo), plus
what none of them combine: no-shell quoting, test fakes, dry run, trace.
- **T037** Spike: remote execution design (transports, quoting, connection reuse, interplay)
- **T038** `with m.remote("web1"):` / `m.host("web1")`, plus docker/kubectl exec transports
- **T039** Host groups: `m.hosts(...)` returning a GroupResult (built on T036)
- **T040** `put`/`get` file transfer for every transport
- **T041** sudo / become
- **T042** `MOLT_HOST=web1 python deploy.py`: an unmodified script runs against a host or fleet

**Exit:** a deploy script written once runs locally, on one host or on a fleet;
it's tested with `molt_fake` and previewed with dry run.

### M10 Tables
- **T043** Spike: parsing table output (a corpus from real tools), then **T044** `Result.table()`

### M11 Examples
One small, runnable example per feature, shipped inside the package so people
and agents find them where molt is installed (`python -m molt.examples`).
Go-style: each file ends with a `# Output:` block that tests compare against.
Its `Covers:` header names the features it shows, and a test fails if any
option, public name, operator or testing API is covered by no example.

- **T045** Catalog: example format, runner, `python -m molt.examples`, coverage test
- **T046** `basics/` · **T047** `options/` · **T048** `toolkit/` · **T049** `remote/` · **T050** `testing/`
- **T051** Move the scripts in `examples/` to `molt/examples/recipes/`
- **T052** `See:` pointers in docstrings, generated index, `llms.txt`, `AGENTS.md`; coverage complete
- **T053** Release v0.3.0

## Releasing

Actions → **release** → Run workflow. The version comes from conventional
commits (`feat:` → minor, `fix:` → patch while on 0.x); the first release is
v0.1.0. Pick `bump: patch` (or minor/major) to release changes the commits alone
wouldn't, like docs. It tags `vX.Y.Z`, updates CHANGELOG.md, and creates a GitHub release
with the wheel and sdist attached. Check it with
`uv add git+https://github.com/uhryniuk/molt@vX.Y.Z`.
