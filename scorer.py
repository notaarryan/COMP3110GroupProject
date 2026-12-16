"""Score LHDiff's output against the XML ground truth (the scoring library).

`score_mapping` compares one predicted mapping with one version's ground
truth; `score_dataset` runs LHDiff on every scored version of every test in a
dataset folder. The command line prints one CSV row per test version plus a
TOTAL row per dataset:

    python3 scorer.py dataset/provided dataset/new

`scripts/evaluate.py` is the report runner built on this module: it adds the
plain-diff baseline, the summary tables and the CSV/JSON files in results/.

Scoring rules (INTERFACE.md, "Dataset format"): only the lines listed in
VERSION 2 and higher are scored. A line is correct if any predicted new line
is NEW or an ALT, or if both the prediction and the ground truth say deleted.
Wrong answers are split into change (wrong line), spurious (a deleted line was
mapped) and eliminate (a surviving line was reported deleted).
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from dataclasses import dataclass
from pathlib import Path

from dataset_loader import DatasetError, evaluation_pairs, load_test
from lhdiff import DEFAULT_THRESHOLD, run


@dataclass(frozen=True)
class Score:
    """Line counts for one scored version (or a sum of them)."""

    correct: int = 0
    change: int = 0
    spurious: int = 0
    eliminate: int = 0

    @property
    def total(self) -> int:
        """Number of scored lines."""
        return self.correct + self.change + self.spurious + self.eliminate

    @property
    def percent_correct(self) -> float:
        """Accuracy in percent; 0.0 when nothing was scored."""
        return 100.0 * self.correct / self.total if self.total else 0.0

    def __add__(self, other: Score) -> Score:
        return Score(self.correct + other.correct, self.change + other.change,
                     self.spurious + other.spurious, self.eliminate + other.eliminate)


def score_mapping(expected: dict[int, set[int]], predicted: dict[int, list[int]]) -> Score:
    """Score one prediction against one version's ground truth.

    Both are 0-indexed. `expected` is `EvalPair.expected`: old line -> the
    acceptable new lines, empty for a deleted line. `predicted` is
    `lhdiff.run()`'s mapping, where an absent or empty entry means deleted.
    Lines not in `expected` are not scored.
    """
    correct = change = spurious = eliminate = 0
    for old_line, acceptable in expected.items():
        targets = predicted.get(old_line, [])
        if not acceptable:
            if targets:
                spurious += 1
            else:
                correct += 1
        elif not targets:
            eliminate += 1
        elif acceptable.intersection(targets):
            correct += 1
        else:
            change += 1
    return Score(correct, change, spurious, eliminate)


def score_dataset(root: str | Path, threshold: float = DEFAULT_THRESHOLD,
                  backend: str = "auto", errors: list[str] | None = None) -> dict[str, Score]:
    """Run LHDiff on every scored version under `root` and score each one.

    Returns `{"<xml path relative to root>:v<version>": Score}` in path order.
    With an `errors` list, a test whose XML can't be loaded, or a version
    LHDiff fails on, is skipped and described in the list, so one bad file
    doesn't stop the run. The caller must then check the list: the result
    leaves those files out. Without a list, the first such error is raised,
    so a caller can't miss it. A bad `root` or threshold always raises.
    """
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("threshold must be finite and between 0 and 1")
    root = Path(root)
    if not root.is_dir():
        raise DatasetError(f"{root}: not a directory")

    def report(message: str, error: Exception) -> None:
        """Record a skipped file in `errors`, or raise if no list was given."""
        if errors is None:
            raise error
        errors.append(message)

    results: dict[str, Score] = {}
    # Same order as dataset_loader.load_dataset, but loaded one file at a time.
    for xml_path in sorted(root.rglob("*.xml"), key=lambda p: p.relative_to(root).as_posix()):
        relative = xml_path.relative_to(root).as_posix()
        try:
            pairs = list(evaluation_pairs(load_test(xml_path)))
        except DatasetError as error:
            report(f"{relative}: {error}", error)
            continue
        for pair in pairs:
            key = f"{relative}:v{pair.version}"
            try:
                predicted = run(str(pair.old_path), str(pair.new_path), threshold, backend)
            except Exception as error:  # report the file and keep scoring the rest
                report(f"{key}: {type(error).__name__}: {error}", error)
                continue
            results[key] = score_mapping(pair.expected, predicted)
    return results


def main(argv: list[str] | None = None) -> None:
    """Print the CSV scores; exit with status 1 if any file was skipped."""
    parser = argparse.ArgumentParser(description="Score LHDiff against XML ground truth")
    parser.add_argument("dataset", nargs="+", type=Path)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--backend", choices=["auto", "gnu", "difflib"], default="auto")
    args = parser.parse_args(argv)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["dataset", "file", "total", "correct", "change", "spurious",
                     "eliminate", "percent_correct"])
    errors: list[str] = []
    try:
        for root in args.dataset:
            results = score_dataset(root, args.threshold, args.backend, errors)
            total = Score()
            for name, score in results.items():
                total += score
                writer.writerow([str(root), name, score.total, score.correct, score.change,
                                 score.spurious, score.eliminate, f"{score.percent_correct:.2f}"])
            writer.writerow([str(root), "TOTAL", total.total, total.correct, total.change,
                             total.spurious, total.eliminate, f"{total.percent_correct:.2f}"])
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    for message in errors:
        print(f"scorer: skipped {message}", file=sys.stderr)
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()

