"""Flags from keyword arguments: n=5 is -n 5, color="never" is --color=never.

One-letter names become short flags, longer ones long flags (underscores turn
into dashes). True means the bare flag, False and None leave it out, and a
trailing underscore spells Python keywords (for_= is --for=).

Covers: flags
Run:    python -m molt.examples flags --run
"""

import sys

import molt as m

# A tiny program that prints the arguments it received, so we can see them.
show = m.cmd(sys.executable)["-c", "import sys; print(sys.argv[1:])"]

print(show(l=True).stdout, end="")  # -l
print(show(n=5).stdout, end="")  # short flag with a value: two arguments
print(show(color="never").stdout, end="")  # long flag: one --key=value argument
print(show(dry_run=True).stdout, end="")  # underscores become dashes
print(show(verbose=False, user=None).stdout, end="")  # left out entirely
print(show(for_="condition=Ready").stdout, end="")  # Python keywords: trailing _
print(show("file.txt", v=True).stdout, end="")  # flags come before positional args

# Mixed with positional arguments, against a real tool:
for line in m.git.log(oneline=True, n=2):  # git log --oneline -n 2
    print(line)

# Output:
# ['-l']
# ['-n', '5']
# ['--color=never']
# ['--dry-run']
# []
# ['--for=condition=Ready']
# ['-v', 'file.txt']
# dc94f05 Add a sample log
# 2dfbb42 Add fruit
