# molt

Every executable on `$PATH`, available as a Python attribute.

```python
import molt

molt.ls("-la")              # runs `ls -la`, returns a Result
molt.git("status").lines()  # stdout split into lines
molt.cd("/tmp")             # cd/export run in-process, shadowing $PATH
molt.__builtin__.pwd()      # all builtins: cd, pwd, export, env, which
molt.ls(color="auto", n=1)  # -> ls --color=auto -n 1
molt["python3.12"]("-V")    # exact name lookup, for names that aren't identifiers

# pipes: commands run eagerly; bind args with [] on the right of |
molt.ls() | molt.grep["py"] | molt.wc["-l"]
molt.cat(_in="text")        # stdin from str/bytes/Result (default: /dev/null)
molt.vim("notes.md", _tty=True)  # interactive: attach to the terminal, no capture

# structured output
molt.gh("api", "user").json()
molt.ps("aux").parse()      # via jc: uv add 'molt[structured]'
```

Non-zero exit codes don't raise; check `.ok` / `.returncode`, or pass `_check=True`.

## Dev

```sh
uv sync
uv run pytest
uv run mypy src tests
```
