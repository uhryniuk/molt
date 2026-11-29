"""Dry run: print what would run instead of running it.

MOLT_DRY_RUN=1 python deploy.py dry-runs a whole script without changing it.
In code it's m.options(dry_run=True) or _dry_run=True. Commands print to
stderr as shell-style lines and return an empty, successful Result.
_dry_run=False still runs one command, for read-only lookups the script needs.

Covers: _dry_run, options(dry_run), MOLT_DRY_RUN
Run:    python -m molt.examples dry_run --run
"""

import sys

import molt as m

with m.options(dry_run=True):
    m.rm("-rf", "build", _cwd="/srv/app")
    m.kubectl.apply(f="k8s/", _env={"KUBECONFIG": "/tmp/kc"})
    branch = m.git.rev_parse("--abbrev-ref", "HEAD", _dry_run=False).stdout.strip()  # really runs
    m.git.tag(f"release-{branch}")

# The environment variable does the same for a whole script, untouched:
script = 'import molt as m; m.touch("deployed.txt"); print("done")'
r = m.cmd(sys.executable)("-c", script, _env={"MOLT_DRY_RUN": "1"}, _err=m.STDOUT)
print(r.stdout, end="")

# Output:
# [dry-run] cd /srv/app && rm -rf build
# [dry-run] KUBECONFIG=/tmp/kc kubectl apply -f k8s/
# [dry-run] git tag release-main
# [dry-run] touch deployed.txt
# done
