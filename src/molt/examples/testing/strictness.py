"""Fakes are strict both ways: an unexpected command fails, and so does a rule never used.

A call no rule matches raises UnexpectedCommandError (and never runs for real).
A rule that never matched fails the test when the fake closes, so stale
expectations don't linger; mark it optional=True, or pass
fake(assert_all_called=False). sh.allow("git") lets a program run for real.
Inside a fake, only registered or allowed programs exist, so hasattr(m, "x")
is up to the test, not the machine.

Covers: UnexpectedCommandError, optional, assert_all_called, Fake.allow
Run:    python -m molt.examples strictness --run
"""

import molt as m
from molt.testing import UnexpectedCommandError, fake

try:
    with fake() as sh:
        sh.on("git", "status")
        m.git.status()
        try:
            m.git.push("--force")  # git is registered, but no rule matches these args
        except UnexpectedCommandError as e:
            print("refused:", e)
        try:
            m.rm("-rf", "/")  # rm isn't registered at all: inside the fake, it doesn't exist
        except m.CommandNotFoundError as e:
            print("no such program:", e)
except UnexpectedCommandError as e:  # code that swallows the error still fails the test
    print("at the end:", e)

try:
    with fake() as sh:
        sh.on("kubectl", "apply")  # never called
except AssertionError as e:
    print("unused rule:", str(e).splitlines()[0])

with fake() as sh:
    sh.on("docker", optional=True)  # may or may not be called
    print(hasattr(m, "docker"), hasattr(m, "kubectl"))  # only what the test registered exists

with fake(assert_all_called=False) as sh:
    sh.on("make")  # unused, and that's fine here

with fake() as sh:
    sh.allow("git")  # runs for real
    print(m.git.rev_parse(is_inside_work_tree=True).stdout, end="")

# Output:
# refused: no fake matches `git push --force`; rules for git: on(git status)
# no such program: no executable named 'rm' on $PATH
# at the end: unexpected command(s): `git push --force`
# unused rule: fake rule(s) never called: on(kubectl apply) (remove them, or pass optional=True)
# True False
# true
