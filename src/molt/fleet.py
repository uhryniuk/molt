"""Run an unmodified molt script against several hosts, once per host.

    python -m molt.fleet web1,web2,deploy@web3 deploy.py [script args...]
    python -m molt.fleet -j 2 web1,web2 deploy.py

Each run gets ``MOLT_HOST=<host>``, so every command in the script runs there
(its Python logic still runs here). Output is prefixed ``host | ``, and the exit
status is 0 only if every host's run succeeded. Written with molt itself.
"""

from __future__ import annotations

import argparse
import sys
import threading
from collections.abc import Callable, Sequence
from typing import TextIO

import molt
from molt.remote import transport


def _printer(label: str, width: int, stream: TextIO, lock: threading.Lock) -> Callable[[str], None]:
    def emit(line: str) -> None:
        with lock:
            print(f"{label:<{width}} | {line}", file=stream, flush=True)

    return emit


def main(argv: Sequence[str] | None = None) -> int:
    """Parse ``hosts script [args...]`` and run the script once per host."""
    parser = argparse.ArgumentParser(
        prog="python -m molt.fleet",
        description="Run an unmodified molt script against several hosts, once per host.",
    )
    parser.add_argument("-j", "--jobs", type=int, default=10, help="hosts at a time (default 10)")
    parser.add_argument("hosts", help="comma-separated targets: web1,deploy@web2,docker://api")
    parser.add_argument("script", help="the molt script to run")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="arguments for the script")
    ns = parser.parse_args(argv)

    targets = [h.strip() for h in ns.hosts.split(",") if h.strip()]
    labels = [transport(t).label for t in targets]
    width = max(map(len, labels), default=0)
    lock = threading.Lock()
    python = molt.cmd(sys.executable)
    runs = [
        molt.bake(
            python[ns.script, *ns.args],
            _env={"MOLT_HOST": target},
            _out=_printer(label, width, sys.stdout, lock),
            _err=_printer(label, width, sys.stderr, lock),
            _local=True,  # the script itself runs here; its commands go to the host
            _dry_run=False,  # under MOLT_DRY_RUN the script still runs; its commands are what dry-run
        )
        for target, label in zip(targets, labels, strict=True)
    ]
    results = molt.parallel(runs, jobs=ns.jobs, _check=False)  # reported below
    failed = [label for label, r in zip(labels, results, strict=True) if not r.ok]
    if failed:
        print(f"failed on {len(failed)} of {len(results)} hosts: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
