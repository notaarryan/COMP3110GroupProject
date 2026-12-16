"""LHDiff command line: map lines of an old file to lines of a new file.

Prints a header row, then one row per old line, in order: the old line and
its new line, 1-indexed and right-aligned in two columns, with -1 when the
old line has no match in the new file. A line split across several new lines
prints its first new line; `--verbose` adds the full split after the row,
e.g. `(split: 64,65)`.
"""

from __future__ import annotations

import argparse

from preprocess import preprocess, read_lines
from resolve import resolve
from simhash import candidate_sets
from split import detect_splits

#: Retained by Phase 2 instructor-only tuning; see INTERFACE.md.
DEFAULT_THRESHOLD = 0.45

#: Header row of the printed table, as in the course's example output.
HEADER = "Old file line    New file line"
#: Width of the old-line column, padding included; the new-line column follows.
OLD_COLUMN_WIDTH = 16


def run(old_path: str, new_path: str, threshold: float = DEFAULT_THRESHOLD,
        backend: str = "auto") -> dict[int, list[int]]:
    """Run the whole pipeline and return the 0-indexed mapping.

    Old lines with no match are absent from the mapping; a split maps to
    several new lines.
    """
    result = preprocess(old_path, new_path, backend=backend)
    mapping = resolve(result, candidate_sets(result), threshold=threshold)
    return detect_splits(result, mapping)


def format_mapping(mapping: dict[int, list[int]], old_line_count: int,
                   verbose: bool = False) -> list[str]:
    """The printed table: `HEADER`, then one row per old line, 1-indexed.

    Each column is right-aligned to its widest value, so -1 lines up under
    the other numbers. An unmatched line prints -1; a split prints its first
    new line, and with `verbose` the row also lists every part, e.g.
    `(split: 4,5,6)`.
    """
    olds = [str(old + 1) for old in range(old_line_count)]
    news = [str(mapping[old][0] + 1) if mapping.get(old) else "-1"
            for old in range(old_line_count)]
    old_width = max(map(len, olds), default=1)
    new_width = max(map(len, news), default=1)
    rows = [HEADER]
    for old, new in zip(olds, news):
        row = f"{old:>{old_width}}".ljust(OLD_COLUMN_WIDTH) + f"{new:>{new_width}}"
        targets = mapping.get(int(old) - 1, [])
        if verbose and len(targets) > 1:
            row += f"  (split: {','.join(str(part + 1) for part in targets)})"
        rows.append(row)
    return rows


def main(argv: list[str] | None = None) -> None:
    """Command line: print the course table for OLD_FILE and NEW_FILE."""
    parser = argparse.ArgumentParser(description="LHDiff: track lines across two file versions")
    parser.add_argument("old_file")
    parser.add_argument("new_file")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--backend", choices=["auto", "gnu", "difflib"], default="auto")
    parser.add_argument("--verbose", action="store_true",
                        help="also list every new line of a split")
    args = parser.parse_args(argv)
    try:
        mapping = run(args.old_file, args.new_file, args.threshold, args.backend)
        old_line_count = len(read_lines(args.old_file))
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    for line in format_mapping(mapping, old_line_count, args.verbose):
        print(line)


if __name__ == "__main__":
    main()
