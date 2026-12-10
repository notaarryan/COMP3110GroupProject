from __future__ import annotations

import argparse
import csv
import math
import sys
from dataclasses import dataclass
from pathlib import Path

from dataset_loader import evaluation_pairs, load_dataset
from lhdiff import DEFAULT_THRESHOLD, run


@dataclass(frozen=True)
class Score:
    correct: int = 0
    change: int = 0
    spurious: int = 0
    eliminate: int = 0

    @property
    def total(self) -> int:
        return self.correct + self.change + self.spurious + self.eliminate

    @property
    def percent_correct(self) -> float:
        return 100.0 * self.correct / self.total if self.total else 0.0

    def __add__(self, other: Score) -> Score:
        return Score(self.correct + other.correct, self.change + other.change,
                     self.spurious + other.spurious, self.eliminate + other.eliminate)


def score_mapping(expected: dict[int, set[int]], predicted: dict[int, list[int]]) -> Score:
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
                  backend: str = "auto") -> dict[str, Score]:
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("threshold must be finite and between 0 and 1")
    results = {}
    for test in load_dataset(root):
        for pair in evaluation_pairs(test):
            relative = test.xml_path.relative_to(Path(root)).as_posix()
            key = f"{relative}:v{pair.version}"
            predicted = run(str(pair.old_path), str(pair.new_path), threshold, backend)
            results[key] = score_mapping(pair.expected, predicted)
    return results


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Score LHDiff against XML ground truth")
    parser.add_argument("dataset", nargs="+", type=Path)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--backend", choices=["auto", "gnu", "difflib"], default="auto")
    args = parser.parse_args(argv)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["dataset", "file", "total", "correct", "change", "spurious",
                     "eliminate", "percent_correct"])
    try:
        for root in args.dataset:
            results = score_dataset(root, args.threshold, args.backend)
            total = Score()
            for name, score in results.items():
                total += score
                writer.writerow([str(root), name, score.total, score.correct, score.change,
                                 score.spurious, score.eliminate, f"{score.percent_correct:.2f}"])
            writer.writerow([str(root), "TOTAL", total.total, total.correct, total.change,
                             total.spurious, total.eliminate, f"{total.percent_correct:.2f}"])
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

