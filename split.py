"""LHDiff stage 5: detect old lines that were split into several new lines."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from preprocess import DiffResult
from similarity import content_similarity

#: Minimum similarity between an old line and the joined new lines.
#: Retained by Phase 2 instructor-only tuning; see INTERFACE.md.
SPLIT_THRESHOLD = 0.85


def _squash(text: str) -> str:
    """Remove all whitespace, since splitting a line adds or drops spaces."""
    return "".join(text.split())


def _best_run(target: str, allowed: set[int], squashed_new: Sequence[str]) -> tuple[float, list[int]]:
    """Best run of 2+ consecutive allowed new lines whose joined text matches `target`.

    From each start, lines are appended while the similarity keeps rising,
    and the highest-scoring run wins. Runs that score below SPLIT_THRESHOLD
    can never be accepted, so they are skipped when that is provable without
    computing the score:

    - surplus characters: every character the run has beyond the target's
      supply of it costs at least one edit, so a surplus above
      `(1 - T) / T * len(target)` keeps the score under T;
    - length: a run longer than `len(target) / T` scores under T.

    The edit distance is extended a row at a time as lines are appended
    instead of being recomputed from scratch. The scores are exactly
    `content_similarity(target, joined)`.
    """
    threshold = SPLIT_THRESHOLD
    max_surplus = (1 - threshold) / threshold * len(target)
    max_length = len(target) / threshold
    supply = Counter(target)
    first_row = list(range(len(target) + 1))

    best_score, best_run = 0.0, []
    for start in sorted(allowed):
        row, counts = first_row, Counter[str]()
        surplus = length = 0
        score, run = 0.0, list[int]()
        new = start
        while new in allowed:
            part = squashed_new[new]
            if not part:
                break
            next_surplus = surplus
            for char in part:
                if counts[char] >= supply[char]:
                    next_surplus += 1
                counts[char] += 1
            doomed = next_surplus > max_surplus or length + len(part) > max_length
            if doomed and (len(run) < 2 or score < threshold):
                run = []  # nothing from this start can be accepted
                break

            next_row = row
            for char in part:
                previous, next_row = next_row, [next_row[0] + 1]
                for column, target_char in enumerate(target, start=1):
                    next_row.append(min(
                        next_row[-1] + 1,
                        previous[column] + 1,
                        previous[column - 1] + (char != target_char),
                    ))
            next_score = 1.0 - next_row[-1] / max(len(target), length + len(part))
            if next_score <= score:
                break  # similarity stopped rising
            if doomed:
                run = []  # the run would keep growing into a sure failure
                break
            row, surplus, length, score = next_row, next_surplus, length + len(part), next_score
            run.append(new)
            new += 1
        if len(run) > 1 and score > best_score:
            best_score, best_run = score, run
    return best_score, best_run


def detect_splits(result: DiffResult, mapping: dict[int, list[int]]) -> dict[int, list[int]]:
    """Return a new mapping in which split lines point to all of their parts.

    Every line diff left unmatched is checked. A split is accepted when it
    scores at least SPLIT_THRESHOLD and beats the line's current match, if
    any. P4 may have matched the line to just one of its fragments, which the
    split then replaces.

    A split may also take a fragment that P4 gave to a different old line, if
    that match is weaker than any acceptable split (content similarity below
    SPLIT_THRESHOLD). The other old line then counts as deleted. Matches
    found by diff are never taken. Inputs are not modified.
    """
    merged = {old: list(targets) for old, targets in mapping.items()}
    owner = {new: old for old, targets in merged.items() for new in targets}
    unmatched_new = set(result.right_list)
    unmatched_old = set(result.left_list)
    squashed_new = [_squash(line) for line in result.new.normalized]

    strengths: dict[tuple[int, tuple[int, ...]], float] = {}

    def match_strength(old: int, targets: list[int]) -> float:
        """Content similarity of an existing match (how strong it is)."""
        key = (old, tuple(targets))
        if key not in strengths:
            joined = "".join(squashed_new[new] for new in targets)
            strengths[key] = content_similarity(_squash(result.old.normalized[old]), joined)
        return strengths[key]

    for old in result.left_list:
        target = _squash(result.old.normalized[old])
        if not target:
            continue
        current = merged.get(old, [])

        # New lines this old line may claim: free ones, its own match, and
        # single-line matches of other unmatched old lines that are too weak
        # to compete with an accepted split.
        allowed = set()
        for new in unmatched_new:
            holder = owner.get(new)
            if (holder is None or holder == old
                    or (holder in unmatched_old and len(merged[holder]) == 1
                        and match_strength(holder, merged[holder]) < SPLIT_THRESHOLD)):
                allowed.add(new)

        best_score, best_run = _best_run(target, allowed, squashed_new)
        if best_score < SPLIT_THRESHOLD:
            continue
        if current and best_score <= match_strength(old, current):
            continue  # the existing match is at least as good

        for new in current:
            del owner[new]
        for new in best_run:
            holder = owner.get(new)
            if holder is not None and holder != old:
                del merged[holder]  # that weak match loses its only line
            owner[new] = old
        merged[old] = best_run
    return merged
