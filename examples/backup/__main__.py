"""Archive a directory into a timestamped tarball, strictly.

    python -m examples.backup SOURCE [DEST_DIR]

Shows: molt.options(check=True) for set -e style scripts, cd as a context
manager, per-call _env, and catching a failed command.
"""

import subprocess
import sys
import time
from pathlib import Path

import molt


def main(source: str, dest: str = ".") -> int:
    src = Path(source).resolve()
    archive = Path(dest).resolve() / f"{src.name}-{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"

    try:
        with molt.options(check=True), molt.cd(src.parent):  # like `set -e; cd ...`
            molt.tar("-czf", archive, src.name, _env={"COPYFILE_DISABLE": "1"})  # no macOS ._ files
            listing = molt.tar("-tzf", archive)
    except subprocess.CalledProcessError as e:
        print(f"backup failed ({e.returncode}): {e.stderr.strip()}", file=sys.stderr)
        return 1

    print(f"{archive.name}: {len(listing.lines())} entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
