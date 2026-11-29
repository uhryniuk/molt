"""Test a script without running anything: fake the commands, call your code, check what it did.

Inside `with fake() as sh:` no real command runs. sh.on(...) says what a
command replies; afterwards sh.calls records every call (argv, stdin, cwd, env,
host). Nothing about the machine matters, so the test passes anywhere.

Covers: fake, Fake, Fake.on, Rule, Rule.returns, Fake.calls, Fake.called, Call
Run:    python -m molt.examples fake --run
"""

import molt as m
from molt.testing import fake


def disk_usage(path: str) -> str:
    """The code under test: how full is the disk holding `path`?"""
    return m.df("-h", path).lines()[-1].split()[4]


with fake() as sh:
    sh.on("df").returns("Filesystem  Size  Used Avail Use% Mounted on\n/dev/sda1   100G   42G   58G  42% /\n")
    print(disk_usage("/"))

print(sh.calls)  # every call, in order
call = sh.calls[0]
print(call.program, call.argv, call.cwd)
print(bool(sh.called("df", "-h")))  # matched like on(): did any call fit?

with fake() as sh:
    sh.on("git", "rev-parse").returns("main\n")  # args match in order, as a prefix
    sh.on("git", "log", n=1).returns("abc123 fix\n")  # flags match the way calls spell them
    print(m.git.rev_parse("--abbrev-ref", "HEAD").stdout, end="")
    print(m.git.log(n=1, oneline=True).stdout, end="")

# Output:
# 42%
# [Call(argv=('df', '-h', '/'), stdin='', cwd=None, env={}, timeout=None, host=None)]
# df ('df', '-h', '/') None
# True
# main
# abc123 fix
