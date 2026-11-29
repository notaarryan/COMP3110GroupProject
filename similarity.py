"""LHDiff stage 2: content, context and combined similarity scores, all 0..1."""

from __future__ import annotations

import math
import re
from collections import Counter

_TOKEN = re.compile(r"\w+", re.UNICODE)
_WHITESPACE_RUN = re.compile(r"\s+")

#: Weights for `combined_similarity` (INTERFACE.md). Other stages import these.
CONTENT_WEIGHT = 0.6
CONTEXT_WEIGHT = 0.4


def content_similarity(a: str, b: str) -> float:
    """Normalized Levenshtein similarity: `1 - distance / max(len(a), len(b))`.

    Two empty strings score 1.0 and one empty string scores 0.0. Callers can
    pass any strings, such as several lines joined together for split
    detection.

    >>> round(content_similarity("kitten", "sitting"), 4)
    0.5714
    """
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0

    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for row, char_a in enumerate(a, start=1):
        current = [row]
        for column, char_b in enumerate(b, start=1):
            current.append(min(
                current[-1] + 1,
                previous[column] + 1,
                previous[column - 1] + (char_a != char_b),
            ))
        previous = current
    return 1.0 - previous[-1] / max(len(a), len(b))


def context_similarity(a: str, b: str) -> float:
    """Cosine similarity of the word-token counts of two contexts.

    When a side has no word tokens (it's empty or only punctuation such as
    `} ;`) there is no vector to compare. Two such contexts score 1.0 only if
    they're the same text once whitespace is ignored, so `"} ;"` vs `"{ )"`
    scores 0.0 instead of a perfect match.

    >>> round(context_similarity("a a b", "a b b"), 4)
    0.8
    >>> context_similarity("} ;", "{ )")
    0.0
    """
    tokens_a = Counter(_TOKEN.findall(a.casefold()))
    tokens_b = Counter(_TOKEN.findall(b.casefold()))
    if not tokens_a or not tokens_b:
        if tokens_a or tokens_b:
            return 0.0
        same = _WHITESPACE_RUN.sub("", a) == _WHITESPACE_RUN.sub("", b)
        return 1.0 if same else 0.0

    dot = sum(count * tokens_b.get(token, 0) for token, count in tokens_a.items())
    norm_a = math.sqrt(sum(count * count for count in tokens_a.values()))
    norm_b = math.sqrt(sum(count * count for count in tokens_b.values()))
    return min(1.0, max(0.0, dot / (norm_a * norm_b)))


def combined_similarity(
    content_a: str,
    content_b: str,
    context_a: str,
    context_b: str,
) -> float:
    """`CONTENT_WEIGHT * content + CONTEXT_WEIGHT * context` (0.6 / 0.4)."""
    return (CONTENT_WEIGHT * content_similarity(content_a, content_b)
            + CONTEXT_WEIGHT * context_similarity(context_a, context_b))
