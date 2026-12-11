"""Tests for split.py and lhdiff.py (P5)."""

import contextlib
import io
import os
import random
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from lhdiff import format_mapping, main, run  # noqa: E402
from preprocess import preprocess  # noqa: E402
from similarity import content_similarity  # noqa: E402
from split import SPLIT_THRESHOLD, _best_run, detect_splits  # noqa: E402

DATA = os.path.join(REPO_ROOT, "tests", "data")
OLD = os.path.join(DATA, "split_old.java")
NEW = os.path.join(DATA, "split_new.java")


def stage1(old_lines, new_lines):
    """Run stage 1 (difflib) on two small in-memory files."""
    with tempfile.TemporaryDirectory() as workdir:
        paths = []
        for name, lines in (("old", old_lines), ("new", new_lines)):
            path = os.path.join(workdir, name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
            paths.append(path)
        return preprocess(*paths, backend="difflib")


class SplitTests(unittest.TestCase):
    def test_slide_split_end_to_end(self):
        self.assertEqual(run(OLD, NEW, backend="difflib")[0], [0, 1, 2])

    def test_replaces_partial_match_without_mutating_input(self):
        result = preprocess(OLD, NEW, backend="difflib")
        mapping = {**result.mapping, 0: [1]}
        self.assertEqual(detect_splits(result, mapping)[0], [0, 1, 2])
        self.assertEqual(mapping[0], [1])

    def test_output_is_one_indexed(self):
        # The course's table: a header, then one row per old line, numbers
        # right-aligned. Old line 3 is unmatched; a split prints its first line.
        self.assertEqual(format_mapping({1: [3], 0: [0, 1]}, 3), [
            "Old file line    New file line",
            "1                1",
            "2                4",
            "3               -1",
        ])
        self.assertEqual(format_mapping({1: [3], 0: [0, 1]}, 3, verbose=True)[1],
                         "1                1  (split: 1,2)")

    def test_matches_the_course_example(self):
        self.assertEqual(format_mapping({0: [0], 1: [2]}, 3), [
            "Old file line    New file line",
            "1                1",
            "2                3",
            "3               -1",
        ])

    def test_wide_numbers_stay_right_aligned(self):
        rows = format_mapping({0: [99], 9: [0]}, 10)
        self.assertEqual(rows[1], " 1              100")
        self.assertEqual(rows[2], " 2               -1")
        self.assertEqual(rows[10], "10                1")

    def test_keeps_a_better_single_match(self):
        # Old line 1 only gained a space (whitespace-identical match). A split
        # elsewhere scores 0.92; it must not replace the perfect match.
        result = stage1(
            ["int a = 1;", "total = computeTotal(order, taxRate);", "int b = 2;",
             "int c = 3;", "int d = 4;", "int e = 5;", "int f = 6;"],
            ["int a = 1;", "total = computeTotal(order, taxRate) ;", "int b = 2;",
             "int c = 3;", "int d = 4;", "int e = 5;",
             "totals = computeTotal(orders,", "taxRates);", "int f = 6;"])
        self.assertEqual(detect_splits(result, {**result.mapping, 1: [1]})[1], [1])

    def test_takes_a_fragment_from_a_weak_match(self):
        # The deleted println was weakly matched to a fragment of the split
        # signature; that used to block the split (dataset split05).
        result = stage1(
            ["a();", "void process(String name, long count, boolean flag) {",
             'System.out.println("importing " + name);', "b();"],
            ["a();", "void process(String name,", "long count,", "boolean flag) {", "b();"])
        mapping = {**result.mapping, 2: [1]}
        merged = detect_splits(result, mapping)
        self.assertEqual(merged[1], [1, 2, 3])
        self.assertNotIn(2, merged)  # the println is now deleted
        self.assertEqual(mapping[2], [1])  # input untouched

    def test_does_not_take_a_fragment_from_a_strong_match(self):
        # Old line 2 ("long count;") matches the fragment "long count," with
        # content similarity 0.9, above the split threshold, so its match is
        # protected and the signature split can't form. The lines differ, so
        # diff leaves both unmatched and the rule is really exercised.
        result = stage1(
            ["a();", "void process(String name, long count, boolean flag) {",
             "long count;", "b();"],
            ["a();", "void process(String name,", "long count,", "boolean flag) {", "b();"])
        self.assertIn(2, result.left_list)
        self.assertIn(2, result.right_list)
        mapping = {**result.mapping, 2: [2]}
        merged = detect_splits(result, mapping)
        self.assertEqual(merged[2], [2])
        self.assertNotIn(1, merged)

    def test_rejects_a_split_below_the_threshold(self):
        # The two new lines join to "total=compute(order);", similarity 0.62
        # with the old line: a real run, but under SPLIT_THRESHOLD.
        result = stage1(
            ["a();", "total = computeTotal(order, taxRate);", "b();"],
            ["a();", "total = compute(", "order);", "b();"])
        self.assertNotIn(1, detect_splits(result, result.mapping))

    def test_line_released_by_one_split_can_be_used_by_another(self):
        # Old 1 starts matched to new 5, a fragment of old 3's split. Old 1's
        # own split (new 1-3) replaces that match, and new 5 must then be free
        # for old 3's split.
        result = stage1(
            ["a();", "void process(String name, long count, boolean flag) {", "b();",
             "int total = compute(order, tax);", "c();"],
            ["a();", "void process(String name,", "long count,", "boolean flag) {", "b();",
             "int total = compute(order,", "tax);", "c();"])
        merged = detect_splits(result, {**result.mapping, 1: [5]})
        self.assertEqual(merged[1], [1, 2, 3])
        self.assertEqual(merged[3], [5, 6])

    def test_pruned_search_matches_plain_search(self):
        # _best_run skips runs it can prove score under the threshold. Compare
        # it with a plain search on random cases where a split is acceptable.
        def plain(target, allowed, squashed):
            best_score, best_run = 0.0, []
            for start in sorted(allowed):
                joined, run_, score, new = "", [], 0.0, start
                while new in allowed and squashed[new]:
                    next_score = content_similarity(target, joined + squashed[new])
                    if next_score <= score:
                        break
                    joined, score = joined + squashed[new], next_score
                    run_.append(new)
                    new += 1
                if len(run_) > 1 and score > best_score:
                    best_score, best_run = score, run_
            return best_score, best_run

        rng = random.Random(1)
        alphabet = "abcde(),;=xy"
        checked = 0
        for _ in range(600):
            target = "".join(rng.choice(alphabet) for _ in range(rng.randint(3, 30)))
            pieces = [target[i:i + 4] for i in range(0, len(target), 4)]
            pieces = [p if rng.random() > 0.2 else p[:-1] + rng.choice(alphabet) for p in pieces]
            noise = ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 8)))
                     for _ in range(rng.randint(0, 3))]
            squashed = noise + pieces + noise[::-1]
            allowed = {i for i in range(len(squashed)) if rng.random() < 0.9}
            expected = plain(target, allowed, squashed)
            got = _best_run(target, allowed, squashed)
            if expected[0] >= SPLIT_THRESHOLD or got[0] >= SPLIT_THRESHOLD:
                checked += 1
                self.assertEqual(got, expected)
        self.assertGreater(checked, 50)


