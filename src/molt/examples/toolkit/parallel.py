"""Run many commands at once: m.parallel(commands, jobs=N), like xargs -P.

Results come back in input order. By default the first failure stops the rest
and raises; with _check=False every Result comes back, failed or not, and
_check="warn" also prints each failure. Options apply to every command.

Covers: parallel
Run:    python -m molt.examples parallel --run
"""

import molt as m

words = ["one", "two", "three", "four"]
results = m.parallel((m.echo[w] for w in words), jobs=2)
print([r.stdout.strip() for r in results])  # in input order, whatever finished first

files = ["in.txt", "app.log", "missing.txt"]
results = m.parallel((m.wc["-l", f] for f in files), _check=False)
for f, r in zip(files, results, strict=True):
    print(f, "ok" if r else "failed")

try:
    m.parallel([m.true, m.false, m.sleep[5]])  # the failure kills sleep at once
except m.CommandError as e:
    print("stopped:", e.returncode)

# Output:
# ['one', 'two', 'three', 'four']
# in.txt ok
# app.log ok
# missing.txt failed
# stopped: 1
