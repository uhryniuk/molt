"""Timeouts: kill a command that runs too long, with _timeout (seconds).

The process (and any children it started) is killed and
subprocess.TimeoutExpired is raised. A timeout isn't an exit status, so
_check=False doesn't turn it into a Result.

Covers: _timeout, options(timeout)
Run:    python -m molt.examples timeout --run
"""

import subprocess

import molt as m

try:
    m.sleep(10, _timeout=0.2)
except subprocess.TimeoutExpired as e:
    print(f"sleep was killed after {e.timeout}s")

with m.options(timeout=5):  # a default for every command in the block
    print(m.echo("fast enough").stdout, end="")

# Output:
# sleep was killed after 0.2s
# fast enough
