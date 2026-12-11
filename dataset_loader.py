"""Load the XML ground-truth dataset (Phase 2, P1).

Both `dataset/new/` and `dataset/provided/` use the instructor's XML format.
Test `<stem>` is `<stem>.xml` plus one `<stem>_<N>.java` per `<VERSION>`.
`ORIG` is a 1-indexed line of `<stem>_1.java`, `NEW` a 1-indexed line of the
version's own file, and `NEW="-1"` means the line was deleted. `<ALT NEW=..>`
children are further acceptable answers. Only the listed lines are ground
truth: unlisted lines are not filled in.

The loader only reads files and hands back data. It does not run LHDiff and
does not score anything. `Location`, `Version` and `TestCase` mirror the XML
and keep its 1-indexed line numbers. `EvalPair.expected` is the scoring
interface and is 0-indexed, like the rest of the pipeline and `lhdiff.run()`.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

DELETED = -1  # the XML's NEW value for a deleted line


class DatasetError(ValueError):
    """A dataset file is malformed or incomplete. The message names the file."""


@dataclass
class Location:
    """One <LOCATION>, exactly as the XML writes it: line numbers are 1-indexed.

    Kept 1-indexed so it can be checked against the XML by eye. Scorers should
    read EvalPair.expected instead, which is 0-indexed.
    """

    orig: int  # 1-indexed line in version 1
    new: int | None  # 1-indexed line in this version, None if deleted
    alts: list[int]  # other acceptable NEW values


@dataclass
class Version:
    number: int
    checked: bool
    locations: list[Location]


@dataclass
class TestCase:
    __test__ = False  # not a test, despite the name: stops pytest collecting it
    name: str  # TEST NAME attribute
    file: str  # TEST FILE attribute
    stem: str  # xml filename without .xml, e.g. "RefreshLocal"
    xml_path: Path
    sources: dict[int, Path]  # version number -> its .java file
    versions: list[Version]


@dataclass(frozen=True)
class EvalPair:
    """One old/new file pair to score, with its ground truth 0-indexed.

    `expected` uses 0-indexed line indices, matching INTERFACE.md's convention
    and the mapping `lhdiff.run()` returns, so the two compare directly. XML
    line N is index N - 1 here.
    """

    stem: str  # the test's xml filename without .xml, unique per tree
    name: str  # the TEST NAME attribute, not unique (TEST3 appears three times)
    old_path: Path  # always the test's _1.java
    new_path: Path  # the _<version>.java being compared against
    version: int
    # 0-indexed old line -> acceptable 0-indexed new lines; empty set = deleted
    expected: dict[int, set[int]]


def _int_attr(element: ET.Element, name: str, xml_path: Path) -> int:
    """Read a required integer attribute, raising DatasetError if absent or bad."""
    raw = element.get(name)
    if raw is None:
        raise DatasetError(f"{xml_path}: <{element.tag}> is missing {name}")
    try:
        return int(raw.strip())
    except ValueError:
        raise DatasetError(
            f"{xml_path}: <{element.tag}> has non-integer {name}={raw!r}"
        ) from None


def _line_attr(element: ET.Element, name: str, xml_path: Path) -> int:
    """Read a 1-indexed line number attribute, which must be at least 1."""
    value = _int_attr(element, name, xml_path)
    if value < 1:
        raise DatasetError(f"{xml_path}: <{element.tag}> has {name}={value}, expected >= 1")
    return value


def _parse_location(element: ET.Element, xml_path: Path) -> Location:
    orig = _line_attr(element, "ORIG", xml_path)
    new_raw = _int_attr(element, "NEW", xml_path)
    if new_raw == DELETED:
        new = None
    elif new_raw >= 1:
        new = new_raw
    else:
        raise DatasetError(
            f"{xml_path}: <LOCATION ORIG={orig}> has NEW={new_raw}, expected >= 1 or -1"
        )
    alts = [_line_attr(alt, "NEW", xml_path) for alt in element.findall("ALT")]
    return Location(orig=orig, new=new, alts=alts)


def _parse_version(element: ET.Element, xml_path: Path) -> Version:
    number = _int_attr(element, "NUMBER", xml_path)
    checked_raw = element.get("CHECKED")
    if checked_raw is None or checked_raw.strip().upper() not in ("TRUE", "FALSE"):
        raise DatasetError(
            f"{xml_path}: <VERSION NUMBER={number}> has CHECKED={checked_raw!r}, "
            "expected TRUE or FALSE"
        )
    location_elements = element.findall("LOCATION")
    if not location_elements:
        raise DatasetError(f"{xml_path}: <VERSION NUMBER={number}> has no <LOCATION> children")
    return Version(
        number=number,
        checked=checked_raw.strip().upper() == "TRUE",
        locations=[_parse_location(loc, xml_path) for loc in location_elements],
    )


def load_test(xml_path: str | Path) -> TestCase:
    """Parse one test's XML and locate its .java versions next to it."""
    xml_path = Path(xml_path)
    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as exc:
        raise DatasetError(f"{xml_path}: malformed XML: {exc}") from None
    except OSError as exc:
        raise DatasetError(f"{xml_path}: cannot read: {exc}") from None

    if root.tag != "TEST":
        raise DatasetError(f"{xml_path}: root element is <{root.tag}>, expected <TEST>")
    name = root.get("NAME")
    file = root.get("FILE")
    if name is None or file is None:
        raise DatasetError(f"{xml_path}: <TEST> needs both NAME and FILE attributes")

    versions = [_parse_version(v, xml_path) for v in root.findall("VERSION")]
    if not versions:
        raise DatasetError(f"{xml_path}: <TEST> has no <VERSION> children")
    numbers = [v.number for v in versions]
    duplicates = sorted({n for n in numbers if numbers.count(n) > 1})
    if duplicates:
        raise DatasetError(f"{xml_path}: VERSION NUMBER repeated: {duplicates}")

    # Built from the exact stem: GC.xml must not pick up GC2_1.java.
    stem = xml_path.stem
    sources: dict[int, Path] = {}
    for number in sorted({1, *numbers}):  # ORIG always refers to _1.java
        java = xml_path.with_name(f"{stem}_{number}.java")
        if not java.is_file():
            raise DatasetError(f"{xml_path}: missing source for version {number}: {java.name}")
        sources[number] = java

    return TestCase(
        name=name,
        file=file,
        stem=stem,
        xml_path=xml_path,
        sources=sources,
        versions=versions,
    )


