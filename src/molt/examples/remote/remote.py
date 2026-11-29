"""Run commands on another machine: `with m.remote("deploy@web1"):` sends every command there.

Your Python logic runs here; the commands run there, over ssh (or docker,
podman, kubectl exec; see the targets example). Arguments are quoted for the
remote shell, so nothing is injected. _remote= targets one call, _local=True
keeps one call here. Shown under dry run, so no host is needed.

Covers: remote, _remote, _local, options(remote)
Run:    python -m molt.examples remote --run
"""

import molt as m

with m.options(dry_run=True):
    with m.remote("deploy@web1"):
        m.git.pull(_cwd="/srv/app")  # runs on web1, in /srv/app
        m.systemctl.restart("api", _sudo=True)
        m.echo("it's $HOME; rm -rf *")  # quoted for the remote shell: printed, not run
        m.cat("in.txt", _local=True)  # this one stays on this machine

    m.uptime(_remote="web2")  # one call, one host

    with m.options(remote="docker://api"):  # m.remote() is this, plus target parsing
        m.ls("/app")

# Output:
# [dry-run] [web1] cd /srv/app && git pull
# [dry-run] [web1] sudo -n -- systemctl restart api
# [dry-run] [web1] echo 'it'"'"'s $HOME; rm -rf *'
# [dry-run] cat in.txt
# [dry-run] [web2] uptime
# [dry-run] [api] ls /app
