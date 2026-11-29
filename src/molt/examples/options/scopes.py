"""Defaults for many commands: m.options() for a block, m.bake() to bind them to a command.

When the same option is set in several places, the most specific wins:
a per-call _option, then options baked into the command, then the innermost
m.options() block, then environment variables like MOLT_DRY_RUN. Scopes are
context-local, so threads and asyncio tasks don't leak into each other.

Covers: options, bake
Run:    python -m molt.examples scopes --run
"""

import molt as m

where = m.bake(m.pwd, _cwd="src")  # bound: always runs in ./src unless overridden

with m.options(cwd="src/pkg"):
    print(m.pwd().stdout.rsplit("/", 1)[-1], end="")  # the scope: src/pkg
    print(where().stdout.rsplit("/", 1)[-1], end="")  # baked beats the scope: src
    print(where(_cwd=".").stdout.rsplit("/", 1)[-1] != "src")  # per call beats both

log = m.bake(m.git, "log", oneline=True, n=1)  # bake args and flags too
print(log().stdout.split(" ", 1)[1], end="")

# m.options() also applies immediately without `with`, e.g. at the top of a script:
#     m.options(check="warn", timeout=60)

# Output:
# pkg
# src
# True
# Add a sample log
