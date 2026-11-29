"""Runnable examples of every molt feature, shipped with the package.

    python -m molt.examples                 # list them
    python -m molt.examples testing         # list one category
    python -m molt.examples failures        # print one
    python -m molt.examples failures --run  # run it in a scratch directory

Each example is a small script whose docstring has a summary line and a
``Covers:`` line naming the features it shows. Most end with an ``# Output:``
block: what running it prints (stdout and stderr together), checked by molt's
tests the way Go checks its examples, so the examples can't drift from the
library. In expected output, ``...`` matches anything within a line, and a line
that is just ``...`` matches any number of lines.

Examples run in a sandbox: a temporary directory holding a small git repository
(with fixed authors and dates, so commit hashes are stable), ``in.txt``,
``app.log`` and ``src/``. Running one never touches your files.
"""

from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).parent

#: Categories, in reading order, and the order of examples within them
#: (unlisted examples follow, alphabetically).
ORDER: dict[str, list[str]] = {
    "basics": ["run", "flags", "subcommands", "results", "failures", "piping", "redirects", "streaming"],
    "options": ["cwd_env", "timeout", "retry", "dry_run", "tracing", "sudo", "terminal", "scopes", "cd_export"],
    "toolkit": ["require", "globbing", "secret", "spawn", "parallel", "table"],
    "remote": ["remote", "host", "targets", "groups", "put_get", "fleet"],
    "testing": ["fake", "replies", "strictness", "cassettes", "test_fixture"],
    "recipes": [],
}

_GIT_ENV = {
    "GIT_AUTHOR_NAME": "molt",
    "GIT_AUTHOR_EMAIL": "molt@example.com",
    "GIT_COMMITTER_NAME": "molt",
    "GIT_COMMITTER_EMAIL": "molt@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


@dataclass(frozen=True)
class Example:
    """One example script and what its header says about it."""

    category: str
    name: str
    path: Path
    summary: str
    covers: tuple[str, ...]
    requires: tuple[str, ...]
    expected: str | None
    """The ``# Output:`` block, or None if the example has none."""

    @property
    def id(self) -> str:
        """``category/name``, e.g. ``basics/failures``."""
        return f"{self.category}/{self.name}"

    @property
    def is_test(self) -> bool:
        """A pytest file: run with pytest rather than python."""
        return self.path.name.startswith("test_")

    def missing(self) -> list[str]:
        """Programs in ``Requires:`` that aren't installed here."""
        return [tool for tool in self.requires if shutil.which(tool) is None]

    def run(self, cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
        """Run it in ``cwd``; stdout and stderr come back merged, in order."""
        # -u: unbuffered, so prints and molt's stderr lines interleave as they happen.
        # -P: don't put the example's directory on sys.path, where it could shadow a module.
        if self.is_test:
            argv = [sys.executable, "-u", "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", str(self.path)]
        else:
            argv = [sys.executable, "-u", "-P", str(self.path), *args]
        env = {k: v for k, v in os.environ.items() if not k.startswith("MOLT_")} | _GIT_ENV
        return subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )


def discover(root: Path = HERE) -> list[Example]:
    """Every example under ``root``, in reading order (see ``ORDER``)."""
    found: list[Example] = []
    for category, names in ORDER.items():
        folder = root / category
        if not folder.is_dir():
            continue
        paths = [p for p in folder.glob("*.py") if not p.name.startswith("_")]
        paths += [d / "__main__.py" for d in folder.iterdir() if (d / "__main__.py").is_file()]
        examples = [ex for p in paths if (ex := parse(p, category)) is not None]
        rank = {name: i for i, name in enumerate(names)}
        found += sorted(examples, key=lambda ex: (rank.get(ex.name, len(rank)), ex.name))
    return found


def parse(path: Path, category: str) -> Example | None:
    """Read an example's header; None for files without a ``Covers:`` line (helpers, tests)."""
    source = path.read_text()
    doc = ast.get_docstring(ast.parse(source)) or ""
    fields = dict(re.findall(r"^(Covers|Requires):[ \t]*(.*)$", doc, re.M))
    if "Covers" not in fields:
        return None
    name = path.parent.name if path.name == "__main__.py" else path.stem
    return Example(
        category=category,
        name=name,
        path=path,
        summary=doc.splitlines()[0].strip(),
        covers=_split(fields["Covers"]),
        requires=_split(fields.get("Requires", "")),
        expected=_expected(source),
    )


def _split(field: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in field.split(",") if item.strip())


def _expected(source: str) -> str | None:
    lines = source.rstrip("\n").splitlines()
    try:
        start = max(i for i, line in enumerate(lines) if line.strip() == "# Output:")
    except ValueError:
        return None
    body = lines[start + 1 :]
    if not all(line.startswith("#") for line in body):
        return None  # "# Output:" mid-file, followed by code: not an output block
    return "\n".join(line[2:] if line.startswith("# ") else line[1:] for line in body)


def find(query: str, examples: list[Example] | None = None) -> Example:
    """Look an example up by id (``basics/failures``), name (``failures``) or unique part of one.

    Raises:
        LookupError: Nothing matches, or the query is ambiguous.
    """
    examples = discover() if examples is None else examples
    for exact in (lambda ex: query in (ex.id, ex.name), lambda ex: query in ex.id):
        matches = [ex for ex in examples if exact(ex)]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise LookupError(f"{query!r} matches several examples: {', '.join(ex.id for ex in matches)}")
    raise LookupError(f"no example matches {query!r}; run `python -m molt.examples` to list them")


def matches(expected: str, actual: str) -> bool:
    """Whether ``actual`` output fits ``expected`` (``...`` wildcards; trailing spaces ignored)."""
    parts: list[str] = []
    for raw in expected.rstrip().splitlines():
        line = raw.rstrip()
        if line == "...":
            parts.append(r"(?:[^\n]*\n)*?")
        else:
            parts.append(r"[^\n]*?".join(map(re.escape, line.split("..."))) + r"\n")
    normalized = "".join(line.rstrip() + "\n" for line in actual.rstrip().splitlines())
    return re.fullmatch("".join(parts), normalized) is not None


@contextmanager
def sandbox() -> Iterator[Path]:
    """A scratch directory with the files the examples use; deleted afterwards."""
    with tempfile.TemporaryDirectory(prefix="molt-example-") as tmp:
        root = Path(tmp).resolve()
        (root / "in.txt").write_text("banana\napple\ncherry\napple\n")
        (root / "app.log").write_text(
            "10:00 INFO started\n10:01 ERROR disk full\n10:02 WARN slow request\n"
            "10:03 ERROR disk full\n10:04 INFO done\n",
        )
        (root / "src" / "pkg").mkdir(parents=True)
        (root / "src" / "main.py").write_text('print("hello")\n')
        (root / "src" / "pkg" / "__init__.py").write_text("")
        (root / "src" / "pkg" / "util.py").write_text("def add(a, b):\n    return a + b\n")
        if shutil.which("git"):
            _commit_history(root)
        yield root


def _commit_history(root: Path) -> None:
    def git(*args: str, date: str = "2026-01-01T12:00:00Z") -> None:
        env = os.environ | _GIT_ENV | {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
        subprocess.run(["git", *args], cwd=root, env=env, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    for i, (paths, message) in enumerate(
        [(["src"], "Add the app"), (["in.txt"], "Add fruit"), (["app.log"], "Add a sample log")],
    ):
        git("add", "-f", *paths)
        git("commit", "-q", "-m", message, date=f"2026-01-0{i + 1}T12:00:00Z")
