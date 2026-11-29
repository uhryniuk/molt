"""Retries for flaky commands: _retry=3, or m.Retry(...) for delay, backoff and which exit codes.

Only the final attempt is checked, so a command that eventually succeeds
doesn't raise. Here a script fails twice, then succeeds; tracing shows each try.

Covers: _retry, Retry, options(retry)
Run:    python -m molt.examples retry --run
"""

import molt as m

# Fails until it has been run three times (it counts runs in a file).
flaky = m.sh["-c", 'n=$(cat runs 2>/dev/null || echo 0); echo $((n + 1)) > runs; [ "$n" -ge 2 ]']

r = flaky(_retry=m.Retry(times=3, delay=0), _trace=True)
print("succeeded:", r.ok)

# Only retry the exit codes that mean "try again" (curl: 7 can't connect, 28 timed out):
policy = m.Retry(times=5, delay=0.5, backoff=2, on=frozenset({7, 28}))
print(policy.retries(7), policy.retries(1))  # retry on 7, give up on 1

with m.options(retry=2):  # or as a default for a block; per call _retry=0 turns it off
    print(m.echo("no retry needed").stdout, end="")

# Output:
# + sh -c 'n=$(cat runs 2>/dev/null || echo 0); echo $((n + 1)) > runs; [ "$n" -ge 2 ]'  (...s, exit 1)
# + sh -c 'n=$(cat runs 2>/dev/null || echo 0); echo $((n + 1)) > runs; [ "$n" -ge 2 ]'  (...s, exit 1)
# + sh -c 'n=$(cat runs 2>/dev/null || echo 0); echo $((n + 1)) > runs; [ "$n" -ge 2 ]'  (...s, exit 0)
# succeeded: True
# True False
# no retry needed
