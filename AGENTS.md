# Notes for agents

- molt ships runnable examples for every feature. Before guessing at the API, run
  `python -m molt.examples` to list them, `python -m molt.examples NAME` to read one, and
  `python -m molt.examples --covers FEATURE` (e.g. `_retry`, `options(sudo)`, `Fake.on`) to find one.
- Failed commands raise `molt.CommandError`; pass `_check=False` to get the `Result` instead,
  or `_check="warn"` to print the error and continue.
- Working on molt itself: `make check` is the one gate (what CI runs). New options and public
  names need an example (`src/molt/examples/`, with `Covers:` and a `# Output:` block), and
  `make examples` regenerates the index and `llms.txt`. Design and invariants: `docs/DESIGN.md`.
