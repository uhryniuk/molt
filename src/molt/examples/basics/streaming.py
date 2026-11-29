"""Streaming: iterate a command's lines while it runs, and stop early by breaking.

Calling a command waits for it to finish. Iterating an *uncalled* command (or
Pipeline) instead yields lines as the program prints them; leaving the loop
early kills it. m.stream() is the same, with options.

Covers: stream, _out
Run:    python -m molt.examples streaming --run
"""

import molt as m

for line in m.git.log["--format=%s"]:  # streams: git is still running here
    print("commit:", line)

for n, line in enumerate(m.yes["y"]):  # endless output...
    if n == 2:
        break  # ...leaving the loop kills `yes`
    print(line)

for line in m.stream(m.cat, _in="from stdin\n"):  # options, as for a call
    print(line)

# Or keep the call and watch output live with a callback:
m.git.log(format="%h", _out=lambda line: print("live:", len(line), "chars"))

# Output:
# commit: Add a sample log
# commit: Add fruit
# commit: Add the app
# y
# y
# from stdin
# live: 7 chars
# live: 7 chars
# live: 7 chars
