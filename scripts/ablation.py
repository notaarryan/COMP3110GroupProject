#!/usr/bin/env python3
"""Ablation study: what each pipeline component contributes.

Runs the evaluation on both datasets with one component changed at a time:

  full            the tool with its final defaults (k=5, weights 0.7/0.3,
                  threshold 0.45, split cutoff 0.85)
  diff-only       stage 1 only: the normalized diff's unchanged-line mapping
  no-simhash      no SimHash shortlist: every unmatched new line is a
                  candidate for every unmatched old line (stage 4 scores all)
  content-only    similarity weights 1.0 content / 0.0 context
  context-only    similarity weights 0.0 content / 1.0 context
  no-splits       no split detection (stage 5 skipped)

Each variant is scored by `scripts/evaluate.py`'s own code (same scoring,
crash handling and changed-lines-only metric), with the difflib backend.
Weights are changed through `tuning_eval.parameters`, the override the
tuning search uses, so P2 and P3 see the same weights. The full variant must
reproduce the report numbers (260/298 and 1,619/1,642); the script checks it.

Usage:
    python3 scripts/ablation.py [--out results] [--variant NAME ...]

Writes results/ablation.csv (one row per variant and dataset, with runtime)
and, if matplotlib is installed, results/report/fig_ablation.{pdf,png}.
The no-simhash variant is the slow one (about 2 minutes, most of it on two
large instructor files); nothing is capped.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import evaluate  # noqa: E402
from preprocess import preprocess  # noqa: E402
from resolve import resolve  # noqa: E402
from simhash import candidate_sets  # noqa: E402
from split import detect_splits  # noqa: E402
from tuning_eval import Settings, parameters  # noqa: E402

Mapping = dict[int, list[int]]
Method = Callable[[Path, Path], Mapping]


def pipeline(old: Path, new: Path, *, all_candidates: bool = False, splits: bool = True,
             settings: Settings = Settings()) -> Mapping:
    """The tool's pipeline (as in `lhdiff.run`) with optional parts switched off."""
    with parameters(settings):
        result = preprocess(str(old), str(new), backend=evaluate.TOOL_BACKEND)
        candidates = ({line: list(result.right_list) for line in result.left_list}
                      if all_candidates else candidate_sets(result))
        mapping = resolve(result, candidates, threshold=settings.threshold)
        return detect_splits(result, mapping) if splits else mapping


def diff_only(old: Path, new: Path) -> Mapping:
    """Stage 1 alone: lines the normalized diff found unchanged."""
    return preprocess(str(old), str(new), backend=evaluate.TOOL_BACKEND).mapping


#: name -> (description, method), in report order.
VARIANTS: dict[str, tuple[str, Method]] = {
    "full": ("Full tool (final defaults)", lambda o, n: pipeline(o, n)),
    "diff-only": ("Diff only (stage 1)", diff_only),
    "no-simhash": ("No SimHash filter (all candidates)",
                   lambda o, n: pipeline(o, n, all_candidates=True)),
    "content-only": ("Content only (weights 1.0/0.0)",
                     lambda o, n: pipeline(o, n, settings=Settings(content_weight=1.0))),
    "context-only": ("Context only (weights 0.0/1.0)",
                     lambda o, n: pipeline(o, n, settings=Settings(content_weight=0.0))),
    "no-splits": ("No split detection", lambda o, n: pipeline(o, n, splits=False)),
}
SHORT_LABELS = {"full": "Full", "diff-only": "Diff\nonly", "no-simhash": "No\nSimHash",
                "content-only": "Content\nonly", "context-only": "Context\nonly",
                "no-splits": "No\nsplits"}
FIELDS = ["variant", "description", "dataset", "total", "correct", "incorrect", "accuracy",
          "changed_total", "changed_correct", "changed_accuracy", "seconds", "errors"]


