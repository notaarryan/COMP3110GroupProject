import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scorer import Score, score_dataset, score_mapping


class ScorerTests(unittest.TestCase):
    def test_four_categories_and_unlisted_lines(self):
        expected = {0: {2}, 1: set(), 2: {4}, 3: set(), 4: {6}}
        predicted = {0: [2], 2: [9], 3: [5], 99: [100]}
        self.assertEqual(score_mapping(expected, predicted), Score(2, 1, 1, 1))

    def test_alternatives_and_split_predictions(self):
        expected = {0: {4, 5, 6}, 1: {7, 8}, 2: {9}}
        predicted = {0: [5], 1: [7, 8], 2: [10, 11]}
        self.assertEqual(score_mapping(expected, predicted), Score(2, 1, 0, 0))

    def test_explicit_empty_prediction_means_deleted(self):
        self.assertEqual(score_mapping({0: set(), 1: {2}}, {0: [], 1: []}),
                         Score(1, 0, 0, 1))

    def test_weighted_dataset_accuracy_and_empty_score(self):
        total = Score(1) + Score(0, 9)
        self.assertEqual(total.total, 10)
        self.assertEqual(total.percent_correct, 10.0)
        self.assertEqual(Score().percent_correct, 0.0)

    @patch("scorer.run", return_value={})
    def test_loader_integration_skips_identity_and_keeps_later_versions(self, runner):
        scores = score_dataset(REPO_ROOT / "dataset" / "provided", backend="difflib")
        self.assertIn("BaseTypes.xml:v7", scores)
        self.assertFalse(any(key.endswith(":v1") for key in scores))
        self.assertEqual(runner.call_count, len(scores))
        self.assertTrue(all(score.total > 0 for score in scores.values()))


    @patch("scorer.run")
    def test_bad_files_are_reported_and_the_rest_still_scored(self, runner):
        def fake_run(old, new, *rest):
            if "GC" in old:
                raise RuntimeError("boom")
            return {}

        runner.side_effect = fake_run
        with tempfile.TemporaryDirectory() as folder:
            provided = REPO_ROOT / "dataset" / "provided"
            for stem in ("asdf", "GC"):
                for path in provided.glob(f"{stem}[._]*"):
                    shutil.copy(path, folder)
            Path(folder, "broken.xml").write_text("<TEST NAME='x' FILE='x.java'>")
            errors = []
            scores = score_dataset(folder, errors=errors)
        self.assertEqual(list(scores), ["asdf.xml:v2"])
        self.assertEqual(sorted(e.split(":")[0] for e in errors), ["GC.xml", "broken.xml"])
        self.assertIn("GC.xml:v2: RuntimeError: boom", errors)

    @patch("scorer.run", side_effect=RuntimeError("boom"))
    def test_without_an_error_list_a_failure_is_raised(self, runner):
        with tempfile.TemporaryDirectory() as folder:
            for path in (REPO_ROOT / "dataset" / "provided").glob("asdf[._]*"):
                shutil.copy(path, folder)
            with self.assertRaisesRegex(RuntimeError, "boom"):
                score_dataset(folder)


if __name__ == "__main__":
    unittest.main()
