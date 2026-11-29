"""Copy files to and from a target: web.put(local, remote) and web.get(remote, local).

Files or directories, byte for byte, over the same transport the commands use
(ssh, docker, podman, kubectl), so there's no scp or rsync to set up. put's
mode= sets permissions; a remote path ending in / keeps the file's name. On a
group, put/get run on every host (get saves into one directory per host).

Covers: Host.put, Host.get
Run:    python -m molt.examples put_get --run
"""

from pathlib import Path

import molt as m

with m.options(dry_run=True):
    web = m.host("deploy@web1")
    web.put("dist/app.tar.gz", "/srv/releases/", mode="640")
    web.get("/var/log/app.log", "logs/")

# For real, against a stand-in "host" that is this machine, in a "remote" folder:
here = m.host(m.sh["-c", '"$@"', "here"])
here.put("in.txt", "remote/data/fruit.txt", mode="600")
print(here.cat("remote/data/fruit.txt").lines())
here.put("src", "remote/app")  # a directory
print(sorted(p.name for p in Path("remote/app").rglob("*.py")))

here.get("remote/data/fruit.txt", "back.txt")
print(Path("back.txt").read_bytes() == Path("in.txt").read_bytes())
here.get("remote/app", "copy", recursive=True)
print(sorted(p.name for p in Path("copy").rglob("*.py")))

# Output:
# [dry-run] [web1] sh -c 'mkdir -p "$(dirname "$1")" && cat > "$1" && chmod "$2" "$1"' sh /srv/releases/app.tar.gz 640 < dist/app.tar.gz
# [dry-run] [web1] cat /var/log/app.log > logs/app.log
# ['banana', 'apple', 'cherry', 'apple']
# ['__init__.py', 'main.py', 'util.py']
# True
# ['__init__.py', 'main.py', 'util.py']
