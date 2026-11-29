"""Record real tools once, then replay them: fake(record="tests/cassettes/name.json").

The first run (no file yet) runs the real commands and saves what they did; every
run after that replays the file with no tools needed, so CI doesn't need git,
docker or a cluster. Delete the file to re-record. Rules from on() still win
while recording. In pytest: @pytest.mark.molt_fake(record="...").

Covers: record
Run:    python -m molt.examples cassettes --run
"""

import json
from pathlib import Path

import molt as m
from molt.testing import fake


def latest_commit() -> str:
    return m.git.log(n=1, format="%s").stdout.strip()


with fake(record="cassette.json"):  # no file: runs git for real and records it
    print("recorded:", latest_commit())

calls = json.loads(Path("cassette.json").read_text())["calls"]
print([c["argv"] for c in calls])

Path(".git").rename(".git-hidden")  # git can't work here any more...
with fake(record="cassette.json"):  # ...but the replay doesn't need it
    print("replayed:", latest_commit())

# Output:
# recorded: Add a sample log
# [['git', 'log', '-n', '1', '--format=%s']]
# replayed: Add a sample log
