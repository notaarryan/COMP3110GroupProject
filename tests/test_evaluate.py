"""Tests for scripts/evaluate.py's scoring, using the hand-made fixture in tests/eval_data/.

multi.xml has 3 versions: VERSION 1 (identity, never scored), VERSION 2
(old line 2 deleted) and VERSION 3 (lines reordered, old line 2 has an ALT).
Old line 3 is deliberately unlisted, so it must never be scored.
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import evaluate  # noqa: E402
from evaluate import Counts, baseline_method, change_type, complete, score_pair  # noqa: E402

FIXTURES = REPO_ROOT / "tests" / "eval_data"


class ScorePairTests(unittest.TestCase):
    def test_alt_counts_as_correct(self):
        expected = {0: {4, 5}}  # NEW 5, ALT 6 (0-indexed 4 and 5)
        self.assertEqual(score_pair(expected, {0: [5]}).correct, 1)
        self.assertEqual(score_pair(expected, {0: [4]}).correct, 1)

    def test_deleted_vs_deleted_is_correct(self):
        self.assertEqual(score_pair({0: set()}, {0: []}), Counts(total=1, correct=1))

    def test_error_types(self):
        expected = {0: {1}, 1: set(), 2: {3}}
        predicted = {0: [7], 1: [2], 2: []}
        self.assertEqual(score_pair(expected, predicted),
                         Counts(total=3, change=1, spurious=1, eliminate=1))

    def test_missing_prediction_is_incorrect(self):
        counts = score_pair({0: {0}, 1: set()}, {0: [0]})
        self.assertEqual(counts, Counts(total=2, correct=1, missing=1))
        self.assertEqual(counts.incorrect, 1)

    def test_crash_counts_every_line_incorrect(self):
        counts = score_pair({0: {0}, 1: set()}, None)
        self.assertEqual(counts, Counts(total=2, missing=2))
        self.assertEqual(counts.accuracy, 0.0)

    def test_unmapped_old_lines_become_predicted_deletions(self):
        self.assertEqual(complete({1: [4]}, 3), {0: [], 1: [4], 2: []})


class MethodTests(unittest.TestCase):
    def test_baseline_maps_only_identical_lines(self):
        mapping = baseline_method(FIXTURES / "multi_1.java", FIXTURES / "multi_2.java")
        self.assertEqual(mapping, {0: [0], 2: [1], 3: [2]})  # "int b" was deleted

    def test_change_type_comes_from_the_new_dataset_prefix(self):
        self.assertEqual(change_type("new", "datastruct03"), "datastruct")
        self.assertEqual(change_type("provided", "GC2"), "")


class EvaluateTests(unittest.TestCase):
    def run_fixture(self, method):
        with patch.dict(evaluate.DATASETS, {"provided": FIXTURES}), \
                patch.dict(evaluate.METHODS, {"fake": method}):
            return evaluate.evaluate("provided", ["fake"], verbose=False)

    def test_version_1_skipped_and_each_version_compares_with_version_1(self):
        calls = []

        def fake(old_path, new_path):
            calls.append((old_path.name, new_path.name))
            return {}

        rows = self.run_fixture(fake)
        self.assertEqual([row.version for row in rows], [2, 3])
        self.assertEqual(calls, [("multi_1.java", "multi_2.java"),
                                 ("multi_1.java", "multi_3.java")])

    def test_only_listed_lines_are_scored(self):
        rows = self.run_fixture(lambda old, new: {})
        self.assertEqual([row.counts.total for row in rows], [3, 3])  # old line 3 unlisted

    def test_perfect_predictions_per_version(self):
        answers = {"multi_2.java": {0: [0], 3: [2]},            # old 2 deleted
                   "multi_3.java": {0: [1], 1: [3], 3: [0]}}    # old 2 via its ALT
        rows = self.run_fixture(lambda old, new: answers[new.name])
        self.assertEqual([(r.counts.correct, r.counts.total) for r in rows], [(3, 3), (3, 3)])

    def test_broken_xml_is_reported_without_stopping_the_run(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("multi.xml", "multi_1.java", "multi_2.java", "multi_3.java"):
                shutil.copy(FIXTURES / name, folder)
            Path(folder, "broken.xml").write_text("<TEST NAME='x' FILE='x.java'>")
            with patch.dict(evaluate.DATASETS, {"provided": Path(folder)}), \
                    patch.dict(evaluate.METHODS, {"fake": lambda old, new: {}}):
                rows = evaluate.evaluate("provided", ["fake"], verbose=False)
        self.assertEqual([(r.file, bool(r.error)) for r in rows],
                         [("broken", True), ("multi", False), ("multi", False)])

    def test_crashing_method_is_reported_and_scored_incorrect(self):
        def crash(old_path, new_path):
            raise RuntimeError("boom")

        rows = self.run_fixture(crash)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIn("boom", row.error)
            self.assertEqual(row.counts, Counts(total=3, missing=3))

    @patch("evaluate.read_lines", side_effect=PermissionError("denied"))
    def test_unreadable_old_file_counts_as_missing_not_a_crash(self, _):
        rows = self.run_fixture(lambda old, new: {})
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIn("PermissionError", row.error)
            self.assertEqual(row.counts, Counts(total=3, missing=3))

    def test_exit_status_is_1_when_a_file_failed(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as out:
            for name in ("multi.xml", "multi_1.java", "multi_2.java", "multi_3.java"):
                shutil.copy(FIXTURES / name, folder)
            datasets = {"provided": Path(folder)}
            methods = {"fake": lambda old, new: {}}
            with patch.dict(evaluate.DATASETS, datasets, clear=True), \
                    patch.dict(evaluate.METHODS, methods, clear=True), \
                    patch("sys.stdout"), patch("sys.stderr"):
                clean = evaluate.main(["--out", out])
                Path(folder, "broken.xml").write_text("<TEST NAME='x' FILE='x.java'>")
                broken = evaluate.main(["--out", out])
        self.assertEqual((clean, broken), (0, 1))


class ChangedLinesTests(unittest.TestCase):
    """The changed-lines-only metric: lines whose exact text is gone from the new file."""

    def pairs(self):
        from dataset_loader import evaluation_pairs, load_test
        return {p.version: p for p in evaluation_pairs(load_test(FIXTURES / "multi.xml"))}

    def test_only_labelled_lines_whose_text_is_gone_count(self):
        pairs = self.pairs()
        # v2 deletes "int b = 2;" (old line 2); lines 1 and 4 survive unchanged,
        # and the unlisted line 3 is never counted.
        self.assertEqual(evaluate.changed_lines(pairs[2]), {1})
        # v3 only reorders: every labelled line's text is still there.
        self.assertEqual(evaluate.changed_lines(pairs[3]), set())

    def test_changed_counts_are_a_subset_of_the_main_counts(self):
        with patch.dict(evaluate.DATASETS, {"provided": FIXTURES}):
            rows = evaluate.evaluate("provided", ["fake"], verbose=False,
                                     registry={"fake": lambda old, new: {}})
        v2 = next(r for r in rows if r.version == 2)
        # Predicting "everything deleted" is right only for the deleted line,
        # which is also the only changed line.
        self.assertEqual((v2.counts.total, v2.counts.correct), (3, 1))
        self.assertEqual((v2.changed.total, v2.changed.correct), (1, 1))
        self.assertEqual(evaluate.totals(rows, changed=True).total, 1)

    def test_the_summary_reports_changed_lines_without_touching_the_main_numbers(self):
        with patch.dict(evaluate.DATASETS, {"provided": FIXTURES}):
            rows = evaluate.evaluate("provided", ["fake"], verbose=False,
                                     registry={"fake": lambda old, new: {}})
        with patch("sys.stdout"):
            summary = evaluate.summarize(rows, ["provided"], ["fake"])
        fake = summary["fake"]
        self.assertEqual(fake["datasets"]["provided"]["total"], 6)
        self.assertEqual(fake["changed_lines_only"]["provided"]["total"], 1)
        self.assertEqual(fake["changed_lines_only"]["combined"]["correct"], 1)


class BackendTests(unittest.TestCase):
    @patch("evaluate.run", return_value={})
    def test_tool_runs_with_the_pinned_difflib_backend(self, runner):
        evaluate.tool_method(Path("a.java"), Path("b.java"))
        self.assertEqual(runner.call_args.kwargs["backend"], "difflib")
        self.assertEqual(evaluate.TOOL_BACKEND, "difflib")


if __name__ == "__main__":
    unittest.main()
