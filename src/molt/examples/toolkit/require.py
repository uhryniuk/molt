"""Check the tools a script needs before it starts: m.require("docker", "kubectl>=1.28").

It reports every missing or outdated tool at once (versions come from each
tool's --version), instead of failing halfway through on the first one.

Covers: require, MissingToolError
Run:    python -m molt.examples require --run
"""

import molt as m

m.require("git", "sh")  # all present: returns quietly
print("git and sh are installed")

try:
    m.require("git>=1.0", "surely-not-installed", "git>=999")
except m.MissingToolError as e:
    print(e)

# Output:
# git and sh are installed
# requirements not met:
#   surely-not-installed: not found
#   git: ... found, >=999 required
