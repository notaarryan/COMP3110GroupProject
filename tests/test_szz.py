"""Tests for szz.py: fix detection, line filtering, and tracing on tiny git repos."""

from __future__ import annotations

import csv
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import szz  # noqa: E402

ISSUE = re.compile(szz.DEFAULT_ISSUE_PATTERN)
PATH = "src/main/java/demo/Calc.java"


def calc(check: str) -> str:
    """A small Java file. Line 6 is `check`, an if statement; "" leaves it out."""
    block = f"{check}            result = limit;\n        }}\n" if check else ""
    return ("package demo;\n"
            "\n"
            "public class Calc {\n"
            "    public int clamp(int x, int limit) {\n"
            "        int result = x;\n"
            f"{block}"
            "        return result;\n"
            "    }\n"
            "\n"
            "    public int twice(int value) {\n"
            "        return value * 2;\n"
            "    }\n"
            "}\n")


class GitRepo:
    """A throwaway repository with deterministic commit dates."""

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True)
        self.tick = 0
        self.git("init", "-q")

    def git(self, *args: str) -> str:
        self.tick += 1
        date = f"2020-01-01T00:{self.tick // 60:02d}:{self.tick % 60:02d}"
        env = {**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
        return subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
             "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", *args],
            cwd=self.root, env=env, check=True, capture_output=True, text=True).stdout

    def commit(self, message: str, files: dict[str, str]) -> str:
        for name, text in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            self.git("add", name)
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()


