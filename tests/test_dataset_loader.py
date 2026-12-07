"""Tests for dataset_loader.py (Phase 2, P1)."""

import ast
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from dataset_loader import (  # noqa: E402
    DatasetError,
    Location,
    TestCase as LoadedTest,  # aliased so unittest doesn't mistake it for a test class
    Version,
    evaluation_pairs,
    load_dataset,
    load_test,
)

PROVIDED = REPO_ROOT / "dataset" / "provided"
NEW = REPO_ROOT / "dataset" / "new"
DATA = REPO_ROOT / "tests" / "data"


class RefreshLocalTests(unittest.TestCase):
    def setUp(self):
        self.test = load_test(PROVIDED / "RefreshLocal.xml")

    def test_header_and_versions(self):
        self.assertEqual(self.test.name, "TEST10")
        self.assertEqual(self.test.file, "RefreshLocal.java")
        self.assertEqual(self.test.stem, "RefreshLocal")
        self.assertEqual([v.number for v in self.test.versions], [1, 2])
        self.assertEqual([len(v.locations) for v in self.test.versions], [6, 6])
        self.assertTrue(all(v.checked for v in self.test.versions))

    def test_alts_land_in_alts(self):
        v2 = {loc.orig: loc for loc in self.test.versions[1].locations}
        self.assertEqual((v2[92].new, v2[92].alts), (64, [65]))
        self.assertEqual((v2[94].new, v2[94].alts), (67, [68]))
        others = [loc for orig, loc in v2.items() if orig not in (92, 94)]
        self.assertTrue(all(loc.alts == [] for loc in others))

    def test_evaluation_pair_is_exactly_the_listed_lines(self):
        (pair,) = list(evaluation_pairs(self.test))
        self.assertEqual(pair.version, 2)
        self.assertEqual(pair.old_path, PROVIDED / "RefreshLocal_1.java")
        self.assertEqual(pair.new_path, PROVIDED / "RefreshLocal_2.java")
        # Only the 6 tracked lines: no gap filling, no identity defaults.
        # 0-indexed: XML ORIG 90 -> 62 is 89 -> {61}.
        self.assertEqual(
            pair.expected,
            {89: {61}, 90: {62}, 91: {63, 64}, 92: {65}, 93: {66, 67}, 94: {68}},
        )


class DeletionTests(unittest.TestCase):
    def test_new_minus_one_is_a_deleted_location(self):
        test = load_test(PROVIDED / "asdf.xml")
        v2 = {loc.orig: loc for loc in test.versions[1].locations}
        self.assertIsNone(v2[7].new)
        self.assertEqual(v2[7].alts, [])

    def test_deleted_line_has_empty_expected_set(self):
        (pair,) = list(evaluation_pairs(load_test(PROVIDED / "asdf.xml")))
        self.assertEqual(pair.expected[6], set())  # XML ORIG 7, NEW -1
        self.assertEqual(pair.expected[0], {0})  # XML ORIG 1, NEW 1

    def test_xml_comments_are_ignored(self):
        # asdf.xml comments out ORIG=11 in version 1; it must not be loaded.
        test = load_test(PROVIDED / "asdf.xml")
        self.assertNotIn(11, [loc.orig for loc in test.versions[0].locations])


class MultiVersionTests(unittest.TestCase):
    def test_basetypes_yields_six_pairs_from_version_one(self):
        test = load_test(PROVIDED / "BaseTypes.xml")
        self.assertEqual(len(test.versions), 7)
        pairs = list(evaluation_pairs(test))
        self.assertEqual([p.version for p in pairs], [2, 3, 4, 5, 6, 7])
        for pair in pairs:
            with self.subTest(version=pair.version):
                self.assertEqual(pair.old_path, PROVIDED / "BaseTypes_1.java")
                self.assertEqual(pair.new_path, PROVIDED / f"BaseTypes_{pair.version}.java")
        self.assertEqual(pairs[1].expected[3], {8})  # version 3: XML ORIG 4 -> 9

    def test_sources_cover_every_version(self):
        test = load_test(PROVIDED / "BaseTypes.xml")
        self.assertEqual(sorted(test.sources), [1, 2, 3, 4, 5, 6, 7])


class VersionOneTests(unittest.TestCase):
    def test_fontdata_version_one_is_not_normalised(self):
        test = load_test(PROVIDED / "FontData.xml")
        v1 = test.versions[0]
        self.assertEqual(v1.number, 1)
        by_orig = {loc.orig: loc.new for loc in v1.locations}
        self.assertEqual(by_orig[104], 103)
        self.assertNotIn(103, by_orig)  # the gap at ORIG 103 stays a gap

    def test_savemanager_version_one_keeps_both_217_entries(self):
        test = load_test(PROVIDED / "SaveManager.xml")
        v1 = [(loc.orig, loc.new) for loc in test.versions[0].locations]
        self.assertIn((217, 217), v1)
        self.assertIn((217, 218), v1)
        (pair,) = list(evaluation_pairs(test))  # version 1 is never paired
        self.assertEqual(pair.expected[215], set())  # XML ORIG 216, NEW -1
        self.assertEqual(pair.expected[217], {162})  # XML ORIG 218, NEW 163

    def test_checked_is_carried_through(self):
        self.assertEqual(
            [v.checked for v in load_test(PROVIDED / "DoubleCache.xml").versions],
            [False, False],
        )


