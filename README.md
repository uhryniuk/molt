# molt

> A python sheds its shell.

Every executable on your `$PATH`, as a Python object you compose with operators.
No shell is ever involved: arguments go straight to the program, so there is
nothing to quote and nothing to inject.

Pipes and redirects, dry run and trace, retries, secrets, background jobs,
parallel runs, column-output parsing, ssh / docker / kubectl remotes with sudo
and file transfer, and test fakes, in one small library.

```sh
uv add git+https://github.com/uhryniuk/molt@v0.3.0
# or: pip install git+https://github.com/uhryniuk/molt@v0.3.0
```

Python 3.14+, Linux and macOS. Zero dependencies. Wheels are attached to each
[GitHub release](https://github.com/uhryniuk/molt/releases).

## Quickstart

```python
from molt import git, ls, wc  # any program on your $PATH

r = git.status(short=True)           # runs: git status --short
print(r.ok, r.returncode, r.stdout)  # a Result

ls(l=True, color="never")            # flags from kwargs: ls -l --color=never
n = ls() | wc["-l"]                  # pipe a Result into a command; [] binds args
for line in git.log(oneline=True, n=3):  # iterate a Result's output lines
    print(line)
for line in git.log["--oneline"]:    # or, uncalled, stream lines as they arrive
    print(line)
```

### `import molt as m`

Importing a tool by name looks it up on `$PATH` right away, so the import fails
on a machine that doesn't have it. For tools that might be missing, import the
module instead: each `m.<tool>` is looked up when it's used. The rest of this
README uses that style, since the module also holds the helpers
(`m.options`, `m.secret`, `m.parallel`, ...). The two mix freely:

```python
import molt as m

if not hasattr(m, "docker"):  # m.docker is only looked up here
    print("no docker here; skipping the container checks")
```

### When a command fails

It raises, like any Python error, with the command's stderr in the message:

```
molt.CommandError: Command '['git', 'log', '-n', '3']' returned non-zero exit status 128.
stderr:
  fatal: not a git repository (or any of the parent directories): .git
```

You decide what to do with it, per call or for a whole block:

```python
r = m.git.rev_parse(verify="no-such-ref", _check=False)  # quiet: the failure is a Result
if not r:
    print("no such ref:", r.returncode)
m.ls("missing.txt", _check="warn")       # print the error and keep going
with m.options(check=False):
    found = m.grep("needle", "in.txt")    # grep exits 1 on no match; that's an answer here
```

## Cheat sheet

| You write | What happens |
|---|---|
| `m.ls("-la")` | runs `ls -la`, returns a `Result` |
| `m.git.status(short=True)` | `git status --short` (attributes are subcommands) |
| `m.grep["py"]` | binds args; nothing runs until it's called |
| `m.ls() \| m.grep["py"]` | pipes the Result's stdout into `grep py` |
| `m.yes \| m.head["-n", 3]` | a streaming `Pipeline`: call it, or iterate it |
| `"text" \| m.wc["-c"]` | stdin from data |
| `m.sort < "in.txt"` | stdin from a file |
| `m.ls > "out.txt"`, `>>` | stdout to a file (overwrite, append) |
| `m.make @ "build"` | binds a working directory |
| `m.make() and m.make.install()` | the shell's `&&`; `m.test(_check=False) or m.fix()` is `\|\|` |
| `m.systemctl.restart("api", _sudo=True)` | `sudo -n -- systemctl restart api` |
| `m.curl(url, H=f"Authorization: {m.secret(tok)}")` | the real token is passed; logs and errors show `***` |
| `for line in m.tail["-f", "app.log"]` | streams lines; `break` kills the process |
| `with m.spawn(m.kubectl.port_forward["svc/api", "8080:80"]):` | runs in the background; killed (with its children) when the block exits |
| `m.parallel((m.curl[u] for u in urls), jobs=8)` | runs them concurrently; Results in order; the first failure stops the rest and raises |
| `m.kubectl.get.pods().table()` | column output as rows: `[{"NAME": "api-7f9", "STATUS": "Running", ...}]` |
| `m["python3.12"]`, `m.cmd("python3.12")` | names that aren't identifiers |
| `m.rm(*m.glob("build/**/*.o"))` | globs are explicit (no shell expands `*`), sorted, and fail on no match |
| `m.require("docker", "kubectl>=1.28")` | fail fast, listing every missing or outdated tool |

Every operator has a plain spelling too: see the table in
[DESIGN.md](docs/DESIGN.md#2-operators).

## Options

Keyword arguments starting with `_` configure the run instead of becoming flags:

```python
from pathlib import Path

m.sort(_in="b\na\n")                     # stdin: str/bytes/Result are data...
m.sort(_in=Path("in.txt"))               # ...a Path is a file
m.ls(_out="listing.txt", _err=m.STDOUT)  # redirect; callables get each line
m.env(_env={"DEBUG": "1"}, _cwd="/tmp")  # per call; os.environ is untouched
m.sleep(1, _timeout=5)                   # kill and raise after 5s
```

| Option | Does |
|---|---|
| `_in`, `_out`, `_err`, `_append` | stdin / stdout / stderr: data, a `Path`, a file, a callback, `m.STDOUT` |
| `_cwd`, `_env` | working directory; variables merged over `os.environ` (`None` removes one) |
| `_timeout` | seconds before the process tree is killed |
| `_check` | on failure: raise `m.CommandError` (`True`, the default), print and continue (`"warn"`), or return quietly (`False`) |
| `_retry` | `_retry=3`, or `m.Retry(times=5, delay=1, backoff=2, on={7, 28})` |
| `_tty` | hand the terminal to an interactive program (`m.vim("notes.md", _tty=True)`) |
| `_sudo` | `True` for root, `"deploy"` for a user; works locally and remotely |
| `_remote`, `_local` | run on a host or container; `_local=True` keeps one command here |
| `_dry_run`, `_trace` | print instead of running; print after running |

Any of them can be set for a whole block with a scope (per call beats baked
beats scope beats environment variable):

```python
with m.options(timeout=60, retry=2), m.cd("."):
    m.git.status()                                    # retried twice, then raises

build = m.bake(m.git, "log", oneline=True, _cwd=".")  # reusable, inert
build(n=1)
```

**Dry run.** Set `MOLT_DRY_RUN=1` to see what a script would do without
changing it; commands are printed and nothing runs:

```sh
$ MOLT_DRY_RUN=1 python deploy.py
[dry-run] cd /srv && env KUBECONFIG=/tmp/kc kubectl apply -f k8s/
[dry-run] git tag v1.2.0
```

**Trace.** `MOLT_TRACE=1` prints each command after it runs, like `set -x`:
`+ kubectl apply -f k8s/  (0.82s, exit 0)`. Every command is also logged at
DEBUG to the `molt` logger.

Inside code these are `with m.options(dry_run=True, trace=True):` or `_dry_run=True` / `_trace=True` per call.
A call that passes `_dry_run=False` still runs for real, which is handy for
read-only lookups the script needs in order to continue.

`m.cd` and `m.export` take effect immediately, and undo themselves at the
end of a `with` block. `m.options` is the thread-safe, context-local version.

## Script toolkit

The things every ops script ends up reimplementing:

```python
m.require("git", "python3>=3.8")          # fail fast, listing every missing or outdated tool
notes = m.glob("*.txt")                   # sorted; ** recurses; raises m.NoMatchError on no match
m.wc("-l", *notes)

with m.spawn(m.sleep[30]) as job:         # background; job.pids, job.running, job.wait(), job.kill()
    assert job.running                    # leaving the block kills it and its children

outs = m.parallel((m.echo[n] for n in range(5)), jobs=3)  # Results in input order
procs = m.ps("-A", "-o", "pid,comm").table()  # [{"PID": "1", "COMM": "/sbin/launchd"}, ...]
token = m.secret("hunter2")
m.echo(token, _trace=True)                # + echo ***  (0.00s, exit 0)
```

`table()` handles `ps`, `df`, `docker ps`, `kubectl get`, `systemctl`, `lsblk`
and friends (multi-word headers, right-aligned numbers, empty cells);
`table(columns=[...])` renames the columns.

## Remote: run it over there

The same script logic, with the commands running on another machine, container
or pod. Arguments are quoted for the remote shell, so nothing is injected:

```python
with m.remote("deploy@web1"):                # ssh; also "docker://api", "kubectl://pod?namespace=prod"
    m.git.pull(_cwd="/srv/app")
    m.systemctl.restart("api", _sudo=True)    # sudo -n -- systemctl restart api

web = m.host("web1")                         # or a handle: web.df("-h")
web.put("dist/app.tar.gz", "/srv/releases/")  # files or directories, any transport
fleet = m.hosts("web1", "web2", "web3")      # every host at once
print(fleet.uptime())                        # web1 | 10:02 up 3 days ...
```

- **Targets:** `web1`, `deploy@web1`, `ssh://web1:2222`, `docker://api`,
  `podman://api`, `kubectl://pod?namespace=prod&container=app&context=kind`.
  ssh reuses one connection per host (ControlMaster) and never prompts.
- **Groups** return a `GroupResult`: a mapping of host to `Result`, with
  `.ok` and `.failed`. Every host runs, then `m.GroupError` lists every failed
  one (`_check="warn"` prints that list, `False` stays quiet).
  `fleet.get("/var/log/app.log")` fetches into `web1/`, `web2/`, and so on.
- **Files:** `put` copies a file or directory and `get` a file (a directory with
  `recursive=True`), byte for byte over any transport; `mode=` sets permissions.
- Trace, dry run and test fakes all show the remote command with `[web1]`,
  and `call.host` lets a test assert where it ran.

Or point a whole, unmodified script at a host; its logic runs here, its
commands run there (`_local=True` keeps a command on this machine):

```sh
MOLT_HOST=deploy@web1 python deploy.py
python -m molt.fleet web1,web2,web3 deploy.py    # once per host; output prefixed by host
```

## Testing your scripts

Fake the commands, run your code, check the result. Nothing real runs, and the
test passes the same way on any machine:

```python
from molt.testing import fake

def disk_usage(path: str) -> str:  # the code under test
    return m.df("-h", path).lines()[-1].split()[4]

with fake() as sh:
    sh.on("df").returns("Filesystem Size Used Avail Use% Mounted\n/dev/sda1 100G 42G 58G 42% /\n")
    assert disk_usage("/") == "42%"

assert sh.called("df", "-h", "/")
```

With pytest it's a fixture, already registered, with no conftest to write:

```python
def test_deploy(molt_fake):
    molt_fake.on("kubectl", "apply").returns("configured\n")
    molt_fake.on("kubectl", "rollout", "status").fails(1, stderr="timed out")
    ...  # call your script, then assert on its result and molt_fake.calls
```

- `sh.on(program, *args, **flags)` matches like the call does: kwargs become
  flags, and args match in order. Reply with `.returns(stdout, json=...)`,
  `.fails(code, stderr=...)`, `.calls(fn)` or `.raises(exc)`, or chain replies
  for a sequence.
- It's strict both ways. An unexpected command fails the test (and never runs),
  and so does a rule that was never used. `sh.allow("ls")` lets a program run for real.
- Inside the fake, a program exists only if the test registered it, so
  `hasattr(m, "docker")` is up to the test, not the machine.
- `fake(record="tests/cassettes/deploy.json")` (or `@pytest.mark.molt_fake(record=...)`)
  runs the real tools once and saves what they did; after that the test replays
  the file with no tools needed. Delete the file to re-record.

More in `python -m molt.examples testing`, and each recipe ships with its tests, e.g. [`k8s_health`](src/molt/examples/recipes/k8s_health/test_k8s_health.py).

## Gotchas

- **Python runs `>>` before `|`.** Write `(a() | b) >> "f"`, not `a() | b >> "f"`.
  molt raises a clear error if you forget.
- **`cmd < "in" > "out"` is a chained comparison** in Python, so the output is
  never written. Use `(cmd < "in") > "out"`.
- **`_in="x"` is data, `cmd < "x"` is a file**, just as in the shell.
- **Some exit codes are answers, not errors.** `grep` exits 1 for "no match",
  `diff` 1 for "different", `test` 1 for "false": pass `_check=False` and read the Result.
- **`m.cd` is a builtin**, because a `cd` subprocess can't change your
  directory. `m.cmd("cd")` reaches the real executable.

## Examples

Every feature has a small, runnable example, installed with molt. Each one
prints what the comments say: the tests check it.

```sh
python -m molt.examples                  # list them: basics, options, toolkit, remote, testing, recipes
python -m molt.examples testing          # list one category
python -m molt.examples failures         # read one
python -m molt.examples failures --run   # run it in a scratch directory
python -m molt.examples --covers _retry  # find the example for a feature
```

Browse them in [`src/molt/examples/`](src/molt/examples/README.md). Whole scripts
live in `recipes/`, each with its tests, and run on your own files:

```sh
python -m molt.examples.recipes.count_py src         # find | wc -l, iterating lines
python -m molt.examples.recipes.git_summary .        # subcommands, @, and/or
python -m molt.examples.recipes.grep_logs app.log    # <, pipelines, >, streaming
python -m molt.examples.recipes.backup src backups/  # failures raise, cd, _env
python -m molt.examples.recipes.docker_smoke         # build (streamed), inspect JSON, run, always clean up
python -m molt.examples.recipes.k8s_health           # bake --context, kubectl JSON, logs fetched in threads
```

## Development

```sh
make check     # ruff, mypy + pyright (strict), and the tests: exactly what CI runs
make examples  # regenerate the examples index and llms.txt after changing an example
```

The design, invariants and decision log live in [docs/DESIGN.md](docs/DESIGN.md).
Licensed GPL-3.0.