@unittest.skipUnless(shutil.which("git"), "needs git")
class TraceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = GitRepo(Path(self.tmp.name) / "repo")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def analyse(self) -> list[szz.Row]:
        repo = szz.Repo(self.repo.root)
        tracker = szz.Tracker(repo, None, max_file_lines=1000)
        try:
            _, rows, _ = szz.analyse(repo, szz.find_fixes(repo, "HEAD", ISSUE), tracker,
                                     max_depth=50, log=False)
        finally:
            tracker.close()
        return rows

    def test_traces_through_a_whitespace_change_that_stops_blame(self) -> None:
        self.repo.commit("Add Calc", {PATH: calc("")})
        introduced = self.repo.commit("Add a limit check",
                                      {PATH: calc("        if (x > limit + 1) {\n")})
        reformat = self.repo.commit("Reformat Calc",
                                    {PATH: calc("        if ( x > limit + 1 ) {\n")})
        fix = self.repo.commit("LANG-1 Fix off-by-one in clamp",
                               {PATH: calc("        if (x > limit) {\n")})

        rows = self.analyse()
        self.assertEqual([(r.fix, r.line, r.text) for r in rows],
                         [(fix, 6, "if ( x > limit + 1 ) {")])
        row = rows[0]
        self.assertEqual(row.blame.commit, reformat)       # plain SZZ stops at the reformat
        self.assertEqual(row.bic, introduced)               # LHDiff goes through it
        self.assertEqual(row.first_appeared, introduced)
        self.assertEqual(row.trace.status, "introduced")
        self.assertEqual(row.blame_kind, "whitespace")
        self.assertEqual(szz.line_record(row)["trace_steps"], 2)

    def test_the_primary_answer_is_the_last_real_edit(self) -> None:
        created = self.repo.commit("Add Calc", {PATH: calc("        if (x > limit) {\n")})
        changed = self.repo.commit("Change the bound",
                                   {PATH: calc("        if (x > limit + 1) {\n")})
        self.repo.commit("Fix bug in clamp", {PATH: calc("        if (x >= limit) {\n")})

        [row] = self.analyse()
        self.assertEqual(row.blame.commit, changed)
        self.assertEqual(row.bic, changed)                  # primary: its last real change
        self.assertEqual(row.first_appeared, created)       # secondary: the line's origin
        self.assertEqual(row.blame_kind, "modified")
        record = szz.line_record(row)
        self.assertEqual((record["bic"], record["bic_first_appeared"], record["agree"]),
                         (changed, created, True))

    def test_follows_a_file_rename(self) -> None:
        old = "src/main/java/demo/Old.java"
        created = self.repo.commit("Add Calc", {old: calc("        if (x > limit + 1) {\n")})
        self.repo.git("mv", old, PATH)
        self.repo.commit("Move Calc", {})
        self.repo.commit("Fix bug in clamp", {PATH: calc("        if (x > limit) {\n")})

        [row] = self.analyse()
        self.assertEqual(row.bic, created)
        self.assertEqual(row.blame.commit, created)

    def test_skips_merges_tests_and_non_fixes(self) -> None:
        self.repo.commit("Add Calc", {PATH: calc("        if (x > limit + 1) {\n")})
        self.repo.commit("Fix typo in test", {"src/test/java/demo/CalcTest.java": "class T {\n}\n"})
        self.repo.git("checkout", "-q", "-b", "side")
        side_fix = self.repo.commit("Fix bug in clamp", {PATH: calc("        if (x > limit) {\n")})
        self.repo.git("checkout", "-q", "-")
        self.repo.commit("Add docs", {"README.md": "docs\n"})
        self.repo.git("merge", "-q", "--no-ff", "-m", "Merge fix branch for bug", "side")

        repo = szz.Repo(self.repo.root)
        fixes = list(szz.find_fixes(repo, "HEAD", ISSUE, max_fixes=10))
        self.assertEqual([f.commit for f in fixes], [side_fix])
        self.assertEqual(fixes[0].files, ((PATH, PATH),))

    def test_an_added_only_fix_is_counted_but_not_traced(self) -> None:
        self.repo.commit("Add Calc", {PATH: calc("")})
        self.repo.commit("Fix bug: clamp ignored the limit",
                         {PATH: calc("        if (x > limit) {\n")})
        repo = szz.Repo(self.repo.root)
        tracker = szz.Tracker(repo, None, max_file_lines=1000)
        try:
            fixes, rows, counts = szz.analyse(repo, szz.find_fixes(repo, "HEAD", ISSUE),
                                              tracker, max_depth=50, log=False)
        finally:
            tracker.close()
        self.assertEqual((fixes, rows), ([], []))
        self.assertEqual(counts["fixes_without_traceable_lines"], 1)

    def test_a_change_made_on_a_merged_branch_is_credited_to_that_branch(self) -> None:
        created = self.repo.commit("Add Calc", {PATH: calc("        if (x > limit) {\n")})
        self.repo.git("checkout", "-q", "-b", "side")
        side = self.repo.commit("Loosen the bound", {PATH: calc("        if (x >= limit) {\n")})
        self.repo.git("checkout", "-q", "main")
        self.repo.commit("Double by adding", {PATH: calc("        if (x > limit) {\n").replace(
            "value * 2", "value + value")})
        self.repo.git("merge", "-q", "--no-ff", "-m", "Merge side", "side")
        self.repo.commit("Fix bug in clamp", {PATH: calc("        if (x > limit) {\n").replace(
            "value * 2", "value + value")})

        [row] = self.analyse()
        self.assertEqual(row.trace.status, "introduced")
        self.assertEqual(row.blame.commit, side)
        self.assertEqual(row.bic, side)                     # not the merge commit
        self.assertEqual(row.first_appeared, created)

    def test_a_merge_that_takes_the_file_unchanged_from_the_branch(self) -> None:
        self.repo.commit("Add Calc", {PATH: calc("        if (x > limit) {\n")})
        self.repo.git("checkout", "-q", "-b", "side")
        side = self.repo.commit("Loosen the bound", {PATH: calc("        if (x >= limit) {\n")})
        self.repo.git("checkout", "-q", "main")
        self.repo.commit("Add docs", {"README.md": "docs\n"})   # main leaves Calc alone
        self.repo.git("merge", "-q", "--no-ff", "-m", "Merge side", "side")
        self.repo.commit("Fix bug in clamp", {PATH: calc("        if (x > limit) {\n")})

        [row] = self.analyse()
        self.assertEqual((row.bic, row.blame.commit), (side, side))

    def test_a_file_that_only_existed_on_the_merged_branch(self) -> None:
        self.repo.commit("Add docs", {"README.md": "docs\n"})
        self.repo.git("checkout", "-q", "-b", "side")
        created = self.repo.commit("Add Calc", {PATH: calc("        if (x > limit) {\n")})
        side = self.repo.commit("Loosen the bound", {PATH: calc("        if (x >= limit) {\n")})
        self.repo.git("checkout", "-q", "main")
        self.repo.commit("More docs", {"README.md": "more docs\n"})
        self.repo.git("merge", "-q", "--no-ff", "-m", "Merge side", "side")
        self.repo.commit("Fix bug in clamp", {PATH: calc("        if (x > limit) {\n")})

        [row] = self.analyse()
        self.assertEqual((row.bic, row.blame.commit), (side, side))   # not the merge
        self.assertEqual(row.first_appeared, created)

    def merge_that_reindents(self) -> tuple[str, str]:
        """A side branch changes line 6; the merge also re-indents it."""
        self.repo.commit("Add Calc", {PATH: calc("        if (x > limit) {\n")})
        self.repo.git("checkout", "-q", "-b", "side")
        side = self.repo.commit("Loosen the bound", {PATH: calc("        if (x >= limit) {\n")})
        self.repo.git("checkout", "-q", "main")
        self.repo.commit("Add docs", {"README.md": "docs\n"})
        self.repo.git("merge", "-q", "--no-ff", "--no-commit", "side")
        merge = self.repo.commit("Merge side", {PATH: calc("        if ( x >= limit ) {\n")})
        return side, merge

    def test_a_merge_that_only_reindents_a_side_branch_line(self) -> None:
        side, merge = self.merge_that_reindents()
        self.repo.commit("Fix bug in clamp", {PATH: calc("        if (x > limit) {\n")})

        [row] = self.analyse()
        self.assertEqual(row.blame.commit, merge)              # blame stops at the merge
        self.assertEqual(row.bic, side)                        # the real edit was on side
        self.assertEqual(row.trace.kind_at(merge), "whitespace")

    def test_diff_snippet_of_a_merge_commit(self) -> None:
        _, merge = self.merge_that_reindents()
        snippet = szz.diff_snippet(szz.Repo(self.repo.root), merge, PATH, 5)
        [marked] = [row for row in snippet.split("\n") if row.startswith(">>")]
        self.assertEqual(marked, ">>+        if ( x >= limit ) {")

    def test_a_stray_carriage_return_does_not_shift_line_numbers(self) -> None:
        def cr(check: str) -> str:
            return calc(check).replace("package demo;", "package demo; // a\rb")

        self.repo.commit("Add Calc", {PATH: cr("")})
        introduced = self.repo.commit("Add a limit check",
                                      {PATH: cr("        if (x > limit + 1) {\n")})
        self.repo.commit("Fix bug in clamp", {PATH: cr("        if (x > limit) {\n")})

        [row] = self.analyse()
        self.assertEqual((row.line, row.text), (6, "if (x > limit + 1) {"))
        self.assertEqual(row.bic, introduced)
        self.assertEqual(row.blame.commit, introduced)

    def test_one_failing_fix_does_not_stop_the_run(self) -> None:
        self.repo.commit("Add Calc", {PATH: calc("        if (x > 1) {\n")})
        broken = self.repo.commit("Fix bound 2", {PATH: calc("        if (x > 2) {\n")})
        good = self.repo.commit("Fix bound 3", {PATH: calc("        if (x > 3) {\n")})
        real = szz.trace_lines

        def trace(tracker: szz.Tracker, start: str, *rest: object) -> object:
            if start == broken:   # the parent of the good fix
                raise szz.GitError("simulated failure")
            return real(tracker, start, *rest)  # type: ignore[arg-type]

        repo = szz.Repo(self.repo.root)
        tracker = szz.Tracker(repo, None, max_file_lines=1000)
        failures: list[str] = []
        try:
            with patch.object(szz, "trace_lines", side_effect=trace):
                fixes, rows, counts = szz.analyse(repo, szz.find_fixes(repo, "HEAD", ISSUE),
                                                  tracker, max_depth=50, log=False,
                                                  failures=failures)
        finally:
            tracker.close()
        self.assertEqual(counts["fixes_failed"], 1)
        self.assertEqual([f.commit for f in fixes], [broken])
        self.assertEqual([r.fix for r in rows], [broken])
        self.assertTrue(failures[0].startswith(good) and "simulated failure" in failures[0])

    def test_diff_snippet_counts_an_added_line_starting_with_plus_plus(self) -> None:
        path = "src/main/java/demo/Loop.java"
        self.repo.commit("Add Loop", {path: "a;\nb;\n"})
        added = self.repo.commit("Count", {path: "a;\n++i;\nb;\nc;\n"})
        snippet = szz.diff_snippet(szz.Repo(self.repo.root), added, path, 3)
        [marked] = [row for row in snippet.split("\n") if row.startswith(">>")]
        self.assertEqual(marked, ">>+c;")

    def test_max_fixes(self) -> None:
        self.repo.commit("Add Calc", {PATH: calc("        if (x > 1) {\n")})
        for bound in range(2, 5):
            self.repo.commit(f"Fix bound {bound}", {PATH: calc(f"        if (x > {bound}) {{\n")})
        repo = szz.Repo(self.repo.root)
        self.assertEqual(len(list(szz.find_fixes(repo, "HEAD", ISSUE, max_fixes=2))), 2)


