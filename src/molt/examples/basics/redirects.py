"""Redirects: > and >> write stdout to a file, < reads stdin from one, and _out/_err for more.

Covers: >, >>, <, _in, _out, _err, _append, STDOUT
Run:    python -m molt.examples redirects --run
"""

from pathlib import Path

import molt as m

_ = m.echo["first"] > "log.txt"  # run, stdout to a file (overwrites)
_ = m.echo["second"] >> "log.txt"  # append
print(Path("log.txt").read_text(), end="")

print((m.sort < "in.txt").lines())  # stdin from a file (a str here is a path, as in a shell)

# The same with options, which also take data, Paths, files and callbacks:
print(m.sort(_in="b\na\n").lines())  # _in: a str is data...
print(m.sort(_in=Path("in.txt")).lines()[0])  # ...a Path is a file
m.echo("third", _out="log.txt", _append=True)
print(Path("log.txt").read_text().split())

seen: list[str] = []
m.cat("in.txt", _out=seen.append)  # a callable gets each line as it arrives
print(seen)

r = m.sh("-c", "echo out; echo err >&2", _err=m.STDOUT)  # stderr merged into stdout
print(r.lines())
m.sh("-c", "echo oops >&2", _err="errors.txt")  # stderr to a file
print(Path("errors.txt").read_text(), end="")

# Output:
# first
# second
# ['apple', 'apple', 'banana', 'cherry']
# ['a', 'b']
# apple
# ['first', 'second', 'third']
# ['banana', 'apple', 'cherry', 'apple']
# ['out', 'err']
# oops
