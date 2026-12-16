#!/usr/bin/env python3
"""Check the LHDiff ground-truth files in dataset/.

The dataset uses the instructor's format: a flat folder where test <name> is
<name>_1.java (old), <name>_2.java (new) and <name>.xml (ground truth):

    <TEST NAME="<name>" FILE="<name>.java">
     <VERSION NUMBER="1" CHECKED="TRUE">
        <LOCATION ORIG="1" NEW="1" />
     </VERSION>
     <VERSION NUMBER="2" CHECKED="TRUE">
        <LOCATION ORIG="1" NEW="1" />
        <LOCATION ORIG="5" NEW="-1" />
     </VERSION>
    </TEST>

Line numbers are 1-indexed and NEW="-1" means the line was deleted. VERSION N
maps lines of <name>_1 to lines of <name>_N; VERSION 1 is the old file
compared with itself (identity) and is not scored. A line split across several
new lines maps to the first of them, with the others as <ALT NEW=".."/>
children; a prediction is correct if it equals NEW or any ALT.

Where <name>_NOTES.md exists, every "old line N split into new lines A-B" in it
must match NEW="A" plus ALTs A+1..B, and the old line must equal the joined new
lines with whitespace removed (skipped when the notes say "and modified" or
"old line N modified").

Uses the standard library only and does not import the LHDiff code, so a bug
in the tool can't hide a bug in its own answer key.

Usage: python3 scripts/validate_dataset.py [--provided]
Checks dataset/new/; --provided also checks the instructor's dataset/provided/.
Exit status is 1 if any test fails or dataset/new/ is below the course minimum.
"""

from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

DATASET = Path(__file__).resolve().parent.parent / "dataset"
MIN_PAIRS = 5
MIN_MAPPINGS = 50
#: "- old line N split into new lines A-B[ and modified]" in <name>_NOTES.md
NOTE_SPLIT = re.compile(r"^- old line (\d+) split into new lines (\d+)-(\d+)( and modified)?\b", re.M)


@dataclass
class Report:
    name: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    scored: int = 0          # LOCATIONs in VERSION 2
    deleted: int = 0         # of those, NEW="-1"
    splits: int = 0          # of those, with ALT children


def line_count(path: Path) -> int:
    """Number of lines in a file."""
    with path.open("rb") as handle:
        return len(handle.read().splitlines())


def read_text_lines(path: Path) -> list[str]:
    """The lines of a file, as written."""
    return path.read_bytes().decode("utf-8", errors="replace").splitlines()


def int_attr(element: ET.Element, attr: str, where: str, errors: list[str]) -> int | None:
    """An integer XML attribute, or a problem message if it is missing or not a number."""
    value = element.get(attr)
    if value is None:
        errors.append(f"{where}: missing {attr}")
        return None
    try:
        return int(value)
    except ValueError:
        errors.append(f"{where}: {attr}={value!r} is not an integer")
        return None


