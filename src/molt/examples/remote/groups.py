"""Many machines at once: fleet = m.hosts("web1", "web2", "web3"), then fleet.uptime().

Every host runs concurrently and you get a GroupResult: host -> Result, with
.ok and .failed, printed with a host prefix. A group never stops halfway (a
half-updated fleet is worse than finishing); afterwards a failure raises
m.GroupError listing every failed host. _check="warn" prints that list instead,
_check=False stays quiet.

Covers: hosts, Group, GroupResult, GroupResult.ok, GroupResult.failed, GroupError
Run:    python -m molt.examples groups --run
"""

import molt as m


def stand_in(name: str) -> m.Command:
    """A "host" that is really this machine (with $HOST set), so this runs anywhere. Use "web1" for real."""
    return m.sh["-c", 'HOST="$0" "$@"', name]


fleet = m.hosts(stand_in("web1"), stand_in("web2"), stand_in("web3"))
print(fleet.echo("ready"), end="")  # each line prefixed by its host

check_disk = fleet.sh["-c", 'test "$HOST" != web2 && echo fine || { echo "disk full" >&2; exit 1; }']
disk = check_disk(_check=False)
print(disk.ok, list(disk.failed))
print(disk["web1"].stdout, end="")  # one host's Result

try:
    check_disk()  # every host still runs; then the failures raise
except m.GroupError as e:
    print(e)

with m.options(dry_run=True):  # jobs=1: one host at a time (default 10), so the order is fixed
    m.hosts("web1", "web2", jobs=1).systemctl.restart("api", _sudo=True)

# Output:
# web1 | ready
# web2 | ready
# web3 | ready
# False ['web2']
# fine
# failed on 1 of 3 hosts:
#   web2: exit 1: disk full
# [dry-run] [web1] sudo -n -- systemctl restart api
# [dry-run] [web2] sudo -n -- systemctl restart api
