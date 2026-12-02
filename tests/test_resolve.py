"""P4 policy tests with stub scores, plus real P1-P4 integration tests."""

from __future__ import annotations

import copy
import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from preprocess import (  # noqa: E402
    DiffResult, FileVersion, detect_unchanged, normalize, preprocess,
)
from resolve import resolve  # noqa: E402
from similarity import combined_similarity  # noqa: E402
from simhash import candidate_sets  # noqa: E402


def version(lines):
    return FileVersion("fixture", list(lines), [normalize(line) for line in lines])


def unmatched(old_count=3, new_count=3):
    return DiffResult(
        version([f"old {i}" for i in range(old_count)]),
        version([f"new {i}" for i in range(new_count)]),
        left_list=list(range(old_count)), right_list=list(range(new_count)),
    )


class ResolveTests(unittest.TestCase):
    def run_scored(self, result, candidates, scores, threshold=0.8):
        def score(old, new, old_context, new_context):
            return scores[int(old.split()[-1]), int(new.split()[-1])]

        with patch("resolve.combined_similarity", side_effect=score) as scorer:
            mapping = resolve(result, candidates, threshold)
        return mapping, scorer

    def test_single_match_uses_zero_and_singleton_list(self):
        mapping, _ = self.run_scored(unmatched(), {0: [0]}, {(0, 0): 0.9})
        self.assertEqual(mapping, {0: [0]})

    def test_multiple_independent_matches(self):
        mapping, _ = self.run_scored(
            unmatched(), {0: [1], 2: [0]}, {(0, 1): 0.9, (2, 0): 0.95},
        )
        self.assertEqual(mapping, {0: [1], 2: [0]})

    def test_best_score_wins_regardless_of_p3_order(self):
        for targets in ([0, 1, 2], [2, 1, 0]):
            with self.subTest(targets=targets):
                mapping, _ = self.run_scored(
                    unmatched(), {0: targets},
                    {(0, 0): 0.85, (0, 1): 0.99, (0, 2): 0.9},
                )
                self.assertEqual(mapping, {0: [1]})

    def test_conflict_uses_available_fallback(self):
        mapping, _ = self.run_scored(
            unmatched(6, 11), {4: [9, 8], 5: [8, 10]},
            {(4, 8): 0.95, (4, 9): 0.82, (5, 8): 0.91, (5, 10): 0.87},
        )
        self.assertEqual(mapping, {4: [8], 5: [10]})

    def test_conflict_without_fallback_leaves_loser_unmatched(self):
        mapping, _ = self.run_scored(
            unmatched(), {0: [0], 1: [0]}, {(0, 0): 0.9, (1, 0): 0.95},
        )
        self.assertEqual(mapping, {1: [0]})

    def test_strict_threshold_rejects_equality_and_lower_scores(self):
        mapping, _ = self.run_scored(
            unmatched(), {0: [0, 1, 2]},
            {(0, 0): 0.79, (0, 1): 0.8, (0, 2): 0.800001},
        )
        self.assertEqual(mapping, {0: [2]})

    def test_ties_use_old_then_new_index_independent_of_input_order(self):
        scores = {(i, j): 0.9 for i in (0, 1) for j in (0, 1)}
        for candidates in ({1: [1, 0], 0: [1, 0]}, {0: [0, 1], 1: [0, 1]}):
            with self.subTest(candidates=candidates):
                mapping, _ = self.run_scored(unmatched(), candidates, scores)
                self.assertEqual(mapping, {0: [0], 1: [1]})
                self.assertEqual(list(mapping), [0, 1])

    def test_empty_candidates_and_all_rejected(self):
        for candidates, scores in (({}, {}), ({0: []}, {}), ({0: [0]}, {(0, 0): 0.1})):
            with self.subTest(candidates=candidates):
                mapping, _ = self.run_scored(unmatched(), candidates, scores)
                self.assertEqual(mapping, {})

    def test_duplicate_pairs_scored_once(self):
        mapping, scorer = self.run_scored(
            unmatched(), {0: [0, 0, 0]}, {(0, 0): 0.9},
        )
        self.assertEqual(mapping, {0: [0]})
        scorer.assert_called_once()

    def test_existing_mapping_blocks_both_endpoints_even_in_stale_lists(self):
        result = unmatched()
        result.mapping = {0: [0, 1]}
        mapping, scorer = self.run_scored(
            result, {0: [2], 1: [0, 1, 2]}, {(1, 2): 0.9},
        )
        self.assertEqual(mapping, {0: [0, 1], 1: [2]})
        scorer.assert_called_once()

    def test_only_unmatched_endpoints_are_scored(self):
        result = unmatched()
        result.left_list = [0]
        result.right_list = [1]
        mapping, scorer = self.run_scored(
            result, {0: [-1, 0, 1, 9], 1: [1], 9: [1]}, {(0, 1): 0.9},
        )
        self.assertEqual(mapping, {0: [1]})
        scorer.assert_called_once()

    def test_inputs_and_returned_lists_are_independent(self):
        result = unmatched()
        result.mapping = {0: [0]}
        candidates = {1: [1, 1]}
        original_result = copy.deepcopy(result)
        original_candidates = copy.deepcopy(candidates)
        mapping, _ = self.run_scored(result, candidates, {(1, 1): 0.9})
        self.assertEqual(result, original_result)
        self.assertEqual(candidates, original_candidates)
        mapping[0].append(2)
        self.assertEqual(result, original_result)

    def test_existing_mapping_copied_when_no_candidates(self):
        result = unmatched()
        result.mapping = {0: [0]}
        mapping = resolve(result, {}, 0.8)
        self.assertEqual(mapping, result.mapping)
        self.assertIsNot(mapping, result.mapping)
        self.assertIsNot(mapping[0], result.mapping[0])

    def test_threshold_is_required(self):
        with self.assertRaises(TypeError):
            resolve(unmatched(), {})

    def test_invalid_thresholds(self):
        for threshold in (-0.1, 1.1, float("nan"), float("inf"), -float("inf")):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                resolve(unmatched(), {}, threshold)

    def test_threshold_range_endpoints(self):
        for threshold, score, expected in ((0, 0, {}), (0, 0.1, {0: [0]}), (1, 1, {})):
            with self.subTest(threshold=threshold, score=score):
                mapping, _ = self.run_scored(unmatched(), {0: [0]}, {(0, 0): score}, threshold)
                self.assertEqual(mapping, expected)