def check_test(xml_path: Path) -> Report:
    """All problems found in one test (its XML, sources and notes)."""
    name = xml_path.stem
    report = Report(name)
    errors = report.errors
    folder = xml_path.parent

    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as error:
        errors.append(f"XML does not parse: {error}")
        return report
    if root.tag != "TEST":
        errors.append(f"root element is <{root.tag}>, expected <TEST>")
        return report
    for attr in ("NAME", "FILE"):
        if not root.get(attr):
            errors.append(f"<TEST> missing {attr}")
    if root.get("FILE") not in (None, f"{name}.java"):
        report.warnings.append(f'FILE="{root.get("FILE")}" differs from {name}.java')

    lengths: dict[int, int] = {}
    for side in (1, 2):
        path = folder / f"{name}_{side}.java"
        if path.is_file():
            lengths[side] = line_count(path)
        else:
            errors.append(f"{path.name} is missing")

    versions: dict[int, list[tuple[int, int]]] = {}
    alternates: dict[int, dict[int, list[int]]] = {}
    for child in root:
        if child.tag != "VERSION":
            errors.append(f"unexpected <{child.tag}> inside <TEST>")
            continue
        number = int_attr(child, "NUMBER", "<VERSION>", errors)
        if number is None:
            continue
        where = f"VERSION {number}"
        if number in versions:
            errors.append(f"{where} appears twice")
            continue
        if child.get("CHECKED") is None:
            errors.append(f"{where}: missing CHECKED")
        if number not in lengths:
            path = folder / f"{name}_{number}.java"
            if path.is_file():
                lengths[number] = line_count(path)
            else:
                errors.append(f"{where}: {path.name} is missing")
        locations: list[tuple[int, int]] = []
        alts_here: dict[int, list[int]] = {}
        for location in child:
            if location.tag != "LOCATION":
                errors.append(f"{where}: unexpected <{location.tag}>")
                continue
            orig = int_attr(location, "ORIG", where, errors)
            new = int_attr(location, "NEW", where, errors)
            if orig is None or new is None:
                continue
            alts: list[int] = []
            for alt in location:  # other acceptable new lines, e.g. the rest of a split
                if alt.tag != "ALT":
                    errors.append(f"{where} ORIG {orig}: unexpected <{alt.tag}>")
                    continue
                alt_new = int_attr(alt, "NEW", f"{where} ORIG {orig} <ALT>", errors)
                if alt_new is None:
                    continue
                if alt_new == new:
                    errors.append(f"{where} ORIG {orig}: ALT {alt_new} repeats NEW")
                elif alt_new in alts:
                    errors.append(f"{where} ORIG {orig}: ALT {alt_new} listed twice")
                elif alt_new == -1:
                    errors.append(f"{where} ORIG {orig}: ALT can't be -1")
                alts.append(alt_new)
            if alts:
                alts_here[orig] = alts
            locations.append((orig, new))
            old_len = lengths.get(1)
            if old_len is not None and not 1 <= orig <= old_len:
                errors.append(f"{where}: ORIG {orig} is not a line of {name}_1.java ({old_len} lines)")
            new_len = lengths.get(number)
            for kind, value in [("NEW", new)] + [("ALT", a) for a in alts]:
                if value != -1 and new_len is not None and not 1 <= value <= new_len:
                    errors.append(f"{where}: ORIG {orig} -> {kind} {value} is not a line of "
                                  f"{name}_{number}.java ({new_len} lines)")
        origs = [orig for orig, _ in locations]
        repeated = sorted({orig for orig in origs if origs.count(orig) > 1})
        if repeated:
            errors.append(f"{where}: ORIG repeated: {repeated}")
        if origs != sorted(origs):
            report.warnings.append(f"{where}: ORIG values are not in ascending order")
        versions[number] = locations
        alternates[number] = alts_here

    if 1 not in versions or 2 not in versions:
        errors.append("needs VERSION 1 and VERSION 2")
        return report
    not_identity = [orig for orig, new in versions[1] if orig != new]
    if not_identity:
        errors.append(f"VERSION 1 is not identity at ORIG {not_identity}")
    v1 = {orig for orig, _ in versions[1]}
    v2 = {orig for orig, _ in versions[2]}
    if v1 != v2:
        errors.append(f"VERSION 1 and 2 ORIG sets differ: only in 1 {sorted(v1 - v2)}, "
                      f"only in 2 {sorted(v2 - v1)}")
    report.scored = len(versions[2])
    report.deleted = sum(1 for _, new in versions[2] if new == -1)
    report.splits = len(alternates[2])
    notes = folder / f"{name}_NOTES.md"
    if notes.is_file() and not errors:
        check_splits(report, folder, notes, dict(versions[2]), alternates[2])
    return report


def squash(text: str) -> str:
    """`text` with all whitespace removed."""
    return "".join(text.split())


