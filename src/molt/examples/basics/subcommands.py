"""Subcommands, bound arguments and working directories: building commands without running them.

Attributes are subcommands (git.rev_parse is `git rev-parse`), [] binds
arguments, and @ binds a directory. None of these run anything: you get a
Command you can keep, pass around and call later.

Covers: subcommands, [], @, Command, cmd
Run:    python -m molt.examples subcommands --run
"""

import molt as m

print(m.git.rev_parse(show_toplevel=True).stdout != "")  # git rev-parse --show-toplevel
# A flag whose value must be a separate argument: pass both positionally.
print(m.git.rev_parse("--abbrev-ref", "HEAD").stdout, end="")  # git rev-parse --abbrev-ref HEAD

count = m.git.rev_list["--count"]  # bound, not run: a Command
print(type(count).__name__)
print(count("HEAD").stdout, end="")  # git rev-list --count HEAD
print(count("HEAD~1").stdout, end="")  # reuse it with different arguments

in_src = m.ls @ "src"  # runs in ./src whenever it's called
print(in_src().lines())

# Names that aren't Python identifiers: m["name"], or m.cmd("name"), which type checkers understand.
print(m["git"]("--version").stdout.split()[0])  # type: ignore[index]  # m[...] is untyped
print(m.cmd("git").rev_parse(is_inside_work_tree=True).stdout, end="")

# Output:
# True
# main
# Command
# 3
# 2
# ['main.py', 'pkg']
# git
# true
