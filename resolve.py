"""LHDiff P4: re-score P3 candidates and resolve competing line claims.

Only supplied candidates are considered. The result is a fresh, merged mapping;
the stage 1 result and candidate lists remain available unchanged for P5.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from preprocess import DiffResult
from similarity import combined_similarity


def resolve(
    result: DiffResult,
    candidates: Mapping[int, Sequence[int]],
    threshold: float,
) -> dict[int, list[int]]:
    """Return unchanged mappings plus one-to-one matches strictly above threshold.

    ``candidates`` is P3's ``candidate_sets(result)`` output: zero-based old
    indices mapped to lists of zero-based new indices, not hash scores.
    Only indices in the unmatched lists and absent from the existing mapping
    are eligible. Duplicate pairs are scored once.

    All eligible pairs are re-scored with P2's 0.7 content / 0.3 context score
    and P1's normalized context. Blank lines use P2's existing semantics too;
    no additional blank-line scoring rule is introduced here.

    Greedily accept pairs in descending score order, breaking ties by ascending
    old index then new index. A losing old line can take an available fallback.
    This is deterministic, not a maximum-weight or maximum-cardinality solver.

    The threshold must be finite and in [0, 1]. Stage callers choose it
    explicitly; the CLI supplies its tuned default.
    Equality is rejected (score > threshold).
    Existing mapping lists are copied, so the returned mapping can be passed to
    P5 without sharing mutable lists with ``result.mapping``. Unmatched lists
    are not updated; P5 must exclude endpoints in the returned mapping.

    For M supplied pairs, sorting costs O(M log M) time and O(M) space,
    excluding similarity computation and the copy of the existing mapping.
    """
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("threshold must be finite and between 0 and 1")

    mapping = {old: list(targets) for old, targets in result.mapping.items()}
    claimed_old = set(mapping)
    claimed_new = {new for targets in mapping.values() for new in targets}
    eligible_old = set(result.left_list) - claimed_old
    eligible_new = set(result.right_list) - claimed_new

    # Cache contexts per endpoint while scoring each unique eligible pair once.
    old_contexts: dict[int, str] = {}
    new_contexts: dict[int, str] = {}
    scored: list[tuple[float, int, int]] = []
    for old_index, targets in candidates.items():
        if old_index not in eligible_old:
            continue
        for new_index in set(targets):
            if new_index not in eligible_new:
                continue
            if old_index not in old_contexts:
                old_contexts[old_index] = result.old_context(old_index)
            if new_index not in new_contexts:
                new_contexts[new_index] = result.new_context(new_index)
            score = combined_similarity(
                result.old.normalized[old_index],
                result.new.normalized[new_index],
                old_contexts[old_index],
                new_contexts[new_index],
            )
            if score > threshold:
                scored.append((score, old_index, new_index))

    scored.sort(key=lambda pair: (-pair[0], pair[1], pair[2]))
    for _, old_index, new_index in scored:
        if old_index in claimed_old or new_index in claimed_new:
            continue
        mapping[old_index] = [new_index]
        claimed_old.add(old_index)
        claimed_new.add(new_index)
    return mapping
