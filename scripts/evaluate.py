#!/usr/bin/env python3
"""Evaluate LHDiff and a plain-diff baseline against the XML ground truth.

Ground truth comes from Ujwal's `dataset_loader.py` and each file pair is
scored by Tobi's `scorer.score_mapping`. This script adds the baseline, the
per-dataset and per-change-type summaries, crash handling and the CSV/JSON
output. The tool runs with its default threshold and the difflib backend,
pinned so the numbers are the same on every machine (with `auto`, a machine
with GNU diff would use it and can score differently; see INTERFACE.md).
This script never tunes it.

Scoring rules (INTERFACE.md, "Dataset format"):
- Only the ORIG lines listed in VERSION 2 and higher are scored. VERSION 1 is
  identity and is skipped.
- A prediction is correct if any predicted new line equals NEW or an ALT.
  A predicted deletion (-1) is correct only if the ground truth is -1.
- Errors: change = mapped to the wrong line, spurious = mapped a deleted line,
  eliminate = reported a surviving line as deleted, missing = no prediction
  at all (the method crashed on that pair, or its files could not be read).
- A test whose XML can't be loaded has no scored lines to count, so it is
  reported as an error, and the script exits with status 1 because the
  totals then leave that test out.

A method's output omits deleted lines (INTERFACE.md), so before scoring every
old line the method didn't map is filled in as deleted. A prediction can then
only be missing when the method crashed.

Changed lines only: most labelled lines in our dataset are unchanged, and any
diff gets those right, which inflates accuracy. So the summary also reports
accuracy over the labelled old lines whose exact text does not appear as a
line anywhere in the new file ("changed lines"). The main numbers are not
affected.

Usage:
    python3 scripts/evaluate.py [--dataset provided|new|all]
                                [--method tool|baseline|all] [--verbose] [--out DIR]
Writes results/evaluation.csv (one row per file, version and method) and
results/summary.json (the summary tables).
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import platform
import re
import sys
import time
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Iterable

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from dataset_loader import EvalPair, evaluation_pairs, load_test  # noqa: E402
from lhdiff import DEFAULT_THRESHOLD, run  # noqa: E402
from preprocess import read_lines  # noqa: E402
from scorer import score_mapping  # noqa: E402

DATASETS = {"provided": REPO / "dataset" / "provided", "new": REPO / "dataset" / "new"}
Mapping = dict[int, list[int]]  # 0-indexed old line -> 0-indexed new lines ([] = deleted)
Method = Callable[[Path, Path], Mapping]


# --------------------------------------------------------------------------
# Methods: each takes (old file, new file) and returns a 0-indexed mapping.

#: The diff backend the tool is scored with. Pinned (not "auto") so the
#: results match the report figures and don't depend on the machine.
TOOL_BACKEND = "difflib"


def tool_method(old_path: Path, new_path: Path) -> Mapping:
    """LHDiff with its default threshold and the pinned backend."""
    return run(str(old_path), str(new_path), backend=TOOL_BACKEND)


def baseline_method(old_path: Path, new_path: Path) -> Mapping:
    """What plain diff can do: identical lines map one to one, the rest are deleted.

    difflib.SequenceMatcher on the raw lines (no normalization). It can't
    follow moved or modified lines, so those count as deletions.
    """
    old, new = read_lines(str(old_path)), read_lines(str(new_path))
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    mapping: Mapping = {}
    for tag, i1, i2, j1, _ in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                mapping[i1 + offset] = [j1 + offset]
    return mapping


METHODS: dict[str, Method] = {"tool": tool_method, "baseline": baseline_method}


# --------------------------------------------------------------------------
# Scoring

@dataclass
class Counts:
    total: int = 0
    correct: int = 0
    change: int = 0
    spurious: int = 0
    eliminate: int = 0
    missing: int = 0

    @property
    def incorrect(self) -> int:
        """Lines not scored correct (total - correct)."""
        return self.total - self.correct

    @property
    def accuracy(self) -> float:
        """Percentage correct; 0.0 when nothing was scored."""
        return 100.0 * self.correct / self.total if self.total else 0.0

    def add(self, other: Counts) -> None:
        """Add another set of counts to this one."""
        for name in ("total", "correct", "change", "spurious", "eliminate", "missing"):
            setattr(self, name, getattr(self, name) + getattr(other, name))

    def as_dict(self) -> dict[str, float | int]:
        """The counts plus incorrect and accuracy, for JSON."""
        return {**asdict(self), "incorrect": self.incorrect, "accuracy": round(self.accuracy, 2)}


def complete(mapping: Mapping, old_line_count: int) -> Mapping:
    """Fill every old line the method left out as deleted ([])."""
    return {line: list(mapping.get(line, [])) for line in range(old_line_count)}


def score_pair(expected: dict[int, set[int]], predicted: Mapping | None) -> Counts:
    """Score the labelled lines. `predicted` None means the method crashed."""
    if predicted is None:
        return Counts(total=len(expected), missing=len(expected))
    present = {line: acceptable for line, acceptable in expected.items() if line in predicted}
    score = score_mapping(present, predicted)
    return Counts(total=len(expected), correct=score.correct, change=score.change,
                  spurious=score.spurious, eliminate=score.eliminate,
                  missing=len(expected) - len(present))


def changed_lines(pair: EvalPair) -> set[int]:
    """The labelled old lines (0-indexed) whose exact text appears nowhere in
    the new file: the lines a plain diff cannot simply carry over."""
    new_text = set(read_lines(str(pair.new_path)))
    old_text = read_lines(str(pair.old_path))
    return {line for line in pair.expected
            if line >= len(old_text) or old_text[line] not in new_text}


def change_type(dataset: str, stem: str) -> str:
    """For our dataset the change type is the file-name prefix, e.g. split03 -> split."""
    if dataset != "new":
        return ""
    match = re.match(r"[A-Za-z]+", stem)
    return match.group(0).lower() if match else ""


# --------------------------------------------------------------------------
# Running

@dataclass
class Row:
    dataset: str
    file: str
    version: int
    method: str
    change_type: str
    counts: Counts
    changed: Counts = field(default_factory=Counts)  # changed lines only
    seconds: float = 0.0
    error: str = ""
    wrong: list[str] = field(default_factory=list)  # --verbose details

    def csv_row(self) -> list[object]:
        """This row as written to evaluation.csv."""
        c = self.counts
        return [self.dataset, self.file, self.version, self.method, self.change_type,
                c.total, c.correct, c.incorrect, f"{c.accuracy:.2f}", c.change, c.spurious,
                c.eliminate, c.missing, f"{self.seconds:.3f}", self.error,
                self.changed.total, self.changed.correct]


CSV_HEADER = ["dataset", "file", "version", "method", "change_type", "total", "correct",
              "incorrect", "accuracy", "change", "spurious", "eliminate", "missing",
              "seconds", "error", "changed_total", "changed_correct"]


def describe_wrong(pair: EvalPair, predicted: Mapping) -> list[str]:
    """One line per wrong prediction, with the old and new text (1-indexed)."""
    old = read_lines(str(pair.old_path))
    new = read_lines(str(pair.new_path))
    out = []
    for line, acceptable in sorted(pair.expected.items()):
        got = predicted.get(line)
        if got is not None and (acceptable & set(got) if acceptable else not got):
            continue
        want = "-1" if not acceptable else "/".join(str(n + 1) for n in sorted(acceptable))
        shown = "missing" if got is None else ",".join(str(n + 1) for n in got) or "-1"
        text_new = " | ".join(new[n].strip() for n in (got or []) if n < len(new))
        out.append(f"  v{pair.version} ORIG {line + 1}: expected {want}, predicted {shown}\n"
                   f"      old: {old[line].strip() if line < len(old) else '?'}\n"
                   f"      new: {text_new or '(none)'}")
    return out


def evaluate(dataset: str, methods: Iterable[str], verbose: bool,
             registry: dict[str, Method] | None = None) -> list[Row]:
    """Score each named method on every scored version of `dataset`.

    `registry` maps method names to functions (default: METHODS); the
    ablation study passes its own variants here, so they are scored by
    exactly the same code.
    """
    table = METHODS if registry is None else registry
    rows: list[Row] = []
    root = DATASETS[dataset]
    for xml_path in sorted(root.glob("*.xml"), key=lambda p: p.name.lower()):
        stem = xml_path.stem
        kind = change_type(dataset, stem)
        try:
            pairs = list(evaluation_pairs(load_test(xml_path)))
        except Exception as load_error:  # a broken ground-truth file: report and move on
            for method in methods:
                rows.append(Row(dataset, stem, 0, method, kind, Counts(),
                                error=f"load failed: {load_error}"))
            continue
        for pair in pairs:
            try:
                changed = changed_lines(pair)
            except OSError:
                changed = set()   # the method run below reports the read error
            for method in methods:
                start = time.perf_counter()
                error = ""
                predicted: Mapping | None
                try:  # reading the old file is inside: a missing file counts as missing lines
                    old_count = len(read_lines(str(pair.old_path)))
                    predicted = complete(table[method](pair.old_path, pair.new_path), old_count)
                except Exception as exc:  # count the pair's lines as incorrect, keep going
                    predicted = None
                    error = f"{type(exc).__name__}: {exc}"
                    if verbose:
                        traceback.print_exc()
                seconds = time.perf_counter() - start
                only_changed = {k: v for k, v in pair.expected.items() if k in changed}
                row = Row(dataset, stem, pair.version, method, kind,
                          score_pair(pair.expected, predicted),
                          changed=score_pair(only_changed, predicted),
                          seconds=seconds, error=error)
                if verbose and predicted is not None:
                    row.wrong = describe_wrong(pair, predicted)
                rows.append(row)
    return rows


# --------------------------------------------------------------------------
# Reporting

def totals(rows: Iterable[Row], changed: bool = False) -> Counts:
    """Sum the counts of `rows` (their changed-lines-only counts if `changed`)."""
    total = Counts()
    for row in rows:
        total.add(row.changed if changed else row.counts)
    return total


def print_table(title: str, first: str, groups: list[tuple[str, Counts]]) -> None:
    """Print a Total/Correct/Incorrect/Accuracy table."""
    print(f"\n{title}")
    print(f"  {first:<12}{'Total':>7}{'Correct':>9}{'Incorrect':>11}{'Accuracy':>10}")
    for label, c in groups:
        print(f"  {label:<12}{c.total:>7}{c.correct:>9}{c.incorrect:>11}{c.accuracy:>9.2f}%")


def print_errors(groups: list[tuple[str, Counts]]) -> None:
    """Print the change/spurious/eliminate/missing counts per group."""
    print("\nError breakdown (incorrect lines by type)")
    print(f"  {'':<22}{'Change':>8}{'Spurious':>10}{'Eliminate':>11}{'Missing':>9}")
    for label, c in groups:
        print(f"  {label:<22}{c.change:>8}{c.spurious:>10}{c.eliminate:>11}{c.missing:>9}")


def summarize(rows: list[Row], datasets: list[str], methods: list[str]) -> dict[str, object]:
    """Print the summary tables and return them for summary.json."""
    summary: dict[str, object] = {}
    for method in methods:
        mine = [r for r in rows if r.method == method]
        per_dataset = {d: totals(r for r in mine if r.dataset == d) for d in datasets}
        combined = totals(mine)
        kinds = sorted({r.change_type for r in mine if r.change_type})
        per_kind = {k: totals(r for r in mine if r.change_type == k) for k in kinds}
        changed = {d: totals((r for r in mine if r.dataset == d), changed=True)
                   for d in datasets}
        changed_combined = totals(mine, changed=True)
        summary[method] = {
            "datasets": {d: c.as_dict() for d, c in per_dataset.items()},
            "combined": combined.as_dict(),
            "new_by_change_type": {k: c.as_dict() for k, c in per_kind.items()},
            "changed_lines_only": {**{d: c.as_dict() for d, c in changed.items()},
                                   "combined": changed_combined.as_dict()},
        }
        groups = [(d.capitalize(), c) for d, c in per_dataset.items()] + [("Combined", combined)]
        print_table(f"== {method}", "Dataset", groups)
        print_table(f"== {method}: changed lines only", "Dataset",
                    [(d.capitalize(), c) for d, c in changed.items()]
                    + [("Combined", changed_combined)])
        if per_kind:
            print_table(f"== {method}: dataset/new by change type", "Change type",
                        list(per_kind.items()))
    print_errors([(f"{m} {d}", totals(r for r in rows if r.method == m and r.dataset == d))
                  for m in methods for d in datasets])
    return summary


def main(argv: list[str] | None = None) -> int:
    """Run the evaluation, print the tables and write evaluation.csv and summary.json."""
    parser = argparse.ArgumentParser(description="Score LHDiff and a diff baseline on the dataset.")
    parser.add_argument("--dataset", choices=["provided", "new", "all"], default="all")
    parser.add_argument("--method", choices=["tool", "baseline", "all"], default="all")
    parser.add_argument("--verbose", action="store_true", help="print every wrong prediction")
    parser.add_argument("--out", type=Path, default=REPO / "results", help="output folder")
    args = parser.parse_args(argv)

    datasets = list(DATASETS) if args.dataset == "all" else [args.dataset]
    methods = list(METHODS) if args.method == "all" else [args.method]

    rows: list[Row] = []
    for dataset in datasets:
        rows += evaluate(dataset, methods, args.verbose)

    for row in rows:
        if row.error:
            print(f"ERROR {row.dataset}/{row.file} v{row.version} [{row.method}]: {row.error}")
        if args.verbose and row.wrong:
            print(f"\n{row.dataset}/{row.file} v{row.version} [{row.method}] "
                  f"{row.counts.correct}/{row.counts.total} correct")
            print("\n".join(row.wrong))

    summary = summarize(rows, datasets, methods)
    worst = sorted((r for r in rows if r.method == "tool" and r.counts.total),
                   key=lambda r: (r.counts.accuracy, -r.counts.total))[:10]
    if worst:
        print("\nWorst files for the tool")
        for r in worst:
            print(f"  {r.dataset}/{r.file} v{r.version}: {r.counts.correct}/{r.counts.total} "
                  f"({r.counts.accuracy:.1f}%)")

    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "evaluation.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(CSV_HEADER)
        writer.writerows(row.csv_row() for row in rows)
    summary["settings"] = {
        "threshold": DEFAULT_THRESHOLD,
        "backend": TOOL_BACKEND + " (pinned)",
        "baseline": "difflib.SequenceMatcher(autojunk=False) on raw lines",
        "python": platform.python_version(),
        "errors": sum(1 for r in rows if r.error),
    }
    summary["worst_tool_files"] = [
        {"dataset": r.dataset, "file": r.file, "version": r.version, **r.counts.as_dict()}
        for r in worst]
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote {args.out / 'evaluation.csv'} and {args.out / 'summary.json'}")
    errors = sum(1 for r in rows if r.error)
    if errors:
        print(f"{errors} error(s): the totals above are incomplete (see ERROR lines)",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