def load_dataset(root: str | Path) -> list[TestCase]:
    """Load every *.xml under `root` (recursively), sorted by path."""
    root = Path(root)
    if not root.is_dir():
        raise DatasetError(f"{root}: not a directory")
    xml_paths = sorted(root.rglob("*.xml"), key=lambda p: p.relative_to(root).as_posix())
    return [load_test(path) for path in xml_paths]


def evaluation_pairs(test: TestCase) -> Iterator[EvalPair]:
    """Yield one (_1.java, _N.java) pair per version other than version 1.

    Version 1 is the old file against itself and is never yielded, whatever
    it contains. A deleted line maps to an empty set. This is where the XML's
    1-indexed line numbers become 0-indexed; error messages keep the XML's.
    """
    for version in sorted(test.versions, key=lambda v: v.number):
        if version.number == 1:
            continue
        expected: dict[int, set[int]] = {}
        for loc in version.locations:
            # Neither case can be expressed as one set per old line, so refuse
            # rather than guess. Neither occurs in a scored version today.
            if loc.orig - 1 in expected:
                raise DatasetError(
                    f"{test.xml_path}: VERSION {version.number} lists ORIG={loc.orig} twice"
                )
            if loc.new is None and loc.alts:
                raise DatasetError(
                    f"{test.xml_path}: VERSION {version.number} ORIG={loc.orig} "
                    "is deleted (NEW=-1) but also has <ALT> answers"
                )
            expected[loc.orig - 1] = (
                set() if loc.new is None else {line - 1 for line in (loc.new, *loc.alts)}
            )
        yield EvalPair(
            stem=test.stem,
            name=test.name,
            old_path=test.sources[1],
            new_path=test.sources[version.number],
            version=version.number,
            expected=expected,
        )
