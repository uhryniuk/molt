"""Count the Python files under a directory, and their lines.

    python -m examples.count_py [DIR]

Shows: bound args with [], a streaming pipeline, iterating lines, and
exit codes as data.
"""

import sys

import molt


def main(root: str = ".") -> int:
    find_py = molt.find[root, "-name", "*.py", "-not", "-path", "*/.venv/*"]

    found = find_py()
    if not found:  # a Result is falsy when the command failed
        print(found.stderr, end="", file=sys.stderr)
        return found.returncode

    count = (find_py | molt.wc["-l"])().stdout.strip()  # find | wc -l, run concurrently
    lines = sum(len(molt.cat(path).lines()) for path in found)  # iterate a Result's lines
    print(f"{count} python files, {lines} lines in {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
