# molt

> A python sheds its shell.

Every executable on your `$PATH`, as a Python object you compose with operators.
No shell is ever involved: arguments go straight to the program, so there is
nothing to quote and nothing to inject.

```sh
uv add python-molt                  # or: pip install python-molt
```

Python 3.14+, Linux and macOS. Zero dependencies.

## Quickstart

```python
import molt

r = molt.git.status(short=True)              # runs: git status --short
print(r.ok, r.returncode, r.stdout)          # a Result; a failed exit is data, not an exception

molt.ls(l=True, color="never")               # flags from kwargs: ls -l --color=never
n = molt.ls() | molt.wc["-l"]                # pipe a Result into a command; [] binds args
for line in molt.git.log(oneline=True, n=3): # iterate output lines as they arrive
    print(line)
```

## Cheat sheet

| You write | What happens |
|---|---|
| `molt.ls("-la")` | runs `ls -la`, returns a `Result` |
| `molt.git.status(short=True)` | `git status --short` (attributes are subcommands) |
| `molt.grep["py"]` | binds args; nothing runs until it's called |
| `molt.ls() \| molt.grep["py"]` | pipes the Result's stdout into `grep py` |
| `molt.yes \| molt.head["-n", 3]` | a streaming `Pipeline`: call it, or iterate it |
| `"text" \| molt.wc["-c"]` | stdin from data |
| `molt.sort < "in.txt"` | stdin from a file |
| `molt.ls > "out.txt"`, `>>` | stdout to a file (overwrite, append) |
| `molt.make @ "build"` | binds a working directory |
| `molt.make() and molt.make.install()` | the shell's `&&` (`or` is `\|\|`) |
| `for line in molt.tail["-f", "app.log"]` | streams lines; `break` kills the process |
| `molt["python3.12"]`, `molt.cmd("python3.12")` | names that aren't identifiers |

Every operator has a plain spelling too: see the table in
[DESIGN.md](docs/DESIGN.md#2-operators).

## Options

Keyword arguments starting with `_` configure the run instead of becoming flags:

```python
from pathlib import Path

molt.sort(_in="b\na\n")                       # stdin: str/bytes/Result are data...
molt.sort(_in=Path("in.txt"))                 # ...a Path is a file
molt.ls(_out="listing.txt", _err=molt.STDOUT)  # redirect; callables get each line
molt.env(_env={"DEBUG": "1"}, _cwd="/tmp")    # per call; os.environ is untouched
molt.sleep(1, _timeout=5)                     # kill and raise after 5s
```

`_tty=True` hands the terminal to interactive programs (`molt.vim("notes.md", _tty=True)`).
`_check=True` raises `CalledProcessError` on failure. To make a whole block
strict, or to change directory for it, use a scope:

```python
with molt.options(check=True, timeout=60), molt.cd("."):
    molt.git.status()                         # any failure in here raises

build = molt.bake(molt.git, "log", oneline=True, _cwd=".")  # reusable, inert
build(n=1)
```

`molt.cd` and `molt.export` take effect immediately, and undo themselves at the
end of a `with` block. `molt.options` is the thread-safe, context-local version.

## Gotchas

- **Python runs `>>` before `|`.** Write `(a() | b) >> "f"`, not `a() | b >> "f"`.
  molt raises a clear error if you forget.
- **`cmd < "in" > "out"` is a chained comparison** in Python, so the output is
  never written. Use `(cmd < "in") > "out"`.
- **`_in="x"` is data, `cmd < "x"` is a file**, just as in the shell.
- **`molt.cd` is a builtin**, because a `cd` subprocess can't change your
  directory. `molt.cmd("cd")` reaches the real executable.

## Examples

Runnable scripts in [`examples/`](examples/):

```sh
python -m examples.count_py src          # find | wc -l, iterating lines
python -m examples.git_summary .         # subcommands, @, and/or
python -m examples.grep_logs app.log     # <, pipelines, >, streaming
python -m examples.backup src backups/   # options(check=True), cd, _env
python -m examples.docker_smoke          # build (streamed), inspect JSON, run, always clean up
python -m examples.k8s_health            # bake --context, kubectl JSON, logs fetched in threads
```

## Development

```sh
make check    # ruff, mypy + pyright (strict), and the tests: exactly what CI runs
```

The design, invariants and decision log live in [docs/DESIGN.md](docs/DESIGN.md).
Licensed GPL-3.0.