class CliTests(unittest.TestCase):
    """lhdiff.main: the printed `old new` table and its error exits."""

    def cli(self, *args):
        """Run main(args) and return (stdout lines, exit code)."""
        out = io.StringIO()
        code = 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                main([*args, "--backend", "difflib"])
            except SystemExit as exit_:
                code = exit_.code if isinstance(exit_.code, int) else 1
        return out.getvalue().splitlines(), code

    def files(self, old_lines, new_lines):
        """Write two temporary files and return their paths."""
        workdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, workdir)
        paths = []
        for name, lines in (("old.java", old_lines), ("new.java", new_lines)):
            path = os.path.join(workdir, name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("".join(line + "\n" for line in lines))
            paths.append(path)
        return paths

    def test_normal_output(self):
        old, new = self.files(["a();", "b();", "c();"], ["a();", "x();", "b();", "c();"])
        self.assertEqual(self.cli(old, new), ([
            "Old file line    New file line",
            "1               1",
            "2               3",
            "3               4",
        ], 0))

    def test_deleted_line_prints_minus_one(self):
        old, new = self.files(["a();", "gone(42, \"text\");", "c();"], ["a();", "c();"])
        self.assertEqual(self.cli(old, new), ([
            "Old file line    New file line",
            "1                1",
            "2               -1",
            "3                2",
        ], 0))

    def test_split_prints_its_first_line(self):
        self.assertEqual(self.cli(OLD, NEW), ([
            "Old file line    New file line",
            "1               1",
            "2               4",
            "3               5",
        ], 0))

    def test_verbose_lists_the_whole_split(self):
        self.assertEqual(self.cli(OLD, NEW, "--verbose"), ([
            "Old file line    New file line",
            "1               1  (split: 1,2,3)",
            "2               4",
            "3               5",
        ], 0))

    def test_missing_file_exits_with_code_2(self):
        lines, code = self.cli(os.path.join(DATA, "no_such_file.java"), NEW)
        self.assertEqual((lines, code), ([], 2))

    def test_directory_exits_with_code_2(self):
        lines, code = self.cli(DATA, NEW)
        self.assertEqual((lines, code), ([], 2))

    def test_empty_new_file_makes_every_line_minus_one(self):
        old, new = self.files(["a();", "b();", "c();"], [])
        self.assertEqual(self.cli(old, new), ([
            "Old file line    New file line",
            "1               -1",
            "2               -1",
            "3               -1",
        ], 0))


if __name__ == "__main__":
    unittest.main()
