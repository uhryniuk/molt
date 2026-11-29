"""List, show and run molt's examples.

python -m molt.examples                    # every example, by category
python -m molt.examples testing            # one category
python -m molt.examples failures           # print its source
python -m molt.examples failures --run     # run it in a scratch directory
python -m molt.examples --covers _check    # examples that show a feature
python -m molt.examples --path             # where the examples are installed
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from molt.examples import HERE, ORDER, Example, discover, find, sandbox


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line; returns the exit status."""
    parser = argparse.ArgumentParser(prog="python -m molt.examples", description="molt's runnable examples.")
    parser.add_argument("example", nargs="?", help="an example id, name, or unique part of one")
    parser.add_argument("--run", action="store_true", help="run the example in a scratch directory")
    parser.add_argument("--covers", metavar="FEATURE", help="list the examples that show FEATURE")
    parser.add_argument("--path", action="store_true", help="print the directory holding the examples")
    ns, extra = parser.parse_known_args(argv)  # anything else is for the example (with --run)

    if ns.path:
        print(HERE)
        return 0
    examples = discover()
    if ns.covers is not None:
        examples = [ex for ex in examples if ns.covers in ex.covers]
        if not examples:
            print(f"no example covers {ns.covers!r}", file=sys.stderr)
            return 1
    if ns.example is None or (ns.example in ORDER and not ns.run):
        _list([ex for ex in examples if ns.example in (None, ex.category)])
        return 0
    if extra and not ns.run:
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    try:
        example = find(ns.example, examples)
    except LookupError as e:
        print(e, file=sys.stderr)
        return 1
    if not ns.run:
        print(f"# {example.path}\n")
        print(example.path.read_text(), end="")
        return 0
    if missing := example.missing():
        print(f"{example.id} needs {', '.join(missing)}, which isn't installed", file=sys.stderr)
        return 1
    with sandbox() as cwd:
        result = example.run(cwd, *extra)
    print(result.stdout, end="")
    return result.returncode


def _list(examples: list[Example]) -> None:
    width = max(len(ex.id) for ex in examples)
    category = ""
    for ex in examples:
        if ex.category != category:
            if category:
                print()
            print(f"{ex.category}/")
            category = ex.category
        print(f"  {ex.id:<{width}}  {ex.summary}")
    print("\npython -m molt.examples NAME          show one")
    print("python -m molt.examples NAME --run    run it in a scratch directory")


if __name__ == "__main__":
    raise SystemExit(main())
