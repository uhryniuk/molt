"""Pipes: | connects commands, feeds data in, and `and`/`or` work like && and ||.

`result | cmd` feeds a finished Result's stdout to cmd. `cmd | cmd` builds a
Pipeline that runs both at once, connected by an OS pipe (call it or iterate
it). `"text" | cmd` uses the string as stdin. m.pipe(a, b, c) is the same as a | b | c.

Covers: |, Pipeline, pipe, and, or
Run:    python -m molt.examples piping --run
"""

import molt as m

print((m.cat("in.txt") | m.sort).lines())  # run cat, then sort its output
print(("b\na\n" | m.sort).lines())  # a str (or bytes) is stdin data

unique = m.sort | m.uniq["-c"]  # a Pipeline: inert until called
print(type(unique).__name__)
for line in unique(_in=m.cat("in.txt")):
    print(line.strip())

top = m.pipe(m.cat["in.txt"], m.sort, m.head["-n", "1"])  # same as cat | sort | head
print(top().stdout, end="")

# `and` / `or` short-circuit on success, like the shell's && and ||.
r = m.true() and m.echo("ran because true succeeded")
print(r.stdout, end="")
r = m.false(_check=False) or m.echo("fallback")  # _check=False: a failure is an answer here
print(r.stdout, end="")

# Output:
# ['apple', 'apple', 'banana', 'cherry']
# ['a', 'b']
# Pipeline
# 2 apple
# 1 banana
# 1 cherry
# apple
# ran because true succeeded
# fallback
