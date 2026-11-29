# pysh implementation plan

Status: **proposed, awaiting sign-off.** Design contract: [DESIGN.md](DESIGN.md).
Tickets: [`docs/tickets/`](tickets/), one file per ticket.

## How the plan is organized

- **Milestones** (M0–M4) are shippable checkpoints with exit criteria. A
  milestone is done when all its tickets are `done` and its exit criteria hold.
- **Tickets** are numbered in dependency order: a ticket only depends on
  lower-numbered tickets, so working through them in order is always valid.
  Tickets in the same milestone without a dependency between them can be done
  in parallel.
- **Spikes** are time-boxed investigations. They produce a decision (a decision
  log entry in DESIGN.md, plus any invariant changes) rather than shippable
  code, and they gate the features that depend on them. A spike may conclude
  "don't build it", which closes or rescopes its dependent tickets.
- `tests/test_plan.py` checks that the ticket files are well formed. Every
  `depends_on` must name an existing, lower-numbered ticket, and milestones and
  invariant IDs must be real.

### Ticket workflow

1. Pick the lowest-numbered `todo` ticket whose dependencies are `done`.
2. Set `status: in-progress`. Implement it, with tests tagged by invariant.
3. If the change alters behaviour covered by an invariant, update DESIGN.md
   and the decision log in the same commit (commit prefix `design:`).
4. Gate: `uv run pytest && uv run mypy src tests` (from T002 onward, `scripts/check`).
5. Set `status: done` and commit with the ticket ID in the message: `T008: per-call _cwd/_env`.

## Dependency graph

```
M0 Foundation        001 ─┬─ 002 ── 003
                          └─ 004 ───────────────────────────┐
M1 Args & subcmds    001 ── 005 ── 006                      │
                     001 ── 007                             │
M2 Process context   001 ── 008 ── 009 ─┬─ 010              │
                                        └─ 011              │
                     001 ── 012                             │
M3 Output & stream   004 ── 013 ── 014 ── 015 ◄─────────────┘
M4 Release           016
                     006,007,010,011,012,013 ── 017
                     003,016,017 ── 018
```

## Milestones

### M0 Foundation
Make the repo safe to move fast in.
- **T001** Design doc and invariant drift checks *(done)*
- **T002** Ruff lint/format and a single `scripts/check` gate
- **T003** CI on GitHub Actions *(blocked: needs a GitHub remote)*
- **T004** Bug: non-UTF-8 output raises `UnicodeDecodeError`

**Exit:** a single command runs the whole quality gate; binary output can't crash pysh.

### M1 Arguments and subcommands
Fix the biggest everyday paper cut: subcommand CLIs (git, docker, kubectl, uv).
- **T005** Spike: argument ordering and subcommand syntax
- **T006** Subcommand access, `pysh.git.status(short=True)`
- **T007** Typed exact lookup `pysh.cmd("name")`

**Exit:** `git`/`docker`/`uv`-style CLIs work naturally with flags; every lookup
form type-checks (except the known `pysh[...]` gap).

### M2 Process context
Control where commands run, and pysh's defaults, without global mutation.
- **T008** Per-call `_cwd=` / `_env=`
- **T009** Spike: scoped defaults mechanism (contextvars vs. module config)
- **T010** Scoped `cd` / `env` context managers
- **T011** Configurable defaults (for example, `check=True` for a block)
- **T012** `_timeout=`

**Exit:** a script can run commands in another directory or env, or with strict
errors, without affecting the rest of the process.

### M3 Output control and streaming
Handle large or long-running output.
- **T013** `_out=` / `_err=` redirection (file path, file object, callback)
- **T014** Spike: streaming pipelines
- **T015** Streaming pipeline API *(conditional on T014's outcome)*

**Exit:** large output doesn't need to fit in memory; T014 has a documented
decision.

### M4 Release
- **T016** Spike: distribution name and versioning
- **T017** README and usage docs
- **T018** Release v0.1.0

**Exit:** `uv add <name>` installs pysh from PyPI.

## Open questions for sign-off

1. **Tickets as files vs. GitHub Issues.** Files work offline and are checked by
   tests. If you create a GitHub repo, I can mirror them to Issues and Milestones
   with `gh`, using the files as the source of truth.
2. **Is M3 in scope for v0.1?** If not, T018 could move ahead of it.
3. **Is Python ≥ 3.14 still OK for a public release?** It limits adoption (T016).
