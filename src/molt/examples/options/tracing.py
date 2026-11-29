"""Trace: print each command after it runs, with its time and exit status, like `set -x`.

MOLT_TRACE=1 python script.py traces a whole script. In code it's
m.options(trace=True) or _trace=True. Every command is also logged at DEBUG
to the "molt" logger.

Covers: _trace, options(trace), MOLT_TRACE
Run:    python -m molt.examples tracing --run
"""

import sys

import molt as m

with m.options(trace=True):
    m.git.status(short=True)
    m.grep("-c", "apple", "in.txt")
    m.false(_check=False)

m.echo("one call", _trace=True)

script = 'import molt as m; m.echo("traced from the environment")'
m.cmd(sys.executable)("-c", script, _env={"MOLT_TRACE": "1"}, _err=print)

# Output:
# + git status --short  (...s, exit 0)
# + grep -c apple in.txt  (...s, exit 0)
# + false  (...s, exit 1)
# + echo 'one call'  (...s, exit 0)
# + echo 'traced from the environment'  (...s, exit 0)