class PairIdentityTests(unittest.TestCase):
    def test_refreshlocal_pair_carries_stem_and_name(self):
        (pair,) = list(evaluation_pairs(load_test(PROVIDED / "RefreshLocal.xml")))
        self.assertEqual((pair.stem, pair.name), ("RefreshLocal", "TEST10"))

    def test_every_pair_carries_its_own_tests_identity(self):
        for test in load_dataset(REPO_ROOT / "dataset"):
            for pair in evaluation_pairs(test):
                with self.subTest(stem=test.stem, version=pair.version):
                    self.assertEqual((pair.stem, pair.name), (test.stem, test.name))
                    self.assertTrue(pair.stem and pair.name)


class IndexingTests(unittest.TestCase):
    def test_expected_is_zero_indexed_but_location_mirrors_xml(self):
        test = load_test(NEW / "rename01.xml")
        (pair,) = list(evaluation_pairs(test))
        self.assertEqual(pair.expected[0], {0})
        loc = next(l for l in test.versions[1].locations if l.orig == 1)
        self.assertEqual((loc.orig, loc.new), (1, 1))


class StemTests(unittest.TestCase):
    def test_gc_and_gc2_resolve_to_their_own_files(self):
        gc = load_test(PROVIDED / "GC.xml")
        gc2 = load_test(PROVIDED / "GC2.xml")
        self.assertEqual((gc.stem, gc2.stem), ("GC", "GC2"))
        self.assertEqual(gc.sources, {1: PROVIDED / "GC_1.java", 2: PROVIDED / "GC_2.java"})
        self.assertEqual(gc2.sources, {1: PROVIDED / "GC2_1.java", 2: PROVIDED / "GC2_2.java"})


class WholeDatasetTests(unittest.TestCase):
    def test_every_test_loads(self):
        for root, count in ((NEW, 25), (PROVIDED, 23)):
            with self.subTest(tree=root.name):
                tests = load_dataset(root)
                self.assertEqual(len(tests), count)
                for test in tests:
                    pairs = list(evaluation_pairs(test))
                    self.assertGreaterEqual(len(pairs), 1, test.stem)
                    for path in test.sources.values():
                        self.assertTrue(path.is_file(), path)

    def test_load_dataset_is_sorted(self):
        stems = [t.stem for t in load_dataset(NEW)]
        self.assertEqual(stems, sorted(stems))
        self.assertEqual(stems[0], "datastruct01")

    def test_load_dataset_recurses(self):
        self.assertEqual(len(load_dataset(REPO_ROOT / "dataset")), 48)


class ErrorTests(unittest.TestCase):
    def assert_raises_naming(self, filename, func, *args):
        with self.assertRaises(DatasetError) as ctx:
            func(*args)
        self.assertIn(filename, str(ctx.exception))
        return str(ctx.exception)

    def test_malformed_xml(self):
        self.assert_raises_naming("loader_malformed.xml", load_test, DATA / "loader_malformed.xml")

    def test_missing_java_version(self):
        message = self.assert_raises_naming(
            "loader_missing.xml", load_test, DATA / "loader_missing.xml"
        )
        self.assertIn("loader_missing_2.java", message)

    def test_version_without_locations(self):
        message = self.assert_raises_naming(
            "loader_noloc.xml", load_test, DATA / "loader_noloc.xml"
        )
        self.assertIn("no <LOCATION>", message)

    def test_missing_xml_file(self):
        self.assert_raises_naming("nope.xml", load_test, DATA / "nope.xml")

    def test_load_dataset_rejects_missing_root(self):
        self.assert_raises_naming("no_such_dir", load_dataset, DATA / "no_such_dir")

    def _in_memory(self, locations):
        return LoadedTest(
            name="t",
            file="t.java",
            stem="t",
            xml_path=Path("t.xml"),
            sources={1: Path("t_1.java"), 2: Path("t_2.java")},
            versions=[
                Version(1, True, [Location(1, 1, [])]),
                Version(2, True, locations),
            ],
        )

    def test_duplicate_orig_in_scored_version_refused(self):
        test = self._in_memory([Location(1, 1, []), Location(1, 2, [])])
        self.assert_raises_naming("t.xml", list, evaluation_pairs(test))

    def test_alt_on_deleted_line_refused(self):
        test = self._in_memory([Location(1, None, [3])])
        self.assert_raises_naming("t.xml", list, evaluation_pairs(test))


class DumbLoaderTests(unittest.TestCase):
    def test_does_not_import_lhdiff_modules(self):
        source = (REPO_ROOT / "dataset_loader.py").read_text(encoding="utf-8")
        imported = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        forbidden = {"preprocess", "similarity", "simhash", "resolve", "split", "lhdiff"}
        self.assertEqual(imported & forbidden, set())


if __name__ == "__main__":
    unittest.main()
