"""Summarize a git repository.

    python -m molt.examples.recipes.git_summary [REPO]

Shows: subcommands as attributes, flags as keyword arguments, binding a working
directory with @, and `and`/`or` as the shell's && and ||.

Covers: subcommands, flags, @, or
Requires: git
"""

import sys

import molt as m


def main(repo: str = ".") -> int:
    git = m.git @ repo  # every call runs inside the repo

    inside = git.rev_parse(is_inside_work_tree=True, _check=False)  # a Result, even on failure
    if not inside:
        print(f"{repo} is not a git repository", file=sys.stderr)
        return 1

    branch = git.branch(show_current=True).stdout.strip() or "(detached)"
    print(f"branch:  {branch}")

    commits = git.log(oneline=True, n=5, _check=False) or git.log(oneline=True)  # `or` is the shell's ||
    print("recent commits:")
    for line in commits:
        print(f"  {line}")

    changes = git.status(porcelain=True).lines()
    print(f"changes: {len(changes)} file(s)")
    for line in changes:
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
