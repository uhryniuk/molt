"""When a command fails: it raises, unless you choose to warn or get the Result.

A non-zero exit raises molt.CommandError, with the end of stderr in the message.
_check decides what a failure does, per call, per block, or bound to a command:
True raises (the default), "warn" prints and continues, False returns quietly.

Covers: _check, CommandError, options, options(check), bake, Result.ok, Result.returncode, Result.stderr
Run:    python -m molt.examples failures --run
"""

import molt as m

# 1. The default: a failure raises, and says why.
try:
    m.git.rev_parse("--verify", "no-such-branch")
except m.CommandError as e:  # a subprocess.CalledProcessError, so either works
    print("raised, exit", e.returncode)
    print(e.stderr.strip())

# 2. Quiet: get the failure back as a Result and decide for yourself.
r = m.git.rev_parse("--verify", "no-such-branch", _check=False)
print(r.ok, r.returncode, bool(r))  # a failed Result is falsy
if not r:
    print("no such branch; carrying on")

# 3. Print it and keep going: the error goes to stderr, the Result comes back.
r = m.ls("missing.txt", _check="warn")
print("still here, exit", r.returncode)

# 4. For a whole block: commands whose exit status is an answer, like grep.
with m.options(check=False):
    print("has apple:", bool(m.grep("-q", "apple", "in.txt")))
    print("has kiwi:", bool(m.grep("-q", "kiwi", "in.txt")))  # exit 1: no match, not an error

# 5. Bound to a command: every call through `probe` returns quietly.
probe = m.bake(m.git, _check=False)
print("is a repo:", probe.rev_parse(is_inside_work_tree=True).ok)

# Output:
# raised, exit 128
# fatal: Needed a single revision
# False 128 False
# no such branch; carrying on
# molt: ls missing.txt failed (exit ...)
#   ls: ...missing.txt...No such file or directory
# still here, exit ...
# has apple: True
# has kiwi: False
# is a repo: True
