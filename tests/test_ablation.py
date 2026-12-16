"""Tests for scripts/ablation.py: each variant switches off exactly one part."""

import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import ablation  # noqa: E402
import evaluate  # noqa: E402
import similarity  # noqa: E402
from lhdiff import run  # noqa: E402
from preprocess import preprocess  # noqa: E402

DATA = REPO_ROOT / "tests" / "data"
SPLIT = (DATA / "split_old.java", DATA / "split_new.java")
SLIDE = (DATA / "slide24_old.java", DATA / "slide24_new.java")
FIXTURES = REPO_ROOT / "tests" / "eval_data"


def method(name):
    return ablation.VARIANTS[name][1]


class VariantTests(unittest.TestCase):
    def test_every_requested_variant_exists(self):
        self.assertEqual(list(ablation.VARIANTS), ["full", "diff-only", "no-simhash",
                                                   "content-only", "context-only", "no-splits"])

    def test_full_is_the_tool(self):
        for old, new in (SPLIT, SLIDE):
            self.assertEqual(method("full")(old, new),
                             run(str(old), str(new), backend="difflib"))

    def test_diff_only_is_stage_1(self):
        old, new = SLIDE
        self.assertEqual(method("diff-only")(old, new),
                         preprocess(str(old), str(new), backend="difflib").mapping)

    def test_no_splits_loses_the_split_and_nothing_else(self):
        full, plain = method("full")(*SPLIT), method("no-splits")(*SPLIT)
        self.assertTrue(any(len(targets) > 1 for targets in full.values()))
        self.assertFalse(any(len(targets) > 1 for targets in plain.values()))
        # Every single-line match of the full tool is still there without splits
        # (a split can only displace weak matches, never add plain ones).
        for old, targets in full.items():
            if len(targets) == 1:
                self.assertEqual(plain.get(old), targets)

    def test_no_simhash_gives_stage_4_every_candidate(self):
        seen = {}

        def spy(result, candidates, threshold):
            seen.update(candidates)
            return dict(result.mapping)

        with patch.object(ablation, "resolve", side_effect=spy):
            method("no-simhash")(*SLIDE)
        result = preprocess(str(SLIDE[0]), str(SLIDE[1]), backend="difflib")
        self.assertEqual(seen, {line: list(result.right_list) for line in result.left_list})

    def test_weight_variants_restore_the_defaults(self):
        before = (similarity.CONTENT_WEIGHT, similarity.CONTEXT_WEIGHT)
        seen = []
        real = ablation.resolve

        def spy(result, candidates, threshold):
            seen.append((similarity.CONTENT_WEIGHT, similarity.CONTEXT_WEIGHT))
            return real(result, candidates, threshold=threshold)

        with patch.object(ablation, "resolve", side_effect=spy):
            method("content-only")(*SLIDE)
            method("context-only")(*SLIDE)
        self.assertEqual(seen, [(1.0, 0.0), (0.0, 1.0)])
        self.assertEqual((similarity.CONTENT_WEIGHT, similarity.CONTEXT_WEIGHT), before)


class RunTests(unittest.TestCase):
    def test_one_row_per_variant_and_dataset_scored_like_evaluate(self):
        with patch.dict(evaluate.DATASETS, {"provided": FIXTURES, "new": FIXTURES}):
            rows = ablation.run_ablation(["full", "diff-only"], ["provided", "new"])
            main = evaluate.totals(r for r in evaluate.evaluate("provided", ["tool"], False))
        self.assertEqual([(r["variant"], r["dataset"]) for r in rows],
                         [("full", "provided"), ("diff-only", "provided"),
                          ("full", "new"), ("diff-only", "new")])
        self.assertEqual((rows[0]["correct"], rows[0]["total"]), (main.correct, main.total))
        self.assertTrue(all(r["errors"] == 0 for r in rows))

    def test_main_writes_the_csv(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.dict(evaluate.DATASETS, {"provided": FIXTURES, "new": FIXTURES}), \
                patch.object(ablation, "figure", return_value=False), \
                patch("sys.stdout"), patch("sys.stderr"):
            status = ablation.main(["--out", folder, "--variant", "diff-only"])
            with (Path(folder) / "ablation.csv").open(newline="") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(status, 0)   # no "full" row, so no check against the report numbers
        self.assertEqual(list(rows[0]), ablation.FIELDS)
        self.assertEqual(len(rows), 2)


if __name__ == "__main__":
    unittest.main()
