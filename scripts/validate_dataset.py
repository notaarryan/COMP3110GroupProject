#!/usr/bin/env python3
"""Check the hand-made LHDiff answer keys in dataset/.

A pair is a folder holding old.java, new.java and mapping.txt, plus an optional
NOTES.md. Every pair under the dataset folder is checked, at any depth.

Uses the standard library only and does not import the LHDiff code, so a bug
in the tool can't hide a bug in its own answer key.

mapping.txt has one line per old line, 1-indexed and in order:
    4-6        old line 4 is new line 6 (unchanged or modified)
    3-3,4,5    old line 3 was split into new lines 3, 4 and 5
    5-         old line 5 was deleted

Usage: python3 scripts/validate_dataset.py [dataset_dir]
Exit status is 1 if any pair fails.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

MAPPING_LINE = re.compile(r"^(\d+)-(\d+(?:,\d+)*)?$")
NOTE_SPLIT = re.compile(r"^- old line (\d+) split into new lines (\d+)-(\d+)( and modified)?\b")
NOTE_MODIFIED = re.compile(r"^- old line (\d+) modified, now new line (\d+)\b")
NOTE_DELETED = re.compile(r"^- old line (\d+) deleted\b")
NOTE_ADDED = re.compile(r"^- new line (\d+) added\b")


def read_lines(path: Path) -> list[str]:
    """Lines of a text file, like the LHDiff reader: LF, CRLF or CR, BOM dropped."""
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def squash(text: str) -> str:
    """Remove all whitespace, so only real content changes are compared."""
    return "".join(text.split())


def parse_mapping(path: Path, errors: list[str]) -> list[tuple[int, list[int]]]:
    entries = []
    for number, raw in enumerate(read_lines(path), start=1):
        line = raw.strip()
        if not line:
            errors.append(f"mapping.txt line {number}: blank line")
            continue
        match = MAPPING_LINE.match(line)
        if not match:
            errors.append(f"mapping.txt line {number}: can't parse {raw!r}")
            continue
        targets = [int(t) for t in match.group(2).split(",")] if match.group(2) else []
        entries.append((int(match.group(1)), targets))
    return entries


@dataclass
class Notes:
    """The edit list in a pair's NOTES.md (1-indexed line numbers)."""

    split: dict[int, list[int]] = field(default_factory=dict)   # old -> new lines
    split_modified: set[int] = field(default_factory=set)       # splits also edited
    modified: dict[int, list[int]] = field(default_factory=dict)
    deleted: set[int] = field(default_factory=set)
    added: set[int] = field(default_factory=set)                # new lines


def parse_notes(path: Path) -> Notes | None:
    """The edit list from NOTES.md, or None if it has no entries in our format."""
    notes = Notes()
    found = False
    for line in read_lines(path):
        line = line.strip()
        if match := NOTE_SPLIT.match(line):
            old, first, last = (int(g) for g in match.groups()[:3])
            notes.split[old] = list(range(first, last + 1))
            if match.group(4):
                notes.split_modified.add(old)
        elif match := NOTE_MODIFIED.match(line):
            notes.modified[int(match.group(1))] = [int(match.group(2))]
        elif match := NOTE_DELETED.match(line):
            notes.deleted.add(int(match.group(1)))
        elif match := NOTE_ADDED.match(line):
            notes.added.add(int(match.group(1)))
        else:
            continue
        found = True
    return notes if found else None