class RuntimeTests(unittest.TestCase):
    """summary.json keeps the latest cold-cache and warm-cache runtimes."""

    COLD = {"seconds": 1000.0, "lhdiff_runs": 3000, "lhdiff_seconds": 900.0, "cache_hits": 4000}
    WARM = {"seconds": 120.0, "lhdiff_runs": 0, "lhdiff_seconds": 0.0, "cache_hits": 7000}

    def test_a_warm_run_keeps_the_previous_cold_figure_and_vice_versa(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "summary.json"
            first = szz.record_runtime(path, self.COLD)          # no file yet
            self.assertEqual(first, {"this_run": {**self.COLD, "cache": "cold"},
                                     "cold_cache": self.COLD})
            path.write_text(json.dumps({"runtime": first}))
            second = szz.record_runtime(path, self.WARM)
            self.assertEqual(second["cold_cache"], self.COLD)
            self.assertEqual(second["warm_cache"], self.WARM)
            self.assertEqual(second["this_run"], {**self.WARM, "cache": "warm"})
            path.write_text(json.dumps({"runtime": second}))
            third = szz.record_runtime(path, {**self.COLD, "seconds": 999.0})
            self.assertEqual(third["cold_cache"], {**self.COLD, "seconds": 999.0})
            self.assertEqual(third["warm_cache"], self.WARM)

    def test_an_unreadable_summary_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "summary.json"
            path.write_text("{not json")
            self.assertEqual(set(szz.record_runtime(path, self.WARM)), {"this_run", "warm_cache"})


@unittest.skipUnless(shutil.which("git"), "needs git")
class ManualCheckTests(unittest.TestCase):
    """manual_check.csv: a frozen sample whose assessments are never lost."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        repo = GitRepo(Path(self.tmp.name) / "repo")
        lines = [f"        int v{i} = x + {i};\n" for i in range(8)]
        repo.commit("Add Calc", {PATH: calc("".join(lines) + "        if (x > 1) {\n")})
        repo.commit("Fix bug", {PATH: calc("".join(l.replace("+", "-") for l in lines)
                                           + "        if (x > 1) {\n")})
        self.repo = szz.Repo(repo.root)
        tracker = szz.Tracker(self.repo, None, max_file_lines=1000)
        try:
            _, self.rows, _ = szz.analyse(self.repo, szz.find_fixes(self.repo, "HEAD", ISSUE),
                                          tracker, max_depth=50, log=False)
        finally:
            tracker.close()
        self.path = Path(self.tmp.name) / "manual_check.csv"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def read(self) -> list[dict[str, str]]:
        with self.path.open(newline="") as handle:
            return list(csv.DictReader(handle))

    def write(self, rows: list[szz.Row], seed: int, resample: bool = False) -> list[str]:
        szz.write_manual_check(self.repo, rows, self.path, 3, seed, resample)
        return [r["line"] for r in self.read()]

    def assess(self, line: str) -> None:
        records = self.read()
        for record in records:
            if record["line"] == line:
                record["ai_assessment"] = "both_correct"
        with self.path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=szz.MANUAL_FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)

    def test_the_sample_is_frozen_once_written(self) -> None:
        self.assertEqual(len(self.rows), 8)
        first = self.write(self.rows, seed=1)
        self.assess(first[0])
        # Another seed and fewer rows (as with a smaller --max-fixes): same sample.
        self.assertEqual(self.write(self.rows[:2], seed=99), first)
        self.assertEqual([r["ai_assessment"] for r in self.read()], ["both_correct", "", ""])

    def test_resample_draws_a_new_sample(self) -> None:
        first = self.write(self.rows, seed=1)
        self.assess(first[0])
        seed = next(s for s in range(2, 200)   # a seed whose new sample leaves that row out
                    if first[0] not in [str(r.line) for r in random.Random(s).sample(self.rows, 3)])
        lines = self.write(self.rows, seed=seed, resample=True)
        self.assertEqual(len(lines), 3)
        self.assertNotIn(first[0], lines)
        self.assertNotIn("both_correct", [r["ai_assessment"] for r in self.read()])

    def test_the_only_assessment_columns_are_the_ai_ones(self) -> None:
        self.write(self.rows, seed=1)
        self.assertEqual(list(self.read()[0]), szz.MANUAL_FIELDS)
        self.assertEqual(szz.MANUAL_FIELDS[-2:], ["ai_assessment", "ai_reason"])
        self.assertEqual(szz.KEPT_FIELDS, ("ai_assessment", "ai_reason"))


    def test_a_failed_rewrite_leaves_the_file_as_it_was(self) -> None:
        self.write(self.rows, seed=1)
        before = self.path.read_bytes()
        real = szz.manual_record
        calls = []

        def fail_on_second(repo: szz.Repo, row: szz.Row) -> dict[str, str]:
            calls.append(row)
            if len(calls) == 2:
                raise KeyboardInterrupt
            return real(repo, row)

        with patch.object(szz, "manual_record", side_effect=fail_on_second):
            with self.assertRaises(KeyboardInterrupt):
                szz.write_manual_check(self.repo, self.rows, self.path, 3, 1)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual([p.name for p in self.path.parent.iterdir()
                          if p.name.startswith(".manual_check")], [])


class FixDetectionTests(unittest.TestCase):
    def test_fix_keywords_and_issue_ids(self) -> None:
        for message in ["Fix NPE in StringUtils", "fixes #12", "Fixed a crash",
                        "Bug in DateUtils", "defect 42 resolved", "[LANG-1234] Handle nulls",
                        "Fix typo and fix NPE in StrBuilder"]:
            with self.subTest(message=message):
                self.assertTrue(szz.is_fix(message, ISSUE))

    def test_false_positives_are_filtered(self) -> None:
        for message in ["Fix typo", "fix formatting", "Fix Javadoc", "Fix the javadoc links",
                        "fix whitespace", "Add prefix support", "debug output", "Fixing tests",
                        "Prefixed names", "Update dependencies", "Fix some typos"]:
            with self.subTest(message=message):
                self.assertFalse(szz.is_fix(message, ISSUE))

    def test_issue_ids_only_when_a_pattern_is_given(self) -> None:
        self.assertFalse(szz.is_fix("[LANG-1234] Handle nulls", None))


class LineTests(unittest.TestCase):
    def test_skipped_lines(self) -> None:
        for text in ["", "   ", "// note", "  /* start", "   * javadoc", "   */", "}", "  {",
                     "});", "import java.util.List;", "package demo;"]:
            with self.subTest(text=text):
                self.assertFalse(szz.is_traceable(text))

    def test_traced_lines(self) -> None:
        for text in ["return x;", "if (a) {", "} else {", "int i = 0; // count", "@Override",
                     "importantCall();"]:
            with self.subTest(text=text):
                self.assertTrue(szz.is_traceable(text))

    def test_main_source(self) -> None:
        self.assertTrue(szz.is_main_source("src/main/java/a/B.java"))
        self.assertFalse(szz.is_main_source("src/test/java/a/BTest.java"))
        self.assertFalse(szz.is_main_source("src/main/resources/a.properties"))

    def test_deleted_lines(self) -> None:
        diff = ("diff --git a/F.java b/F.java\n--- a/F.java\n+++ b/F.java\n"
                "@@ -3 +3 @@\n-old three\n+new three\n"
                "@@ -10,2 +9,0 @@\n-ten\n-eleven\n"
                "@@ -20,0 +18 @@\n+added\n")
        self.assertEqual(szz.deleted_lines(diff), [(2, "old three"), (9, "ten"), (10, "eleven")])

    def test_deleted_lines_starting_with_minus_minus(self) -> None:
        diff = ("diff --git a/F.java b/F.java\n--- a/F.java\n+++ b/F.java\n"
                "@@ -5,3 +4,0 @@\n---i;\n-x = 1;\n-y = 2;\n"
                "diff --git a/G.java b/G.java\n--- a/G.java\n+++ b/G.java\n"
                "@@ -1 +0,0 @@\n-g;\n")
        self.assertEqual(szz.deleted_lines(diff),
                         [(4, "--i;"), (5, "x = 1;"), (6, "y = 2;"), (0, "g;")])

    def test_change_kind(self) -> None:
        renamed = frozenset({("count", "total")})
        cases = [("a = b;", "a = b;", False, frozenset(), "same"),
                 ("if (x>1)", "if ( x > 1 )", False, frozenset(), "whitespace"),
                 ("int count = size;", "int total = size;", False, renamed, "rename"),
                 # the same swap is a real edit when the file doesn't make it elsewhere
                 ("int count = size;", "int total = size;", False, frozenset(), "modified"),
                 ("return x > 1;", "return x >= 1;", False, frozenset(), "modified"),
                 ("int a = 1;", "long a = 1;", False, frozenset(), "modified"),
                 ("void f(String s) {", "void f(final String s) {", False, frozenset(), "final"),
                 ("foo(a, b);", "foo(a,", True, frozenset(), "split")]
        for old, new, split, renames, kind in cases:
            with self.subTest(old=old, new=new, renames=renames):
                self.assertEqual(szz.change_kind(old, new, split, renames), kind)

    def test_a_method_swap_is_never_a_rename(self) -> None:
        old = ["return Math.min(a, b);", "int c = Math.min(d, e);"]
        new = ["return Math.max(a, b);", "int c = Math.max(d, e);"]
        renames = szz.consistent_renames(old, new, [0, 1])
        self.assertEqual(renames, frozenset())
        self.assertEqual(szz.change_kind(old[0], new[0], renames=frozenset({("min", "max")})),
                         "modified")

    def test_consistent_renames(self) -> None:
        old = ["int count = 0;", "count++;", "return count + limit;", "a = lo;", "b = lo;",
               "c = lo;"]
        new = ["int total = 0;", "total++;", "return total + limit;", "a = hi;", "b = low;",
               "c = lo;"]
        # count -> total on three lines: a rename. lo -> hi once and lo -> low
        # once: inconsistent, so neither counts.
        self.assertEqual(szz.consistent_renames(old, new, [0, 1, 2, 3, 4, 5]),
                         frozenset({("count", "total")}))
        self.assertEqual(szz.consistent_renames(old[:1], new[:1], [0]), frozenset())

    def test_swapped_arguments_and_partial_swaps_are_not_renames(self) -> None:
        # Reversing argument order on two lines: lo -> hi and hi -> lo.
        old = ["return Math.max(lo, hi);", "check(lo, hi);"]
        new = ["return Math.max(hi, lo);", "check(hi, lo);"]
        self.assertEqual(szz.consistent_renames(old, new, [0, 1]), frozenset())
        # start -> end on two lines, but start is still used next to them.
        old = ["a = start;", "b = start;", "c = start;"]
        new = ["a = end;", "b = end;", "c = start;"]
        self.assertEqual(szz.consistent_renames(old, new, [0, 1, 2]), frozenset())

    def test_a_parameter_rename_where_other_methods_keep_the_old_name(self) -> None:
        other = ["    void show(Object object) {", "        print(object);", "    }"]
        filler = [f"    int f{i}() {{ return {i}; }}" for i in range(10)]
        before = ["    void add(Object object) {", "        list.add(object);",
                  "        count(object);", "    }"]
        after = ["    void add(Object obj) {", "        list.add(obj);", "        count(obj);",
                 "    }"]
        old, new = other + filler + before, other + filler + after
        renames = szz.consistent_renames(old, new, list(range(len(new))))
        self.assertEqual(renames, frozenset({("object", "obj")}))   # show() still has object
        self.assertEqual(szz.change_kind(before[1], after[1], renames=renames), "rename")

    def test_swapped_compare_arguments_are_not_a_rename(self) -> None:
        old = ["int c = compare(a, b);", "return compare(a, b) > 0;"]
        new = ["int c = compare(b, a);", "return compare(b, a) > 0;"]
        renames = szz.consistent_renames(old, new, [0, 1])
        self.assertEqual(renames, frozenset())
        self.assertEqual(szz.change_kind(old[0], new[0], renames=renames), "modified")

    def test_a_type_change_is_not_a_rename(self) -> None:
        old = ["private final Object value;", "final Object first = token.getValue();"]
        new = ["private final String value;", "final String first = token.getValue();"]
        self.assertIsNone(szz.swapped_identifiers(old[0], new[0]))
        renames = szz.consistent_renames(old, new, [0, 1])
        self.assertEqual(renames, frozenset())
        self.assertEqual(szz.change_kind(old[0], new[0], renames=renames), "modified")
        # A constant (all caps) is not a type name, so renaming one still counts.
        self.assertEqual(szz.swapped_identifiers("x = MAX;", "x = LIMIT;"), [("MAX", "LIMIT")])


@unittest.skipUnless(shutil.which("git"), "needs git")
class CacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        repo = GitRepo(Path(self.tmp.name) / "repo")
        first = repo.commit("Add Calc", {PATH: calc("")})
        second = repo.commit("Add a check", {PATH: calc("        if (x > 1) {\n")})
        self.repo = szz.Repo(repo.root)
        self.blobs = (self.repo.blob_id(first, PATH) or "", self.repo.blob_id(second, PATH) or "")
        self.cache = Path(self.tmp.name) / "cache"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def map_once(self) -> tuple[szz.LineMap, szz.Tracker]:
        tracker = szz.Tracker(self.repo, self.cache, 1000)
        try:
            return tracker.line_map(*self.blobs), tracker
        finally:
            tracker.close()

    def test_the_backend_is_part_of_the_cache_key(self) -> None:
        a = szz.Tracker(self.repo, self.cache, 1000, backend="difflib")
        b = szz.Tracker(self.repo, self.cache, 1000, backend="gnu")
        a.close()
        b.close()
        self.assertNotEqual(a.cache_dir, b.cache_dir)
        self.assertTrue(str(a.cache_dir).endswith("-difflib"))

    def test_a_damaged_entry_is_recomputed(self) -> None:
        good, first = self.map_once()
        self.assertEqual(first.calls, 1)
        [entry] = list(self.cache.rglob("*.json.gz"))
        entry.write_bytes(b"\x1f\x8b truncated")      # what a killed write could leave
        again, second = self.map_once()
        self.assertEqual((second.calls, second.hits), (1, 0))
        self.assertEqual(list(again.old_of), list(good.old_of))
        _, third = self.map_once()
        self.assertEqual((third.calls, third.hits), (0, 1))   # rewritten and readable
        self.assertEqual([p.name for p in self.cache.rglob(".tmp-*")], [])

    def test_git_numbered_matches_git_line_numbers(self) -> None:
        self.assertEqual(szz.git_numbered(b"a\rb\nc\r\nd\r"), b"a b\nc\r\nd\r")


if __name__ == "__main__":
    unittest.main()
