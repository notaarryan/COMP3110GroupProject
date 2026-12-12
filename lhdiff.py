"""LHDiff command line: map lines of an old file to lines of a new file."""

from __future__ import annotations

import argparse

from preprocess import preprocess
from resolve import resolve
from simhash import candidate_sets
from split import detect_splits

#: Retained by Phase 2 instructor-only tuning; see INTERFACE.md.
DEFAULT_THRESHOLD = 0.45


def run(old_path: str, new_path: str, threshold: float = DEFAULT_THRESHOLD,
        backend: str = "auto") -> dict[int, list[int]]:
    """Run the whole pipeline and return the 0-indexed mapping."""
    result = preprocess(old_path, new_path, backend=backend)
    mapping = resolve(result, candidate_sets(result), threshold=threshold)
    return detect_splits(result, mapping)


def format_mapping(mapping: dict[int, list[int]]) -> list[str]:
    """1-indexed `old-new` strings; a split is written like `1-1,2,3`."""
    return [f"{old + 1}-{','.join(str(new + 1) for new in mapping[old])}"
            for old in sorted(mapping)]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="LHDiff: track lines across two file versions")
    parser.add_argument("old_file")
    parser.add_argument("new_file")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--backend", choices=["auto", "gnu", "difflib"], default="auto")
    args = parser.parse_args(argv)
    try:
        mapping = run(args.old_file, args.new_file, args.threshold, args.backend)
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    for line in format_mapping(mapping):
        print(line)


if __name__ == "__main__":
    main()
