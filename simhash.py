"""LHDiff stage 3: SimHash fingerprints and top-k candidate sets.

For every unmatched old line (left list) we rank every unmatched new line
(right list) by a cheap fingerprint similarity and keep the best k. Stage 4
then re-scores only those k with the real (Levenshtein + cosine) similarity,
so this stage only has to put the true match somewhere in the top k.

Each line gets two 64-bit SimHash fingerprints:

- content: character 3-grams of the normalized line. A single line has too
  few words for word tokens to say much, but 3-grams still overlap when an
  identifier is renamed (`linereader` vs `bufferedreader` share `ead`, `rea`...).
- context: word tokens of `get_context(...)`, the 4 lines above and below.

Fingerprint similarity is `1 - hamming / bits`, combined with the agreed
weights `0.6 * content + 0.4 * context`.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from preprocess import CONTEXT_WINDOW, get_context
from similarity import CONTENT_WEIGHT, CONTEXT_WEIGHT

if TYPE_CHECKING:
    from preprocess import DiffResult

#: Fingerprint width in bits.
BITS = 64
#: Candidate set size (INTERFACE.md: "Candidate sets hold k = 15 lines").
DEFAULT_K = 15

#: A tokenizer turns one string into a list of tokens. Swap these to compare
#: tokenization strategies for the report.
Tokenizer = Callable[[str], list[str]]

# Runs of Unicode letters and digits: \w minus the underscore. Not [a-z0-9],
# which would drop non-ASCII identifiers and comments (`变量`, `größe`).
_ALNUM_RUN = re.compile(r"[^\W_]+")


# --------------------------------------------------------------------------
# Tokenizers
# --------------------------------------------------------------------------

def char_ngrams(text: str, n: int = 3) -> list[str]:
    """Overlapping character n-grams of `text`. The default content tokenizer.

    A non-empty string shorter than `n` (such as `}`) becomes one token, so
    short lines still get a real fingerprint. Only "" has no tokens.

    >>> char_ngrams("abcd")
    ['abc', 'bcd']
    >>> char_ngrams("}")
    ['}']
    >>> char_ngrams("")
    []
    """
    if not text:
        return []
    if len(text) < n:
        return [text]
    return [text[i:i + n] for i in range(len(text) - n + 1)]


def word_tokens(text: str) -> list[str]:
    """Case-folded runs of letters and digits (any script), split on
    everything else, underscores included. The default context tokenizer.

    >>> word_tokens("while(line = lr.readline()){")
    ['while', 'line', 'lr', 'readline']
    >>> word_tokens("int größe = 变量;")
    ['int', 'grösse', '变量']
    >>> word_tokens("} ;")
    []
    """
    return _ALNUM_RUN.findall(text.casefold())


# --------------------------------------------------------------------------
# SimHash and Hamming distance
# --------------------------------------------------------------------------

def _check_bits(bits: int) -> None:
    """Raise unless `bits` is a usable fingerprint width (1..512)."""
    if isinstance(bits, bool) or not isinstance(bits, int) or not 1 <= bits <= 512:
        raise ValueError(f"bits must be an integer between 1 and 512, got {bits!r}")


def _check_k(k: int) -> None:
    """Raise unless `k` is a positive integer."""
    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError(f"k must be an integer of at least 1, got {k!r}")


def _token_hash(token: str, bits: int = BITS) -> int:
    """Stable `bits`-bit hash of a token.

    Uses blake2b rather than the built-in hash(), which is salted per process
    (PYTHONHASHSEED), so fingerprints would change between runs.
    "surrogatepass" lets lone surrogates (from surrogateescape decoding) hash
    instead of raising UnicodeEncodeError.
    """
    data = token.encode("utf-8", "surrogatepass")
    digest = hashlib.blake2b(data, digest_size=(bits + 7) // 8).digest()
    return int.from_bytes(digest, "big") >> (len(digest) * 8 - bits)


def simhash(tokens: Iterable[str], bits: int = BITS) -> int:
    """SimHash fingerprint of a bag of tokens.

    Each distinct token is hashed to `bits` bits and weighted by how often it
    occurs. For every bit position a counter gets `+w` if the token's hash has
    a 1 there and `-w` if it has a 0. The fingerprint bit is 1 where the
    counter ends up positive.

    Returns 0 for no tokens. Callers that need to tell "no tokens" apart from
    a real fingerprint should check for tokens first (see `fingerprint`).

    >>> simhash(["abc", "bcd"]) == simhash(["bcd", "abc"])
    True
    >>> simhash([])
    0
    """
    _check_bits(bits)

    counters = [0] * bits
    for token, weight in Counter(tokens).items():
        token_hash = _token_hash(token, bits)
        for bit in range(bits):
            if (token_hash >> bit) & 1:
                counters[bit] += weight
            else:
                counters[bit] -= weight

    result = 0
    for bit, total in enumerate(counters):
        if total > 0:
            result |= 1 << bit
    return result


def fingerprint(text: str, tokenizer: Tokenizer, bits: int = BITS) -> int | None:
    """SimHash of `tokenizer(text)`, or None when the text has no tokens.

    None stands for "nothing to compare". `hash_similarity` scores it 0
    against everything, so a blank line never looks like a match for every
    other blank line.
    """
    tokens = tokenizer(text)
    return simhash(tokens, bits) if tokens else None


def _popcount_native(value: int) -> int:
    return value.bit_count()


def _popcount_fallback(value: int) -> int:
    return bin(value).count("1")


# int.bit_count() arrived in Python 3.10.
_popcount = _popcount_native if hasattr(int, "bit_count") else _popcount_fallback


def hamming(a: int, b: int) -> int:
    """Number of bit positions where `a` and `b` differ.

    >>> hamming(0b1011, 0b1001)
    1
    >>> hamming(5, 5)
    0
    """
    return _popcount(a ^ b)


def hash_similarity(a: int | None, b: int | None, bits: int = BITS) -> float:
    """`1 - hamming(a, b) / bits`, or 0.0 if either side has no tokens.

    >>> hash_similarity(0, 0)
    1.0
    >>> hash_similarity(None, 0)
    0.0
    """
    _check_bits(bits)
    if a is None or b is None:
        return 0.0
    return 1.0 - hamming(a, b) / bits


# --------------------------------------------------------------------------
# Candidate generation
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class LineFingerprint:
    """The two fingerprints of one line. None means no tokens."""

    content: int | None
    context: int | None


def line_fingerprints(
    indices: Sequence[int],
    normalized: Sequence[str],
    content_tokenizer: Tokenizer = char_ngrams,
    context_tokenizer: Tokenizer = word_tokens,
    bits: int = BITS,
    window: int = CONTEXT_WINDOW,
) -> dict[int, LineFingerprint]:
    """Content and context fingerprints for each line in `indices`.

    `normalized` is the whole file's normalized lines, not just the unmatched
    ones. Context is taken from the full file, the same way stage 1 and
    stage 4 see it. Raises IndexError for an index outside the file, negative
    indices included (they would otherwise silently count from the end).
    """
    lines = list(normalized)
    for index in indices:
        if not 0 <= index < len(lines):
            raise IndexError(f"line index {index} out of range for {len(lines)} lines")
    return {
        index: LineFingerprint(
            content=fingerprint(lines[index], content_tokenizer, bits),
            context=fingerprint(get_context(lines, index, window), context_tokenizer, bits),
        )
        for index in indices
    }


def combined_hash_similarity(a: LineFingerprint, b: LineFingerprint, bits: int = BITS) -> float:
    """`0.6 * content + 0.4 * context` on fingerprint similarity."""
    return (CONTENT_WEIGHT * hash_similarity(a.content, b.content, bits)
            + CONTEXT_WEIGHT * hash_similarity(a.context, b.context, bits))


def scored_candidates(
    left: Sequence[int],
    right: Sequence[int],
    norm_old: Sequence[str],
    norm_new: Sequence[str],
    k: int = DEFAULT_K,
    content_tokenizer: Tokenizer = char_ngrams,
    context_tokenizer: Tokenizer = word_tokens,
    bits: int = BITS,
) -> dict[int, list[tuple[int, float]]]:
    """Like `generate_candidates`, but each entry is `(right_index, score)`.

    Useful for debugging and for the report. Stage 4 should re-score with
    similarity.py and not trust these scores, which are only approximations.
    """
    _check_k(k)
    _check_bits(bits)
    # Materialize once: a generator would be used up by the fingerprinting
    # pass and the loop below would see nothing. Duplicates are dropped
    # (order kept) so no candidate is listed twice.
    left = list(dict.fromkeys(left))
    right = list(dict.fromkeys(right))

    old_prints = line_fingerprints(left, norm_old, content_tokenizer, context_tokenizer, bits)
    new_prints = line_fingerprints(right, norm_new, content_tokenizer, context_tokenizer, bits)

    candidates: dict[int, list[tuple[int, float]]] = {}
    for old_index in left:
        old_print = old_prints[old_index]
        scored = [
            (new_index, combined_hash_similarity(old_print, new_prints[new_index], bits))
            for new_index in right
        ]
        # Best score first; ties go to the lower new index so output is deterministic.
        scored.sort(key=lambda pair: (-pair[1], pair[0]))
        candidates[old_index] = scored[:k]
    return candidates


def generate_candidates(
    left: Sequence[int],
    right: Sequence[int],
    norm_old: Sequence[str],
    norm_new: Sequence[str],
    k: int = DEFAULT_K,
    content_tokenizer: Tokenizer = char_ngrams,
    context_tokenizer: Tokenizer = word_tokens,
    bits: int = BITS,
) -> dict[int, list[int]]:
    """Top-k right-list candidates for every left-list line, best first.

    Args:
        left: unmatched old line indices (`DiffResult.left_list`).
        right: unmatched new line indices (`DiffResult.right_list`).
        norm_old: all normalized old lines (`DiffResult.old.normalized`).
        norm_new: all normalized new lines (`DiffResult.new.normalized`).
        k: maximum candidates per left line. With fewer right lines than k,
            every right line is returned.
        content_tokenizer, context_tokenizer: swap to compare tokenizers.
        bits: fingerprint width.

    Returns:
        `{old_index: [new_index, ...]}` with one key per left line (even when
        `right` is empty, in which case the list is empty). `{}` if `left` is
        empty.
    """
    scored = scored_candidates(left, right, norm_old, norm_new, k,
                               content_tokenizer, context_tokenizer, bits)
    return {old_index: [new_index for new_index, _ in pairs] for old_index, pairs in scored.items()}


def candidate_sets(result: DiffResult, k: int = DEFAULT_K) -> dict[int, list[int]]:
    """Stage 3 entry point as written in INTERFACE.md. Takes stage 1's output."""
    return generate_candidates(
        result.left_list,
        result.right_list,
        result.old.normalized,
        result.new.normalized,
        k=k,
    )


if __name__ == "__main__":
    import argparse

    from preprocess import preprocess

    parser = argparse.ArgumentParser(description="LHDiff stage 3: SimHash candidate sets")
    parser.add_argument("old_file")
    parser.add_argument("new_file")
    parser.add_argument("-k", type=int, default=DEFAULT_K)
    parser.add_argument("--backend", choices=["auto", "gnu", "difflib"], default="auto")
    args = parser.parse_args()
    if args.k < 1:
        parser.error(f"-k must be at least 1, got {args.k}")

    stage1 = preprocess(args.old_file, args.new_file, backend=args.backend)
    ranked = scored_candidates(stage1.left_list, stage1.right_list,
                               stage1.old.normalized, stage1.new.normalized, k=args.k)
    for old_index, pairs in ranked.items():
        print(f"{old_index + 1}: {stage1.old.original[old_index].strip()!r}")
        for new_index, score in pairs:
            print(f"    {new_index + 1:>4}  {score:.3f}  {stage1.new.original[new_index].strip()!r}")
