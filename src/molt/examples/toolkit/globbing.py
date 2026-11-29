"""Globs: molt never runs a shell, so `*` is just a character. Expand patterns with m.glob().

Results are sorted, ** matches any depth, hidden files are opt-in, and no match
raises m.NoMatchError (like bash's failglob) instead of passing the pattern
through. Relative patterns follow m.options(cwd=...), like the commands do.

Covers: glob, NoMatchError
Run:    python -m molt.examples globbing --run
"""

import molt as m

print(m.glob("*.txt"))
print(m.glob("src/**/*.py"))  # any depth
print(m.wc("-l", *m.glob("src/**/*.py")).lines()[-1].split()[0])  # pass the matches as arguments

with m.options(cwd="src"):
    print(m.glob("*.py"))  # relative to the scoped directory

try:
    m.glob("*.nothing")
except m.NoMatchError as e:
    print("no match:", e)
print(m.glob("*.nothing", missing_ok=True))

# Output:
# ['in.txt']
# ['src/main.py', 'src/pkg/__init__.py', 'src/pkg/util.py']
# 3
# ['main.py']
# no match: no files match '*.nothing'
# []
