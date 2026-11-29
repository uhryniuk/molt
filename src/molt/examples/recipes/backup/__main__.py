"""Archive a directory into a timestamped tarball, strictly.

    python -m molt.examples.recipes.backup SOURCE [DEST_DIR]

Shows: failures raising by default (like set -e), cd as a context manager,
per-call _env, and catching a failed command.

Covers: cd, _env, CommandError
"""

import sys
import time
from pathlib import Path

import molt as m


def main(source: str, dest: str = ".") -> int:
    src = Path(source).resolve()
    archive = Path(dest).resolve() / f"{src.name}-{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"

    try:
        with m.cd(src.parent):  # a failing command raises, like `set -e; cd ...`
            m.tar("-czf", archive, src.name, _env={"COPYFILE_DISABLE": "1"})  # no macOS ._ files
            listing = m.tar("-tzf", archive)
    except m.CommandError as e:
        print(f"backup failed ({e.returncode}): {e.stderr.strip()}", file=sys.stderr)
        return 1

    print(f"{archive.name}: {len(listing.lines())} entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
