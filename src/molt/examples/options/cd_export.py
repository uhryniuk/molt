"""m.cd and m.export: change the directory and environment of your whole script.

Unlike _cwd/_env, these change the process itself (a `cd` subprocess couldn't),
so Python code sees the change too. In a `with` block they're undone at the
end. For a thread-safe, context-local default, use m.options(cwd=..., env=...).

Covers: cd, export
Run:    python -m molt.examples cd_export --run
"""

import os
from pathlib import Path

import molt as m

with m.cd("src"):
    print(Path.cwd().name, m.ls().lines())  # Python and commands both see ./src
print(Path.cwd().name != "src")  # back where we were

with m.export(STAGE="dev", PAGER=None):  # None unsets a variable
    print(os.environ["STAGE"], m.sh("-c", 'echo "$STAGE"').stdout, end="")
print("STAGE" in os.environ)

m.cd("src/pkg")  # without `with`, it just stays changed
print(Path.cwd().name)

# Output:
# src ['main.py', 'pkg']
# True
# dev dev
# False
# pkg
