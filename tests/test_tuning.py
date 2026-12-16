"""Check evaluation equivalence, isolated settings, and selection policy."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

import similarity
import simhash
import split
from tuning_eval import Evaluator, Settings, parameters
from lhdiff import run
from scorer import score_mapping
from tune import BASELINE, select


class SelectionTests(unittest.TestCase):
    def test_small_gain_keeps_defaults(self):
        alternative = Settings(threshold=0.6)
        chosen, _, _ = select([(BASELINE, {'correct': 850, 'accuracy': 85.0}),
                               (alternative, {'correct': 859, 'accuracy': 85.9})])
        self.assertEqual(chosen, BASELINE)

    def test_one_percentage_point_gain_is_accepted(self):
        alternative = Settings(threshold=0.6)
        chosen, _, _ = select([(BASELINE, {'correct': 850, 'accuracy': 85.0}),
                               (alternative, {'correct': 860, 'accuracy': 86.0})])
        self.assertEqual(chosen, alternative)

    def test_tie_prefers_defaults(self):
        chosen, candidate, _ = select([
            (Settings(k=30), {'correct': 90, 'accuracy': 90.0}),
            (BASELINE, {'correct': 90, 'accuracy': 90.0})])
        self.assertEqual(candidate, BASELINE)
        self.assertEqual(chosen, BASELINE)


class EvaluationTests(unittest.TestCase):
    def test_invalid_settings(self):
        for kwargs in ({'threshold': float('nan')}, {'split_cutoff': 0},
                       {'split_cutoff': 1.01}, {'content_weight': -0.1},
                       {'k': 0}, {'k': True}, {'k': 1.5}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Settings(**kwargs)

    def test_weights_are_consistent_and_restored_on_error(self):
        before = (similarity.CONTENT_WEIGHT, similarity.CONTEXT_WEIGHT,
                  simhash.CONTENT_WEIGHT, simhash.CONTEXT_WEIGHT, split.SPLIT_THRESHOLD)
        with self.assertRaises(RuntimeError):
            with parameters(Settings(content_weight=0.8, split_cutoff=0.9)):
                self.assertEqual(similarity.CONTENT_WEIGHT, simhash.CONTENT_WEIGHT)
                self.assertEqual(similarity.CONTEXT_WEIGHT, simhash.CONTEXT_WEIGHT)
                self.assertEqual(similarity.CONTENT_WEIGHT, 0.8)
                self.assertEqual(similarity.CONTEXT_WEIGHT, 0.2)
                self.assertEqual(split.SPLIT_THRESHOLD, 0.9)
                raise RuntimeError('deliberate test failure')
        self.assertEqual(before, (similarity.CONTENT_WEIGHT, similarity.CONTEXT_WEIGHT,
                                 simhash.CONTENT_WEIGHT, simhash.CONTEXT_WEIGHT,
                                 split.SPLIT_THRESHOLD))

    def test_cached_uncached_and_production_baseline_agree(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = 'anchor\nint value = 1;\ncall(first, second);\nreturn value;\n}\n'
            new = 'anchor\nint value = 2;\ncall(first,\nsecond);\nreturn value;\n}\n'
            (root / 'sample_1.java').write_text(old)
            (root / 'sample_2.java').write_text(new)
            locations = ''.join(f'<LOCATION ORIG="{i}" NEW="{j}" />'
                                for i, j in [(1, 1), (2, 2), (4, 5), (5, 6)])
            locations += '<LOCATION ORIG="3" NEW="3"><ALT NEW="4" /></LOCATION>'
            (root / 'sample.xml').write_text(
                '<TEST NAME="sample" FILE="sample.java">'
                '<VERSION NUMBER="2" CHECKED="TRUE">' + locations + '</VERSION></TEST>')
            cached = Evaluator(max_k=30)
            uncached = Evaluator(cache=False)
            settings = [BASELINE, Settings(0.7, 0.95, 1, 0.8),
                        Settings(0.3, 0.7, 3, 0.4), BASELINE]
            for configuration in settings:
                with self.subTest(configuration=configuration):
                    self.assertEqual(cached.evaluate(root, configuration),
                                     uncached.evaluate(root, configuration))
            pair = cached.prepare(root)[0][1]
            prediction = run(str(pair.old_path), str(pair.new_path), backend='difflib')
            score = score_mapping(pair.expected, prediction)
            self.assertEqual(cached.evaluate(root, Settings())[-1]['correct'], score.correct)
            self.assertEqual(cached.evaluate(root, Settings())[-1]['total'], score.total)


if __name__ == '__main__':
    unittest.main()
