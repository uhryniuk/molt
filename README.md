# pysh

Every executable on `$PATH`, available as a Python attribute.

```python
import pysh

pysh.ls("-la")              # runs `ls -la`, returns a Result
pysh.git("status").lines()  # stdout split into lines
pysh.__builtin__.cd("/tmp") # in-process builtins (cd, pwd, export, env, which)

# pipes: commands run eagerly; bind args with [] on the right of |
pysh.ls() | pysh.grep["py"] | pysh.wc["-l"]
pysh.cat(_in="text")        # stdin from str/bytes/Result (default: /dev/null)
pysh.vim("notes.md", _tty=True)  # interactive: attach to the terminal, no capture

# structured output
pysh.gh("api", "user").json()
pysh.ps("aux").parse()      # via jc: uv add 'pysh[structured]'
```

Non-zero exit codes don't raise; check `.ok` / `.returncode`, or pass `_check=True`.

## Dev

```sh
uv sync
uv run pytest
```
