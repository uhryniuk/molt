"""A handle on one machine: web = m.host("web1"), then web.df("-h") runs there.

Attributes are commands on that host (no local lookup), `with web:` makes it
the remote for a block, and put/get copy files (see put_get).

Covers: host, Host
Run:    python -m molt.examples host --run
"""

import molt as m

web = m.host("deploy@web1")
print(web)

with m.options(dry_run=True):
    web.df("-h", "/")
    web.systemctl.status("nginx")  # subcommands work as usual
    web["docker-compose"]("ps")  # names that aren't identifiers
    with web:  # the scope's remote, like m.remote(...)
        m.uptime()

# A stand-in "host" that is really this machine, so the next lines run anywhere:
# any command that runs the argv after it works as a target (docker exec, kubectl exec, ...).
here = m.host(m.sh["-c", '"$@"', "here"])
print(here.cat("in.txt").lines()[0])
print(here.ls(_cwd="src").lines())

# Output:
# <molt.Host web1>
# [dry-run] [web1] df -h /
# [dry-run] [web1] systemctl status nginx
# [dry-run] [web1] docker-compose ps
# [dry-run] [web1] uptime
# banana
# ['main.py', 'pkg']
