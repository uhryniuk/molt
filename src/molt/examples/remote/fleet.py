"""Point a whole, unmodified script at a host: MOLT_HOST=web1 python deploy.py.

Its Python logic runs here and every command runs on web1. For several hosts,
python -m molt.fleet web1,web2 deploy.py runs the script once per host (in
parallel, -j N at a time), prefixes output with the host, and exits non-zero
if any host failed. Shown here under dry run.

Covers: MOLT_HOST, molt.fleet
Run:    python -m molt.examples fleet --run
"""

import sys
from pathlib import Path

import molt as m

Path("deploy.py").write_text(
    'import molt as m\nm.git.pull(_cwd="/srv/app")\nm.systemctl.restart("api", _sudo=True)\n',
)
python = m.cmd(sys.executable)
dry = {"MOLT_DRY_RUN": "1"}

r = python("deploy.py", _env={**dry, "MOLT_HOST": "deploy@web1"}, _err=m.STDOUT)
print(r.stdout, end="")

r = python("-m", "molt.fleet", "-j", "1", "web1,web2", "deploy.py", _env=dry, _err=m.STDOUT)
print(r.stdout, end="")

# Output:
# [dry-run] [web1] cd /srv/app && git pull
# [dry-run] [web1] sudo -n -- systemctl restart api
# web1 | [dry-run] [web1] cd /srv/app && git pull
# web1 | [dry-run] [web1] sudo -n -- systemctl restart api
# web2 | [dry-run] [web2] cd /srv/app && git pull
# web2 | [dry-run] [web2] sudo -n -- systemctl restart api
