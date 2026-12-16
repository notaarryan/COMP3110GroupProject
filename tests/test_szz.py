"""Tests for szz.py: fix detection, line filtering, and tracing on tiny git repos."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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
        self.assertEqual(row.trace.bic, introduced)         # LHDiff goes through it
        self.assertEqual(row.trace.status, "introduced")
        self.assertEqual(row.blame_kind, "whitespace")
        self.assertEqual(row.last_edit, introduced)
        self.assertEqual(szz.line_record(row)["lhdiff_steps"], 2)

    def test_a_modified_line_is_traced_to_its_origin_and_last_edit(self) -> None:
        created = self.repo.commit("Add Calc", {PATH: calc("        if (x > limit) {\n")})
        changed = self.repo.commit("Change the bound",
                                   {PATH: calc("        if (x > limit + 1) {\n")})
        self.repo.commit("Fix bug in clamp", {PATH: calc("        if (x >= limit) {\n")})

        [row] = self.analyse()
        self.assertEqual(row.blame.commit, changed)
        self.assertEqual(row.trace.bic, created)            # the line's origin
        self.assertEqual(row.last_edit, changed)            # its last real change
        self.assertEqual(row.blame_kind, "modified")

    def test_follows_a_file_rename(self) -> None:
        old = "src/main/java/demo/Old.java"
        created = self.repo.commit("Add Calc", {old: calc("        if (x > limit + 1) {\n")})
        self.repo.git("mv", old, PATH)
        self.repo.commit("Move Calc", {})
        self.repo.commit("Fix bug in clamp", {PATH: calc("        if (x > limit) {\n")})

        [row] = self.analyse()
        self.assertEqual(row.trace.bic, created)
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

    def test_max_fixes(self) -> None:
        self.repo.commit("Add Calc", {PATH: calc("        if (x > 1) {\n")})
        for bound in range(2, 5):
            self.repo.commit(f"Fix bound {bound}", {PATH: calc(f"        if (x > {bound}) {{\n")})
        repo = szz.Repo(self.repo.root)
        self.assertEqual(len(list(szz.find_fixes(repo, "HEAD", ISSUE, max_fixes=2))), 2)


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

    def test_change_kind(self) -> None:
        cases = [("a = b;", "a = b;", False, "same"),
                 ("if (x>1)", "if ( x > 1 )", False, "whitespace"),
                 ("int count = size;", "int total = size;", False, "rename"),
                 ("return x > 1;", "return x >= 1;", False, "modified"),
                 ("int a = 1;", "long a = 1;", False, "modified"),   # keywords aren't renames
                 ("void f(String s) {", "void f(final String s) {", False, "final"),
                 ("foo(a, b);", "foo(a,", True, "split")]
        for old, new, split, kind in cases:
            with self.subTest(old=old, new=new):
                self.assertEqual(szz.change_kind(old, new, split), kind)


if __name__ == "__main__":
    unittest.main()
