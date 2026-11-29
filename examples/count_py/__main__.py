"""Count the Python files under a directory, and their lines.

python -m examples.count_py [DIR]
"""

import sys

import molt


def main(root: str = ".") -> int:
    found = molt.find(root, "-name", "*.py", "-not", "-path", "*/.venv/*")
    if not found:
        print(found.stderr, end="", file=sys.stderr)
        return found.returncode

    files = found.lines()
    lines = sum(len((molt.cat(f)).lines()) for f in files)
    count = (found | molt.wc["-l"]).stdout.strip()
    print(f"{count} python files, {lines} lines in {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
