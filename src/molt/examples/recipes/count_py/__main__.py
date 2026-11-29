"""Count the Python files under a directory, and their lines.

    python -m molt.examples.recipes.count_py [DIR]

Shows: bound args with [], a streaming pipeline, iterating lines, and
a failure as data with _check=False.

Covers: [], |, Pipeline, Result.__iter__, _check
"""

import sys

import molt as m


def main(root: str = ".") -> int:
    find_py = m.find[root, "-name", "*.py", "-not", "-path", "*/.venv/*"]

    found = find_py(_check=False)  # handle failure here instead of raising
    if not found:  # a Result is falsy when the command failed
        print(found.stderr, end="", file=sys.stderr)
        return found.returncode

    count = (find_py | m.wc["-l"])().stdout.strip()  # find | wc -l, run concurrently
    lines = sum(len(m.cat(path).lines()) for path in found)  # iterate a Result's lines
    print(f"{count} python files, {lines} lines in {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