class IntegrationTests(unittest.TestCase):
    def test_real_p2_scoring_and_p1_context_arguments(self):
        result = detect_unchanged(
            version(["anchor", " VALUE = 1; ", "tail"]),
            version(["anchor", "value = 2;", "tail"]), backend="difflib",
        )
        candidates = candidate_sets(result)
        with patch("resolve.combined_similarity", wraps=combined_similarity) as scorer:
            mapping = resolve(result, candidates, 0.8)
        self.assertEqual(mapping, {0: [0], 1: [1], 2: [2]})
        scorer.assert_called_once_with("value = 1;", "value = 2;", "anchor tail", "anchor tail")
        self.assertEqual(result.mapping, {0: [0], 2: [2]})

    def test_slide24_p1_through_p4(self):
        data = os.path.join(REPO_ROOT, "tests", "data")
        result = preprocess(os.path.join(data, "slide24_old.java"),
                            os.path.join(data, "slide24_new.java"), backend="difflib")
        before = copy.deepcopy(result)
        candidates = candidate_sets(result)
        mapping = resolve(result, candidates, 0.45)  # Explicit test value, not a default.
        for old, new in ((2, 3), (4, 5), (5, 6)):
            self.assertEqual(mapping[old], [new])
        for old, targets in result.mapping.items():
            self.assertEqual(mapping[old], targets)
        used_new = [new for targets in mapping.values() for new in targets]
        self.assertEqual(len(used_new), len(set(used_new)))
        for old in mapping.keys() - result.mapping.keys():
            self.assertIn(mapping[old][0], candidates[old])
        # P5 receives the merged mapping and derives the remaining endpoints.
        remaining_old = [i for i in result.left_list if i not in mapping]
        remaining_new = [j for j in result.right_list if j not in used_new]
        self.assertTrue(remaining_old)
        self.assertTrue(remaining_new)
        self.assertEqual(result, before)

    def test_empty_files(self):
        result = detect_unchanged(version([]), version([]), backend="difflib")
        self.assertEqual(resolve(result, candidate_sets(result), 0.8), {})

    def test_blank_lines_keep_p2_semantics(self):
        result = DiffResult(version([""]), version([""]), left_list=[0], right_list=[0])
        self.assertEqual(resolve(result, candidate_sets(result), 0.8), {0: [0]})
        self.assertEqual(resolve(result, candidate_sets(result), 1.0), {})


if __name__ == "__main__":
    unittest.main()
