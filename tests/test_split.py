"""Tests for split.py and lhdiff.py (P5)."""

import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from lhdiff import format_mapping, run  # noqa: E402
from preprocess import preprocess  # noqa: E402
from split import detect_splits  # noqa: E402

DATA = os.path.join(REPO_ROOT, "tests", "data")
OLD = os.path.join(DATA, "split_old.java")
NEW = os.path.join(DATA, "split_new.java")


class SplitTests(unittest.TestCase):
    def test_slide_split_end_to_end(self):
        self.assertEqual(run(OLD, NEW, backend="difflib")[0], [0, 1, 2])

    def test_replaces_partial_match_without_mutating_input(self):
        result = preprocess(OLD, NEW, backend="difflib")
        mapping = {**result.mapping, 0: [1]}
        self.assertEqual(detect_splits(result, mapping)[0], [0, 1, 2])
        self.assertEqual(mapping[0], [1])

    def test_output_is_one_indexed(self):
        self.assertEqual(format_mapping({1: [3], 0: [0, 1]}), ["1-1,2", "2-4"])


if __name__ == "__main__":
    unittest.main()
