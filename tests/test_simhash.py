"""Tests for simhash.py (LHDiff stage 3, P3). Standard library unittest only."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from preprocess import gnu_diff_available, normalize, preprocess  # noqa: E402
from simhash import (  # noqa: E402
    BITS,
    LineFingerprint,
    candidate_sets,
    char_ngrams,
    combined_hash_similarity,
    fingerprint,
    generate_candidates,
    hamming,
    hash_similarity,
    scored_candidates,
    simhash,
    word_tokens,
)

DATA = os.path.join(REPO_ROOT, "tests", "data")
BACKENDS = ["difflib"] + (["gnu"] if gnu_diff_available() else [])

# Slide 24 ground truth, 0-indexed old -> new (worked out by hand).
SLIDE24_TRUTH = {0: 0, 1: 2, 2: 3, 3: 4, 4: 5, 5: 6, 6: 7, 7: 8}


def data(name: str) -> str:
    return os.path.join(DATA, name)


def content_print(line: str) -> int:
    return simhash(char_ngrams(normalize(line)))


class TokenizerTests(unittest.TestCase):
    def test_char_ngrams(self):
        self.assertEqual(char_ngrams("abcd"), ["abc", "bcd"])
        self.assertEqual(char_ngrams("ab"), ["ab"])
        self.assertEqual(char_ngrams(""), [])

    def test_word_tokens_split_on_non_alphanumeric(self):
        self.assertEqual(word_tokens("lr.readLine()){"), ["lr", "readline"])
        self.assertEqual(word_tokens("} ;"), [])
        self.assertEqual(word_tokens("my_var"), ["my", "var"])

    def test_word_tokens_keep_non_ascii(self):
        self.assertEqual(word_tokens("café = Größe; // 变量"), ["café", "grösse", "变量"])


class SimHashTests(unittest.TestCase):
    def test_identical_strings_have_distance_zero(self):
        line = "LineReader r = new LineReader(fr);"
        self.assertEqual(hamming(content_print(line), content_print(line)), 0)

    def test_stable_across_processes(self):
        # Built-in hash() is salted per process; ours must not be.
        line = "while(line = lr.readline()){"
        code = (f"import sys; sys.path.insert(0, {REPO_ROOT!r});"
                f"from simhash import simhash, char_ngrams;"
                f"print(simhash(char_ngrams({line!r})))")
        outputs = set()
        for seed in ("1", "2", "random"):
            env = dict(os.environ, PYTHONHASHSEED=seed)
            run = subprocess.run([sys.executable, "-c", code], env=env,
                                 capture_output=True, text=True, check=True)
            outputs.add(run.stdout.strip())
        self.assertEqual(outputs, {str(simhash(char_ngrams(line)))})

    def test_matches_reference_implementation(self):
        # An independent, deliberately naive SimHash, written straight from
        # the definition, to pin the exact fingerprint values.
        def reference(tokens, bits):
            counts = {}
            for token in tokens:
                counts[token] = counts.get(token, 0) + 1
            totals = [0] * bits
            for token, weight in counts.items():
                digest = hashlib.blake2b(token.encode("utf-8"),
                                         digest_size=(bits + 7) // 8).digest()
                bit_string = "".join(f"{byte:08b}" for byte in digest)[:bits]  # top `bits` bits
                for position, char in enumerate(reversed(bit_string)):  # position 0 = lowest bit
                    totals[position] += weight if char == "1" else -weight
            return sum(1 << position for position, total in enumerate(totals) if total > 0)

        samples = [["abc"], ["abc", "abc", "xyz"], char_ngrams("filereader fr = new filereader(path);"),
                   word_tokens("int größe = 变量;")]
        for tokens in samples:
            for bits in (64, 12, 8, 1):
                with self.subTest(tokens=tokens[:3], bits=bits):
                    self.assertEqual(simhash(tokens, bits=bits), reference(tokens, bits))

    def test_popcount_fallback_agrees_with_native(self):
        # The fallback only runs on Python < 3.10, so test it directly here.
        from simhash import _popcount_fallback
        for value in (0, 1, 0b1011, (1 << 64) - 1, 0xDEADBEEFCAFEBABE):
            self.assertEqual(_popcount_fallback(value), bin(value).count("1"))
            self.assertEqual(_popcount_fallback(value), sum((value >> i) & 1 for i in range(64)))

    def test_odd_bit_widths_fit(self):
        for bits in (1, 7, 12, 63):
            with self.subTest(bits=bits):
                value = simhash(char_ngrams("system.out.println(line);"), bits=bits)
                self.assertLess(value, 1 << bits)

    def test_lone_surrogate_does_not_crash(self):
        # Strings decoded with errors="surrogateescape" can contain these.
        self.assertIsInstance(simhash(char_ngrams("x\udcff y")), int)

    def test_hamming_is_symmetric_and_in_range(self):
        values = [content_print(line) for line in
                  ("a = b;", "}", "while(x)", "return list;", "变量 = 1;")]
        for a in values:
            for b in values:
                self.assertEqual(hamming(a, b), hamming(b, a))
                self.assertTrue(0 <= hamming(a, b) <= BITS)
                self.assertTrue(0.0 <= hash_similarity(a, b) <= 1.0)

    def test_fingerprint_fits_in_bits(self):
        value = content_print("System.out.println(line);")
        self.assertLess(value, 1 << BITS)
        self.assertLess(simhash(["x", "y", "z"], bits=16), 1 << 16)

    def test_token_order_does_not_matter_but_frequency_does(self):
        self.assertEqual(simhash(["a", "b", "c"]), simhash(["c", "a", "b"]))
        self.assertNotEqual(simhash(["a", "b"]), simhash(["a"] * 5 + ["b"]))

    def test_hamming(self):
        self.assertEqual(hamming(0, 0), 0)
        self.assertEqual(hamming(0b1010, 0b0101), 4)
        self.assertEqual(hamming(0, (1 << 64) - 1), 64)

    def test_renamed_line_closer_than_unrelated(self):
        # Slide 24 sanity check, mirroring the similarity.py one.
        a = content_print("LineReader r = new LineReader(fr);")
        b = content_print("BufferedReader r = new BufferedReader(fr);")
        unrelated = content_print("//Change the reader")
        self.assertLess(hamming(a, b), hamming(a, unrelated))
        self.assertLess(hamming(a, b), hamming(b, unrelated))

    @unittest.expectedFailure
    def test_if_condition_rename_content_only(self):
        # Documented limitation, kept so the report can cite it: on content
        # alone the two `if` lines share only "if " and "f (" out of ~13
        # char 3-grams, which 64-bit SimHash can't tell apart from random
        # (distance 36 vs 33). Context helps, see
        # test_if_condition_rename_with_context.
        a = content_print("if (num1>num2)")
        b = content_print("if (first>second)")
        unrelated = content_print("return list;")
        self.assertLess(hamming(a, b), hamming(a, unrelated))
        self.assertLess(hamming(a, b), hamming(b, unrelated))

    def test_if_condition_rename_with_context(self):
        # With context, the renamed `if` line beats the unrelated
        # `return list;`. It doesn't beat every other changed line here:
        # lines 0 and 3 score higher, so only these two are compared.
        old = ["int max(int num1, int num2) {", "    int result;", "    if (num1>num2)",
               "        result = num1;", "    else", "        result = num2;",
               "    return result;", "}"]
        new = ["int max(int first, int second) {", "    int result;", "    if (first>second)",
               "        result = first;", "    else", "        result = second;",
               "    return list;", "}"]
        norm_old = [normalize(line) for line in old]
        norm_new = [normalize(line) for line in new]
        scores = dict(scored_candidates([2], [2, 6], norm_old, norm_new)[2])
        self.assertGreater(scores[2], scores[6])
        self.assertEqual(generate_candidates([2], [2, 6], norm_old, norm_new), {2: [2, 6]})

    def test_if_condition_rename_with_word_tokens(self):
        f = lambda line: simhash(word_tokens(line))  # noqa: E731
        a, b, unrelated = f("if (num1>num2)"), f("if (first>second)"), f("return list;")
        self.assertLess(hamming(a, b), hamming(a, unrelated))
        self.assertLess(hamming(a, b), hamming(b, unrelated))


class EmptyLineTests(unittest.TestCase):
    def test_tokenless_text_has_no_fingerprint(self):
        self.assertIsNone(fingerprint("", char_ngrams))
        self.assertIsNone(fingerprint("} ; )", word_tokens))

    def test_tokenless_never_counts_as_a_match(self):
        self.assertEqual(hash_similarity(None, None), 0.0)
        self.assertEqual(hash_similarity(None, 0), 0.0)
        self.assertEqual(hash_similarity(0, 0), 1.0)

    def test_blank_left_line_does_not_prefer_blank_right_line(self):
        # A blank line must not score 1.0 on content against another blank.
        norm_old = ["a = 1;", "", "b = 2;"]
        norm_new = ["", "x = 9;"]
        scores = dict(scored_candidates([1], [0, 1], norm_old, norm_new)[1])
        # Content contributes nothing, so only the tuned 0.3 context share is left.
        self.assertLessEqual(scores[0], 0.3)
        self.assertLessEqual(scores[1], 0.3)


class CandidateTests(unittest.TestCase):
    def test_slide24_true_match_in_candidates_and_ranked_first(self):
        for backend in BACKENDS:
            with self.subTest(backend=backend):
                result = preprocess(data("slide24_old.java"), data("slide24_new.java"),
                                    backend=backend)
                candidates = candidate_sets(result)
                self.assertEqual(set(candidates), set(result.left_list))
                checked = 0
                for old_index in result.left_list:
                    truth = SLIDE24_TRUTH[old_index]
                    if truth not in result.right_list:
                        continue  # stage 1 already used the true target (difflib braces)
                    self.assertIn(truth, candidates[old_index])
                    self.assertEqual(candidates[old_index][0], truth)
                    checked += 1
                self.assertGreaterEqual(checked, 3)

    def test_generate_candidates_matches_candidate_sets(self):
        result = preprocess(data("slide24_old.java"), data("slide24_new.java"), backend="difflib")
        self.assertEqual(
            generate_candidates(result.left_list, result.right_list,
                                result.old.normalized, result.new.normalized),
            candidate_sets(result),
        )

    def test_k_limits_and_sorts(self):
        result = preprocess(data("slide24_old.java"), data("slide24_new.java"), backend="difflib")
        scored = scored_candidates(result.left_list, result.right_list,
                                   result.old.normalized, result.new.normalized, k=2)
        for pairs in scored.values():
            self.assertEqual(len(pairs), 2)
            self.assertGreaterEqual(pairs[0][1], pairs[1][1])

    def test_candidate_sets_passes_k_through(self):
        result = preprocess(data("slide24_old.java"), data("slide24_new.java"), backend="difflib")
        for candidates in candidate_sets(result, k=1).values():
            self.assertEqual(len(candidates), 1)

    def test_context_comes_from_neighbouring_lines(self):
        # Right lines 5 and 13 are identical; only their surroundings differ,
        # and they sit far enough apart that their 4-line windows don't
        # overlap. The one whose neighbours match the old line's must win.
        norm_old = ["int a = 1;", "int b = 2;", "x = y;", "int c = 3;", "int d = 4;"]
        filler = [f"log.debug(msg{n});" for n in range(13)]
        norm_new = (filler[:5] + ["x = y;"] + filler[5:]
                    + ["int a = 1;", "int b = 2;", "x = y;", "int c = 3;", "int d = 4;"])
        self.assertEqual(norm_new[5], norm_new[16])
        self.assertEqual(generate_candidates([2], [5, 16], norm_old, norm_new), {2: [16, 5]})

    def test_k_larger_than_right_returns_all(self):
        result = preprocess(data("slide24_old.java"), data("slide24_new.java"), backend="difflib")
        candidates = candidate_sets(result, k=100)
        for old_index in result.left_list:
            self.assertEqual(sorted(candidates[old_index]), result.right_list)

    def test_empty_left(self):
        self.assertEqual(generate_candidates([], [0, 1], ["a"], ["b", "c"]), {})

    def test_empty_right(self):
        self.assertEqual(generate_candidates([0, 1], [], ["a", "b"], ["c"]), {0: [], 1: []})

    def test_both_empty_files(self):
        result = preprocess(data("empty.txt"), data("empty.txt"), backend="difflib")
        self.assertEqual(candidate_sets(result), {})

    def test_invalid_k(self):
        for k in (0, -3, 2.5, True, "15"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                generate_candidates([0], [0], ["a"], ["a"], k=k)

    def test_invalid_bits(self):
        for bits in (0, 513, True, 64.0):
            with self.subTest(bits=bits):
                with self.assertRaises(ValueError):
                    generate_candidates([0], [0], [""], [""], bits=bits)
                with self.assertRaises(ValueError):
                    hash_similarity(1, 1, bits=bits)

    def test_out_of_range_indices_raise(self):
        for bad in (1, -1):
            with self.subTest(index=bad):
                with self.assertRaises(IndexError):
                    generate_candidates([bad], [0], ["a"], ["a"])
                with self.assertRaises(IndexError):
                    generate_candidates([0], [bad], ["a"], ["a"])

    def test_generators_are_accepted(self):
        # Iterating `left` twice used to exhaust a generator and return {}.
        result = generate_candidates((i for i in [0]), (j for j in [0, 1]),
                                     ["a b c"], ["a b c", "x y z"])
        self.assertEqual(result, {0: [0, 1]})

    def test_duplicate_indices_listed_once(self):
        result = generate_candidates([0, 0], [1, 0, 1], ["abc"], ["abc", "xyz"])
        self.assertEqual(result, {0: [0, 1]})

    def test_ties_go_to_lower_new_index(self):
        norm_old = ["abc", "", "", "", ""]
        norm_new = ["", "abc", "abc", "abc"]
        self.assertEqual(generate_candidates([0], [3, 1, 2], norm_old, norm_new), {0: [1, 2, 3]})

    def test_weights_are_applied(self):
        # Same content, no context tokens on either side -> exactly the 0.7 share.
        one = LineFingerprint(content=simhash(["abc"]), context=None)
        self.assertAlmostEqual(combined_hash_similarity(one, one), 0.7)
        ctx = LineFingerprint(content=None, context=simhash(["abc"]))
        self.assertAlmostEqual(combined_hash_similarity(ctx, ctx), 0.3)

    def test_tokenizers_are_swappable(self):
        result = preprocess(data("slide24_old.java"), data("slide24_new.java"), backend="difflib")
        candidates = generate_candidates(result.left_list, result.right_list,
                                         result.old.normalized, result.new.normalized,
                                         content_tokenizer=word_tokens)
        self.assertEqual(candidates[2][0], 3)  # LineReader -> BufferedReader still first


if __name__ == "__main__":
    unittest.main()