def check_splits(report: Report, folder: Path, notes_path: Path,
                 mapping: dict[int, int], alternates: dict[int, list[int]]) -> None:
    """VERSION 2's split LOCATIONs must agree with the splits in <name>_NOTES.md.

    A split of old line N into new lines A-B is NEW="A" plus ALTs A+1..B, and
    the old line equals the joined new lines once whitespace is removed, unless
    the notes say the line was also modified.
    """
    name, errors = report.name, report.errors
    notes = notes_path.read_text(encoding="utf-8")
    recorded: dict[int, tuple[int, int, bool]] = {}
    for match in NOTE_SPLIT.finditer(notes):
        orig, first, last = int(match[1]), int(match[2]), int(match[3])
        if orig in recorded:
            errors.append(f"{notes_path.name}: old line {orig} split recorded twice")
        edited = bool(match[4]) or re.search(rf"^- old line {orig} modified\b", notes, re.M) is not None
        recorded[orig] = (first, last, edited)

    for orig in sorted(set(alternates) - set(recorded)):
        errors.append(f"VERSION 2 ORIG {orig} has ALTs but {notes_path.name} records no split")
    old = read_text_lines(folder / f"{name}_1.java")
    new = read_text_lines(folder / f"{name}_2.java")
    for orig, (first, last, edited) in sorted(recorded.items()):
        where = f"old line {orig} split into {first}-{last}"
        if first >= last:
            errors.append(f"{notes_path.name}: {where} is not a range of 2 or more lines")
            continue
        if orig not in mapping:
            errors.append(f"{where}: no LOCATION ORIG={orig} in VERSION 2")
            continue
        expected = list(range(first + 1, last + 1))
        if mapping[orig] != first or sorted(alternates.get(orig, [])) != expected:
            errors.append(f"{where} but VERSION 2 has NEW {mapping[orig]} "
                          f"and ALT {alternates.get(orig, [])} (expected NEW {first}, ALT {expected})")
            continue
        if not edited and squash(old[orig - 1]) != squash("".join(new[first - 1:last])):
            errors.append(f"{where}: joined new lines don't equal the old line "
                          f"(whitespace ignored); write 'and modified' in the notes if intended")


def check_folder(folder: Path) -> tuple[list[Report], list[str]]:
    """Check every test in a folder; returns (test name, problems) pairs."""
    reports = [check_test(path) for path in sorted(folder.glob("*.xml"), key=lambda p: p.name.lower())]
    names = {report.name for report in reports}
    orphans = sorted(path.name for path in folder.glob("*.java")
                     if path.stem.rpartition("_")[0] not in names)
    return reports, orphans


def print_folder(label: str, folder: Path) -> tuple[bool, int, int]:
    """Print the check results for one folder; True if every test passed."""
    reports, orphans = check_folder(folder)
    print(f"== {label} ({folder})")
    for report in reports:
        status = "FAIL" if report.errors else "PASS"
        print(f"{status}  {report.name:34} {report.scored:4} mappings "
              f"({report.deleted} deleted, {report.splits} split)")
        for message in report.errors:
            print(f"      error: {message}")
        for message in report.warnings:
            print(f"      warning: {message}")
    for orphan in orphans:
        print(f"      warning: {orphan} has no matching .xml")
    failed = sum(1 for report in reports if report.errors)
    total = sum(report.scored for report in reports)
    print(f"{len(reports) - failed}/{len(reports)} tests passed; "
          f"TOTAL VERSION 2 mappings: {total}\n")
    return failed == 0 and bool(reports), len(reports), total


def main(argv: list[str] | None = None) -> int:
    """Validate the dataset folders and exit 1 if any test fails."""
    parser = argparse.ArgumentParser(description="Check the LHDiff dataset XML files.")
    parser.add_argument("--provided", action="store_true",
                        help="also check the instructor's dataset/provided/")
    args = parser.parse_args(argv)

    ok, pairs, total = print_folder("dataset/new", DATASET / "new")
    if pairs < MIN_PAIRS or total < MIN_MAPPINGS:
        print(f"dataset/new is below the course minimum ({MIN_PAIRS} pairs, "
              f"{MIN_MAPPINGS} mappings): {pairs} pairs, {total} mappings\n")
        ok = False
    if args.provided:
        provided_ok, _, _ = print_folder("dataset/provided", DATASET / "provided")
        ok = ok and provided_ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
