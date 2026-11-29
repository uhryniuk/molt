"""Working directory and environment for one command: _cwd and _env.

Both apply to that process only: your script's own directory and os.environ
never change. _env is merged over the current environment, and a None value
removes a variable. m.options(cwd=..., env=...) sets them for a whole block.

Covers: _cwd, _env, options(cwd), options(env)
Run:    python -m molt.examples cwd_env --run
"""

import os

import molt as m

print(m.ls(_cwd="src").lines())  # runs in ./src
print(os.path.basename(os.getcwd()) != "src")  # we didn't move

r = m.sh("-c", 'echo "$GREETING from ${USER_NAME:-nobody}"', _env={"GREETING": "hi", "USER_NAME": None})
print(r.stdout, end="")  # GREETING added, USER_NAME removed, everything else inherited
print("GREETING" in os.environ)  # untouched

with m.options(cwd="src/pkg", env={"MODE": "test"}):  # every command in the block
    print(m.ls().lines())
    print(m.sh("-c", 'echo "mode=$MODE"').stdout, end="")
    print(m.sh("-c", 'echo "$MODE $EXTRA"', _env={"EXTRA": "merged"}).stdout, end="")  # env layers merge

# Output:
# ['main.py', 'pkg']
# True
# hi from nobody
# False
# ['__init__.py', 'util.py']
# mode=test
# test merged
