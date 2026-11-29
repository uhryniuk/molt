# molt

> A python sheds its shell.

Every executable on your `$PATH`, as a Python object you compose with operators.

```python
import molt

molt.ls("-la")                              # run ls -la, get a Result
molt.ls() | molt.grep["py"] | molt.wc["-l"]  # pipes; [] binds args
molt.cd("/tmp")                             # in-process builtin
```

**Status:** pre-alpha. The API is still changing; see [docs/PLAN.md](docs/PLAN.md).

## Development

```sh
uv sync --all-extras
uv run pytest
uv run mypy src tests
```

Design: [docs/DESIGN.md](docs/DESIGN.md) · License: GPL-3.0
