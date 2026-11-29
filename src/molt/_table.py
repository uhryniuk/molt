"""Parse column-aligned command output into rows (T043/T044; DESIGN.md I9).

The approach (from a corpus of ps, df, docker ps, kubectl get, systemctl, lsblk
and free output, Linux and macOS):

1. **Gutters.** A character position is a column separator when it is blank on
   *every* line (header and rows). Values that extend under a multi-word header
   ("Mounted on", "CONTAINER ID") fill its inner space, so it isn't a gutter;
   right-aligned numbers and empty cells work naturally.
2. **Header anchoring.** A segment with no header text belongs to the column
   on its left (spaces inside ``ps``'s COMMAND or docker's STATUS). A segment
   one space after the previous header word and empty in every row is that
   header's second word ("NOMINATED NODE" over short ``<none>`` values).
3. **Overflow fallback.** If a merged header contains a double space, values
   overflowed their columns (``ps`` with huge VSZ/RSS), so split on whitespace
   instead, the last column taking the rest of the line.

Rows end at the first blank line, so footers (systemctl's legend) are skipped.
"""

from __future__ import annotations

from collections.abc import Sequence


def parse_table(text: str, columns: Sequence[str] | None = None) -> list[dict[str, str]]:
    """Rows of ``text`` as dicts keyed by header (or by ``columns``, in order).

    Raises:
        ValueError: ``columns`` doesn't match the number of detected columns.
    """
    lines = text.expandtabs().splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        return []
    header, rows = lines[0], list[str]()
    for line in lines[1:]:
        if not line.strip():
            break
        rows.append(line)

    spans = _columns(header, rows)
    names = [header[s:e].strip() for s, e in spans]
    if any("  " in n for n in names):
        return _by_whitespace(header, rows, columns)
    keys = _keys(names, columns)
    table: list[dict[str, str]] = []
    for row in rows:
        cells = [row[s:e].strip() for s, e in spans[:-1]] + [row[spans[-1][0] :].strip()]
        table.append(dict(zip(keys, cells, strict=True)))
    return table


def _columns(header: str, rows: list[str]) -> list[tuple[int, int]]:
    width = max(len(line) for line in [header, *rows])
    padded = [line.ljust(width) for line in [header, *rows]]
    gutter = [all(line[i] == " " for line in padded) for i in range(width)]
    segments: list[tuple[int, int]] = []
    start: int | None = None
    for i, blank in enumerate([*gutter, True]):
        if not blank and start is None:
            start = i
        elif blank and start is not None:
            segments.append((start, i))
            start = None

    cols: list[list[int]] = []
    for s, e in segments:
        has_header = bool(header[s:e].strip())
        empty_below = all(not row[s:e].strip() for row in rows)
        if cols and not has_header:
            cols[-1][1] = e  # no header text: part of the column to its left
        elif cols and s - cols[-1][1] == 1 and empty_below:
            cols[-1][1] = e  # "NOMINATED NODE": the header's second word
        else:
            cols.append([s, e])
    return [(s, e) for s, e in cols]


def _by_whitespace(header: str, rows: list[str], columns: Sequence[str] | None) -> list[dict[str, str]]:
    names = header.split()
    # A multi-word last header ("Mounted on"): rows have fewer fields than header words.
    fields = min((len(row.split()) for row in rows), default=len(names))
    if 0 < fields < len(names):
        names = [*names[: fields - 1], " ".join(names[fields - 1 :])]
    keys = _keys(names, columns)
    table: list[dict[str, str]] = []
    for row in rows:
        cells = row.split(None, len(names) - 1)
        table.append(dict(zip(keys, cells + [""] * (len(names) - len(cells)), strict=True)))
    return table


def _keys(names: list[str], columns: Sequence[str] | None) -> list[str]:
    if columns is None:
        return names
    if len(columns) != len(names):
        raise ValueError(f"found {len(names)} columns {names}, but {len(columns)} names were given")
    return list(columns)