def check_pair(folder: Path) -> tuple[list[str], list[str], dict[str, int]]:
    """Return (errors, warnings, stats) for one pair."""
    errors: list[str] = []
    warnings: list[str] = []
    for name in ("old.java", "new.java", "mapping.txt"):
        if not (folder / name).is_file():
            errors.append(f"missing {name}")
    if errors:
        return errors, warnings, {}

    old = read_lines(folder / "old.java")
    new = read_lines(folder / "new.java")
    entries = parse_mapping(folder / "mapping.txt", errors)
    notes = parse_notes(folder / "NOTES.md") if (folder / "NOTES.md").is_file() else None
    if notes is None:
        warnings.append("NOTES.md missing or has no edit list; content checks can't "
                        "exempt lines marked as modified")
    modified = set(notes.modified) | notes.split_modified if notes else set()

    # Every old line 1..N exactly once, in order.
    olds = [old_no for old_no, _ in entries]
    if olds != list(range(1, len(old) + 1)):
        missing = sorted(set(range(1, len(old) + 1)) - set(olds))
        extra = sorted({o for o in olds if not 1 <= o <= len(old)})
        repeated = sorted({o for o in olds if olds.count(o) > 1})
        if missing:
            errors.append(f"old lines missing from mapping.txt: {missing}")
        if extra:
            errors.append(f"old lines that don't exist (file has {len(old)}): {extra}")
        if repeated:
            errors.append(f"old lines listed more than once: {repeated}")
        if not (missing or extra or repeated):
            errors.append("old lines are not in ascending order")

    used: dict[int, int] = {}
    stats = {"lines": len(old), "kept": 0, "splits": 0, "deleted": 0, "added": 0, "modified": 0}
    previous_last = 0
    for old_no, targets in entries:
        if not targets:
            stats["deleted"] += 1
            continue
        bad = [t for t in targets if not 1 <= t <= len(new)]
        if bad:
            errors.append(f"old {old_no}: new lines {bad} don't exist (new.java has {len(new)})")
            continue
        if targets != sorted(set(targets)):
            errors.append(f"old {old_no}: new lines must be ascending and distinct, got {targets}")
        for target in targets:
            if target in used and used[target] != old_no:
                errors.append(f"new line {target} is used by old lines {used[target]} and {old_no}")
            used[target] = old_no
        if targets[0] < previous_last:
            warnings.append(f"old {old_no} maps before an earlier old line (moved line?)")
        previous_last = max(previous_last, targets[-1])

        if not 1 <= old_no <= len(old):
            continue
        before = squash(old[old_no - 1])
        after = squash("".join(new[t - 1] for t in targets))
        if len(targets) > 1:
            stats["splits"] += 1
            if targets != list(range(targets[0], targets[-1] + 1)):
                warnings.append(f"old {old_no}: split into non-adjacent new lines {targets}")
            if old_no in modified:
                stats["modified"] += 1
            elif before != after:
                errors.append(f"old {old_no}: split lines joined don't match the old line "
                              f"(mark it 'and modified' in NOTES.md if that's intended)")
        else:
            stats["kept"] += 1
            if old_no in modified:
                stats["modified"] += 1
                if before == after:
                    warnings.append(f"old {old_no}: marked modified but the content is the same")
            elif before != after:
                errors.append(f"old {old_no} -> new {targets[0]}: content differs "
                              f"({old[old_no - 1].strip()!r} vs {new[targets[0] - 1].strip()!r}); "
                              "off by one, or a modified line not listed in NOTES.md")

    added = sorted(set(range(1, len(new) + 1)) - set(used))
    stats["added"] = len(added)

    # NOTES.md must describe exactly the edits the mapping contains.
    if notes is not None:
        splits = {o: t for o, t in entries if len(t) > 1}
        modified_lines = {o: t for o, t in entries if len(t) == 1 and o in notes.modified}
        deleted = {o for o, t in entries if not t}
        if notes.split != splits:
            errors.append(f"NOTES.md splits {notes.split} != mapping.txt splits {splits}")
        if notes.modified != modified_lines:
            errors.append(f"NOTES.md modified lines {notes.modified} don't match mapping.txt")
        if notes.deleted != deleted:
            errors.append(f"NOTES.md deleted {sorted(notes.deleted)} != "
                          f"mapping.txt deleted {sorted(deleted)}")
        if notes.added != set(added):
            errors.append(f"NOTES.md added {sorted(notes.added)} != "
                          f"new lines used by no old line {added}")
    return errors, warnings, stats


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent / "dataset"
    pairs = sorted({p.parent for p in root.rglob("mapping.txt")})
    if not pairs:
        print(f"no pairs (folders with mapping.txt) under {root}")
        return 1

    failed = 0
    for folder in pairs:
        errors, warnings, stats = check_pair(folder)
        label = folder.relative_to(root)
        status = "FAIL" if errors else "PASS"
        failed += bool(errors)
        summary = ""
        if stats:
            summary = (f"  {stats['lines']} old lines: {stats['splits']} split, "
                       f"{stats['deleted']} deleted, {stats['modified']} modified; "
                       f"{stats['added']} new lines added")
        print(f"{status}  {label}{summary}")
        for message in errors:
            print(f"      error: {message}")
        for message in warnings:
            print(f"      warning: {message}")

    print(f"\n{len(pairs) - failed}/{len(pairs)} pairs passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
