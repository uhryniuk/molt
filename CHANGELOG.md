# CHANGELOG

<!-- version list -->

## v0.3.2 (2026-12-03)

### Bug Fixes

- Kill the whole process group when a timed call times out
  ([#50](https://github.com/uhryniuk/molt/pull/50),
  [`2961c68`](https://github.com/uhryniuk/molt/commit/2961c68f7678f45e4f80d9b1df2ac7faff569a9a))


## v0.3.1 (2026-11-29)

### Continuous Integration

- Release workflow takes a bump input to force a patch/minor/major
  ([#49](https://github.com/uhryniuk/molt/pull/49),
  [`87df329`](https://github.com/uhryniuk/molt/commit/87df3293b2057cbc63d8fff9eb79363a9190a55b))

### Documentation

- README quickstart imports tools directly (from molt import git, ls, wc)
  ([#48](https://github.com/uhryniuk/molt/pull/48),
  [`a7531f1`](https://github.com/uhryniuk/molt/commit/a7531f1f6fc7d7472bafb7f25448f99fbae96b23))


## v0.3.0 (2026-11-29)

### Bug Fixes

- **T047**: Dry_run example merges the child's stderr instead of racing two print callbacks
  ([#42](https://github.com/uhryniuk/molt/pull/42),
  [`edce348`](https://github.com/uhryniuk/molt/commit/edce3485a44afbb58e40127055fb9fe72f4dd5a5))

- **T048**: Table example names ps columns (COMM on macOS, COMMAND on Linux)
  ([#43](https://github.com/uhryniuk/molt/pull/43),
  [`7271882`](https://github.com/uhryniuk/molt/commit/72718823b788d14fbf917977dd2cc2345a622cd6))

- **T049**: Targets example builds its command target under dry run (no docker needed)
  ([#44](https://github.com/uhryniuk/molt/pull/44),
  [`5ccbc94`](https://github.com/uhryniuk/molt/commit/5ccbc94d2470fa445d03a070a164f8c61b8d4ea4))

### Chores

- **T051**: Move examples/ into molt/examples/recipes (shipped, listed by python -m molt.examples)
  ([#46](https://github.com/uhryniuk/molt/pull/46),
  [`17ac969`](https://github.com/uhryniuk/molt/commit/17ac969569a60624fff66622214a80ac97282faa))

### Features

- **T045**: Python -m molt.examples: shipped, output-checked examples with a coverage test
  ([#40](https://github.com/uhryniuk/molt/pull/40),
  [`5bb925e`](https://github.com/uhryniuk/molt/commit/5bb925e6e7c6111e32df0f09f3e2690eebedea73))

- **T046**: Basics examples: run, flags, subcommands, results, piping, redirects, streaming
  ([#41](https://github.com/uhryniuk/molt/pull/41),
  [`79b389d`](https://github.com/uhryniuk/molt/commit/79b389d88df22d7a2c1cc05b05102d6993aab9bb))

- **T047**: Options examples ([#42](https://github.com/uhryniuk/molt/pull/42),
  [`edce348`](https://github.com/uhryniuk/molt/commit/edce3485a44afbb58e40127055fb9fe72f4dd5a5))

- **T047**: Options examples: cwd_env, timeout, retry, dry_run, tracing, sudo, terminal, scopes,
  cd_export ([#42](https://github.com/uhryniuk/molt/pull/42),
  [`edce348`](https://github.com/uhryniuk/molt/commit/edce3485a44afbb58e40127055fb9fe72f4dd5a5))

- **T048**: Toolkit examples ([#43](https://github.com/uhryniuk/molt/pull/43),
  [`7271882`](https://github.com/uhryniuk/molt/commit/72718823b788d14fbf917977dd2cc2345a622cd6))

- **T048**: Toolkit examples: require, globbing, secret, spawn, parallel, table
  ([#43](https://github.com/uhryniuk/molt/pull/43),
  [`7271882`](https://github.com/uhryniuk/molt/commit/72718823b788d14fbf917977dd2cc2345a622cd6))

- **T049**: Remote examples; fix molt.fleet under MOLT_DRY_RUN
  ([#44](https://github.com/uhryniuk/molt/pull/44),
  [`5ccbc94`](https://github.com/uhryniuk/molt/commit/5ccbc94d2470fa445d03a070a164f8c61b8d4ea4))

- **T050**: Testing examples: fake, replies, strictness, cassettes, pytest fixture
  ([#45](https://github.com/uhryniuk/molt/pull/45),
  [`94d3ef3`](https://github.com/uhryniuk/molt/commit/94d3ef314fb4c1a3bef618e78a7ceb6eed026390))

- **T052**: Docstrings point at examples; generated examples index, llms.txt, AGENTS.md
  ([#47](https://github.com/uhryniuk/molt/pull/47),
  [`dde5794`](https://github.com/uhryniuk/molt/commit/dde5794538fef6f0ad319c35f7b8dbc296847951))


## v0.2.0 (2026-11-29)

### Continuous Integration

- Drop setup-uv's unsupported python-version-file input (uv reads .python-version)
  ([#38](https://github.com/uhryniuk/molt/pull/38),
  [`ff4c161`](https://github.com/uhryniuk/molt/commit/ff4c1612990ecc9fdba7775eb1af79b03e189963))

### Documentation

- Exact ps output in the README ([#39](https://github.com/uhryniuk/molt/pull/39),
  [`39a10a5`](https://github.com/uhryniuk/molt/commit/39a10a5dd45edc437ceccd17b4d2e0b52edbe671))

- Ps -A in the README toolkit example (ps without a tty lists nothing and exits 1)
  ([#39](https://github.com/uhryniuk/molt/pull/39),
  [`39a10a5`](https://github.com/uhryniuk/molt/commit/39a10a5dd45edc437ceccd17b4d2e0b52edbe671))

### Features

- Failed commands raise by default; _check="warn" prints
  ([#39](https://github.com/uhryniuk/molt/pull/39),
  [`39a10a5`](https://github.com/uhryniuk/molt/commit/39a10a5dd45edc437ceccd17b4d2e0b52edbe671))

- Failed commands raise by default; _check="warn" prints and continues
  ([#39](https://github.com/uhryniuk/molt/pull/39),
  [`39a10a5`](https://github.com/uhryniuk/molt/commit/39a10a5dd45edc437ceccd17b4d2e0b52edbe671))


## v0.1.0 (2026-11-29)

- Initial Release
