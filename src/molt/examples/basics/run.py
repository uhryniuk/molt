"""Run a program: every executable on $PATH is an attribute of molt.

Calling one runs it to completion and returns a Result: the exit status and
everything it printed. Arguments go straight to the program (no shell), so
spaces, quotes and `$` need no escaping.

Covers: Result, Result.stdout, cmd, CommandNotFoundError
Run:    python -m molt.examples run --run
"""

import molt as m

r = m.echo("hello", "world")  # runs: echo hello world
print(repr(r.stdout))
print(r.ok, r.returncode)
print(r, end="")  # str(result) is its stdout

# Arguments are passed as-is: nothing to quote, nothing to inject.
print(m.echo("it's $HOME; rm -rf * `id`").stdout, end="")

# m.cmd(name) is the same lookup, for names that come from data.
tool = "printf"
print(m.cmd(tool)("%s=%s\n", "answer", 42).stdout, end="")

# A missing program is a missing attribute, so scripts can check first.
print(hasattr(m, "surely_not_installed"))
try:
    m.surely_not_installed()
except m.CommandNotFoundError as e:
    print("not found:", e)

# Output:
# 'hello world\n'
# True 0
# hello world
# it's $HOME; rm -rf * `id`
# answer=42
# False
# not found: no executable named 'surely_not_installed' on $PATH