def run_ablation(names: list[str], datasets: list[str]) -> list[dict[str, object]]:
    """Score each variant on each dataset; one result row per (variant, dataset)."""
    registry = {name: VARIANTS[name][1] for name in names}
    out: list[dict[str, object]] = []
    for dataset in datasets:
        rows = evaluate.evaluate(dataset, names, verbose=False, registry=registry)
        for name in names:
            mine = [r for r in rows if r.method == name]
            main, changed = evaluate.totals(mine), evaluate.totals(mine, changed=True)
            out.append({
                "variant": name, "description": VARIANTS[name][0], "dataset": dataset,
                "total": main.total, "correct": main.correct, "incorrect": main.incorrect,
                "accuracy": round(main.accuracy, 2), "changed_total": changed.total,
                "changed_correct": changed.correct, "changed_accuracy": round(changed.accuracy, 2),
                "seconds": round(sum(r.seconds for r in mine), 1),
                "errors": sum(1 for r in mine if r.error),
            })
    return out


def figure(rows: list[dict[str, object]], out: Path) -> bool:
    """Grouped bars, accuracy per variant and dataset, in the report figures' style.

    Returns False (and draws nothing) if matplotlib is not installed.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False
    import make_report_figures as figures   # the shared style, colours and sizes

    figures.style()
    names = list(dict.fromkeys(str(r["variant"]) for r in rows))
    labels = [SHORT_LABELS[n] for n in names]

    def accuracy(name: str, dataset: str) -> float:
        """Accuracy of one variant on one dataset."""
        return float(str(next(r["accuracy"] for r in rows
                              if r["variant"] == name and r["dataset"] == dataset)))

    fig, ax = plt.subplots(figsize=(figures.COLUMN, 2.1))
    figures.grouped_bars(ax, labels, [
        ("Provided", [accuracy(n, "provided") for n in names], figures.BLUE),
        ("New", [accuracy(n, "new") for n in names], figures.ORANGE)])
    ax.tick_params(axis="x", labelsize=6)
    out.mkdir(parents=True, exist_ok=True)
    figures.save(fig, out, "fig_ablation")
    return True


def main(argv: list[str] | None = None) -> int:
    """Run the chosen variants, write ablation.csv and the figure."""
    parser = argparse.ArgumentParser(description="Ablation study of the LHDiff pipeline.")
    parser.add_argument("--out", type=Path, default=ROOT / "results",
                        help="folder for ablation.csv (the figure goes in OUT/report)")
    parser.add_argument("--variant", action="append", choices=list(VARIANTS),
                        help="run only these variants (repeatable; default: all)")
    args = parser.parse_args(argv)
    names = args.variant or list(VARIANTS)

    rows = run_ablation(names, ["provided", "new"])
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "ablation.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    print(f"{'Variant':<14}{'Dataset':<10}{'Correct':>13}{'Accuracy':>10}"
          f"{'Changed only':>15}{'Seconds':>9}")
    for r in rows:
        print(f"{r['variant']!s:<14}{r['dataset']!s:<10}"
              f"{str(r['correct']) + '/' + str(r['total']):>13}{r['accuracy']!s:>9}%"
              f"{str(r['changed_correct']) + '/' + str(r['changed_total']):>15}"
              f"{r['seconds']!s:>9}")
    print(f"\nWrote {args.out / 'ablation.csv'}")
    if figure(rows, args.out / "report"):
        print(f"Wrote {args.out / 'report' / 'fig_ablation.pdf'} and .png")
    else:
        print("matplotlib not installed: figure skipped")

    full = {str(r["dataset"]): (r["correct"], r["total"]) for r in rows if r["variant"] == "full"}
    expected = {"provided": (260, 298), "new": (1619, 1642)}
    if full and full != expected:
        print(f"WARNING: the full variant gives {full}, not the report numbers {expected}",
              file=sys.stderr)
        return 1
    if any(r["errors"] for r in rows):
        print("WARNING: some pairs failed; their lines count as incorrect", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
