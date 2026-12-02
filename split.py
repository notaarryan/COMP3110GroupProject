"""LHDiff stage 5: detect old lines that were split into several new lines."""

from __future__ import annotations

from preprocess import DiffResult
from similarity import content_similarity

#: Minimum similarity between an old line and the joined new lines.
#: A starting value, to be tuned on the Phase 2 dataset.
SPLIT_THRESHOLD = 0.85


def _squash(text: str) -> str:
    """Remove all whitespace, since splitting a line adds or drops spaces."""
    return "".join(text.split())


def detect_splits(result: DiffResult, mapping: dict[int, list[int]]) -> dict[int, list[int]]:
    """Return a new mapping in which split lines point to all of their parts.

    P4 may already have matched a split line to just one of its fragments, so
    every line diff left unmatched is checked, and that single match may be
    replaced. Inputs are not modified.
    """
    merged = {old: list(targets) for old, targets in mapping.items()}
    used = {new for targets in merged.values() for new in targets}
    unmatched_new = set(result.right_list)

    for old in result.left_list:
        target = _squash(result.old.normalized[old])
        if not target:
            continue
        # New lines this old line may claim: free ones, plus its own match.
        available = (unmatched_new - used) | (unmatched_new & set(merged.get(old, [])))

        best_score, best_run = 0.0, []
        for start in sorted(available):
            joined, run, score = "", [], 0.0
            new = start
            while new in available:
                part = _squash(result.new.normalized[new])
                if not part:
                    break
                next_score = content_similarity(target, joined + part)
                if next_score <= score:
                    break  # similarity stopped rising
                joined, score = joined + part, next_score
                run.append(new)
                new += 1
            if len(run) > 1 and score > best_score:
                best_score, best_run = score, run

        if best_score >= SPLIT_THRESHOLD:
            used.difference_update(merged.get(old, []))
            merged[old] = best_run
            used.update(best_run)
    return merged
