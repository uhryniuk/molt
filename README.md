# pysh

Every executable on `$PATH`, available as a Python attribute.

```python
import pysh

pysh.ls("-la")              # runs `ls -la`, returns a Result
pysh.git("status").lines()  # stdout split into lines
pysh.__builtin__.cd("/tmp") # in-process builtins (cd, pwd, export, env, which)
```

## Dev

```sh
uv sync
uv run pytest
```
