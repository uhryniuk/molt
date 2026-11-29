"""Count log levels and save the errors to a report.

    python -m examples.grep_logs LOGFILE [REPORT]

Shows: reading stdin from a file with <, a pipeline built with |, writing
stdout with >, and streaming a command's lines with a for loop.
"""

import sys
from collections import Counter
from pathlib import Path

import molt


def main(log: str, report: str = "errors.txt") -> int:
    if not Path(log).is_file():
        print(f"no such log file: {log}", file=sys.stderr)
        return 1

    levels: Counter[str] = Counter()
    for line in molt.cut["-d", " ", "-f", "2"] < log:  # cut -d ' ' -f 2 < LOG
        levels[line] += 1
    for level, n in levels.most_common():
        print(f"{level:<6} {n}")

    # grep ERROR | cut -f 3- | sort | uniq -c: an inert pipeline, run below
    errors = molt.grep["ERROR"] | molt.cut["-d", " ", "-f", "3-"] | molt.sort | molt.uniq["-c"]
    _ = errors(_in=Path(log)) > report  # run it, then save stdout
    print(f"wrote {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
