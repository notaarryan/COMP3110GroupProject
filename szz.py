#!/usr/bin/env python3
"""Phase 3 (bonus): find bug-introducing commits with SZZ, using LHDiff instead of git blame.

SZZ (Sliwerski, Zimmermann and Zeller, 2005) starts from a bug-fixing commit.
The lines the fix deleted or changed are taken to be the buggy lines, and the
commit that introduced each of them is a bug-introducing commit (BIC)
candidate. Plain SZZ finds that commit with `git blame` on the fix's parent.
Blame stops at the last commit that touched the line in any way, including a
re-indent, a rename or a line wrap.

This module traces each line back through the file's history with our line
tracker (`lhdiff.run`), one commit at a time:

1. `find_fixes`: commits whose message matches `FIX_RE` or an issue ID, minus
   cosmetic "fixes" (`NOT_FIX_RE`). Merge commits are skipped.
2. `buggy_lines`: for each `.java` file under `src/main/` that the fix
   changed, the lines it deleted or modified in the parent version. Blank,
   comment-only, brace-only, import and package lines are skipped.
3. `trace_lines`: walk the file's first-parent history (`git log --follow
   --first-parent`) from the fix's parent. At each commit C, run LHDiff on
   (file at C's first parent, file at C) and invert the mapping, recording
   how the line changed (whitespace, a consistent rename, a split, or a real
   modification). At a merge, a line that another parent already had is
   followed into that parent's history instead. A line no older line maps to
   was introduced by C.
4. `blame_lines`: plain SZZ with `git blame` on the fix's parent, for the
   same lines.

LHDiff gives two answers per line. The primary one (`Row.bic`) is the last
real edit: the newest commit that changed the line non-cosmetically, or the
commit where it first appeared if it never changed. This is what SZZ asks
for, and what blame would say if it saw through cosmetic changes. The
secondary one (`Row.first_appeared`) is where the line first appeared.

Usage:
    python3 szz.py --repo work/commons-lang --max-fixes 50 --out results/szz/

Writes lines.csv (one row per traced line), fixes.csv (one row per fix),
summary.json (the counts) and manual_check.csv (a seeded random sample of
lines with both answers and the diffs behind them, to judge which is right).
Once manual_check.csv exists its rows are frozen: a rerun keeps them, and
their assessment columns, unless --resample is given.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from array import array
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator, Sequence

import lhdiff
from preprocess import read_lines

# --------------------------------------------------------------------------
# Fix-commit detection

#: A commit is a fix candidate if its message matches this or the issue pattern.
FIX_RE = re.compile(r"\bfix(?:es|ed)?\b|\bbug\b|\bdefect\b", re.IGNORECASE)
#: Commons Lang's Jira IDs. Pass --issue-pattern for another project.
DEFAULT_ISSUE_PATTERN = r"\bLANG-\d+\b"
#: Cosmetic "fixes". These phrases are removed before FIX_RE is applied, so
#: "Fix typo" is not a fix but "Fix typo and fix NPE" still is. "prefix" and
#: "debug" never match FIX_RE because of its word boundaries.
NOT_FIX_RE = re.compile(
    r"\bfix(?:es|ed|ing)?\s+(?:the\s+|a\s+|an\s+|some\s+|minor\s+)?"
    r"(?:typos?|formatting|javadocs?|whitespace|spelling|comments?|checkstyle|indentation)\b",
    re.IGNORECASE)


def is_fix(message: str, issue_re: re.Pattern[str] | None = None) -> bool:
    """True if `message` looks like a bug fix (see FIX_RE and NOT_FIX_RE)."""
    rest = NOT_FIX_RE.sub(" ", message)
    return bool(FIX_RE.search(rest) or (issue_re is not None and issue_re.search(rest)))


# --------------------------------------------------------------------------
# Which lines of a fix are traced

SKIP_LINE_RE = re.compile(
    r"\s*(?:"
    r"|//.*|/\*.*|\*.*"            # blank, or a comment line (// ..., /* ..., * ..., */)
    r"|[{}();,\s]*"                # only braces and punctuation: }, {, });
    r"|(?:import|package)\s.*"     # imports and the package line
    r")")


def is_traceable(text: str) -> bool:
    """False for blank, comment-only, brace-only, import and package lines."""
    return SKIP_LINE_RE.fullmatch(text) is None


def is_main_source(path: str) -> bool:
    """A `.java` file under `src/main/` (tests and other files are ignored)."""
    return path.endswith(".java") and ("/src/main/" in "/" + path)


# --------------------------------------------------------------------------
# How a line changed between two versions

JAVA_KEYWORDS = frozenset("""
abstract assert boolean break byte case catch char class const continue default do double
else enum extends final finally float for goto if implements import instanceof int interface
long native new package private protected public return short static strictfp super switch
synchronized this throw throws transient try void volatile while true false null var
""".split())
TOKEN_RE = re.compile(r"\w+|[^\w\s]")
IDENTIFIER_RE = re.compile(r"[A-Za-z_$][\w$]*")
#: Kinds of change that leave the code's meaning alone. "same" means the text
#: did not change, so a tool that stopped there was fooled by a move.
COSMETIC = frozenset({"same", "whitespace", "rename", "split", "final"})


Swap = tuple[str, str]  # (old identifier, new identifier)
#: A Java type name by convention: UpperCamelCase (at least one lower-case letter).
TYPE_NAME_RE = re.compile(r"[A-Z][\w$]*[a-z][\w$]*")
#: Lines of unchanged context around a changed run, as in git's default hunks.
HUNK_CONTEXT = 3


def swapped_identifiers(old: str, new: str) -> list[Swap] | None:
    """The identifier swaps that turn `old` into `new`, or None.

    None if the lines differ in any other way: different tokens, a keyword,
    a swapped word that is called as a method (followed by "("), or a swap
    between two type names. A method swap such as `Math.min` -> `Math.max`,
    or a type change such as `Object` -> `String`, changes behaviour, so it is
    never treated as a rename. Type names are recognised by Java's naming
    convention: a capital first letter and some lower case (`Object`, not
    the constant `MAX`).
    """
    a, b = TOKEN_RE.findall(old), TOKEN_RE.findall(new)
    if len(a) != len(b):
        return None
    swaps: list[Swap] = []
    for i, (x, y) in enumerate(zip(a, b)):
        if x == y:
            continue
        if not (IDENTIFIER_RE.fullmatch(x) and IDENTIFIER_RE.fullmatch(y)):
            return None
        if x in JAVA_KEYWORDS or y in JAVA_KEYWORDS:
            return None
        if i + 1 < len(a) and "(" in (a[i + 1], b[i + 1]):
            return None
        if TYPE_NAME_RE.fullmatch(x) and TYPE_NAME_RE.fullmatch(y):
            return None
        swaps.append((x, y))
    return swaps or None


def consistent_renames(old_lines: Sequence[str], new_lines: Sequence[str],
                       old_of: Sequence[int]) -> frozenset[Swap]:
    """Identifier swaps that one file change makes consistently.

    A swap x -> y counts if:
    - at least two matched line pairs make it,
    - x is never swapped for anything else in the same change,
    - y -> x is not also a swap (that is two arguments trading places),
    - and x no longer appears in the hunk around any line that makes the
      swap, in the new version.

    A hunk is a run of changed new lines (unmatched, or matched to different
    text) plus HUNK_CONTEXT lines on each side, like a git diff hunk. The old
    name may still be used elsewhere in the file, for example by another
    method's parameter of the same name. One line that swaps one variable for
    another is a real edit; a variable renamed throughout a method is cosmetic.
    """
    changed = [old_of[i] < 0 or old_lines[old_of[i]] != new_lines[i]
               for i in range(len(new_lines))]
    seen: Counter[Swap] = Counter()
    targets: dict[str, set[str]] = {}
    where: dict[Swap, list[int]] = {}
    for new_index, old_index in enumerate(old_of):
        if old_index < 0 or not changed[new_index]:
            continue
        for swap in set(swapped_identifiers(old_lines[old_index], new_lines[new_index]) or ()):
            seen[swap] += 1
            targets.setdefault(swap[0], set()).add(swap[1])
            where.setdefault(swap, []).append(new_index)
    candidates = [swap for swap, count in seen.items()
                  if count >= 2 and len(targets[swap[0]]) == 1 and (swap[1], swap[0]) not in seen]
    if not candidates:
        return frozenset()

    def hunk(index: int) -> range:
        """The changed run around `index`, plus HUNK_CONTEXT lines each side."""
        start = end = index
        while start > 0 and changed[start - 1]:
            start -= 1
        while end + 1 < len(changed) and changed[end + 1]:
            end += 1
        return range(max(0, start - HUNK_CONTEXT), min(len(new_lines), end + HUNK_CONTEXT + 1))

    def still_used(name: str, lines: list[int]) -> bool:
        """True if `name` appears in the hunks around `lines`."""
        scope = {n for index in lines for n in hunk(index)}
        return any(name in IDENTIFIER_RE.findall(new_lines[n]) for n in scope)

    return frozenset(swap for swap in candidates if not still_used(swap[0], where[swap]))


def change_kind(old: str, new: str, split: bool = False,
                renames: frozenset[Swap] = frozenset()) -> str:
    """Classify how `old` became `new`.

    Returns "split" if the old line became several new lines, "same" if the
    text is identical, "whitespace" if only whitespace differs, "final" if
    only `final` modifiers were added or removed (a common mass clean-up),
    "rename" if the only differences are identifier swaps that the whole file
    change makes consistently (`renames`, see `consistent_renames`), and
    "modified" if anything else changed.
    """
    if split:
        return "split"
    if old == new:
        return "same"
    if "".join(old.split()) == "".join(new.split()):
        return "whitespace"
    a, b = TOKEN_RE.findall(old), TOKEN_RE.findall(new)
    if a != b and [t for t in a if t != "final"] == [t for t in b if t != "final"]:
        return "final"
    swaps = swapped_identifiers(old, new)
    if swaps and all(swap in renames for swap in swaps):
        return "rename"
    return "modified"


# --------------------------------------------------------------------------
# Git access

class GitError(RuntimeError):
    pass


class Repo:
    """A thin wrapper over the git command line, for one repository."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if not (self.path / ".git").exists():
            raise GitError(f"{self.path} is not a git repository")
        self._blob_ids: dict[tuple[str, str], str | None] = {}

    def run(self, *args: str, check: bool = True) -> bytes:
        """Run git with `args`; raise GitError on failure if `check`."""
        proc = subprocess.run(["git", "-C", str(self.path), *args],
                              capture_output=True, check=False)
        if check and proc.returncode != 0:
            raise GitError(f"git {' '.join(args)}: {proc.stderr.decode(errors='replace').strip()}")
        return proc.stdout

    def text(self, *args: str) -> str:
        """Run git and decode its output as UTF-8."""
        return self.run(*args).decode("utf-8", errors="replace")

    def rev(self, name: str) -> str:
        """The full hash `name` resolves to."""
        return self.text("rev-parse", "--verify", name).strip()

    def blob_id(self, commit: str, path: str) -> str | None:
        """The blob of `path` at `commit`, or None if it does not exist there."""
        key = (commit, path)
        if key not in self._blob_ids:
            out = self.run("rev-parse", "--verify", "-q", f"{commit}:{path}", check=False)
            self._blob_ids[key] = out.decode().strip() or None
        return self._blob_ids[key]

    def blob(self, blob_id: str) -> bytes:
        """The bytes of a blob."""
        return self.run("cat-file", "blob", blob_id)


# --------------------------------------------------------------------------
# Step 1: fix commits

@dataclass(frozen=True)
class Fix:
    commit: str
    parent: str
    subject: str
    message: str
    files: tuple[tuple[str, str], ...]  # (path in parent, path in fix) of main .java files


def find_fixes(repo: Repo, rev: str = "HEAD", issue_re: re.Pattern[str] | None = None,
               max_fixes: int | None = None) -> Iterator[Fix]:
    """Yield fix commits that change main .java files, newest first, at most
    `max_fixes` of them (None: all).

    Merge commits are skipped (`--no-merges`), so every fix has one parent.
    """
    out = repo.text("log", "--no-merges", "--format=%x1e%H%x1f%P%x1f%B", rev)
    found = 0
    for record in out.split("\x1e")[1:]:
        commit, parents, message = record.split("\x1f", 2)
        message = message.strip()
        if not parents.strip() or not is_fix(message, issue_re):
            continue
        parent = parents.split()[0]
        files = changed_main_files(repo, parent, commit)
        if not files:
            continue
        yield Fix(commit, parent, message.splitlines()[0] if message else "", message, files)
        found += 1
        if max_fixes is not None and found >= max_fixes:
            return


def changed_main_files(repo: Repo, parent: str, commit: str) -> tuple[tuple[str, str], ...]:
    """(old path, new path) of the main .java files that existed before and changed."""
    out = repo.text("diff", "--name-status", "-M", "--no-color", parent, commit)
    files = []
    for line in out.splitlines():
        parts = line.split("\t")
        status = parts[0]
        if status.startswith(("M", "R")):
            old, new = (parts[1], parts[-1])
            if is_main_source(old):
                files.append((old, new))
    return tuple(files)


# --------------------------------------------------------------------------
# Step 2: the lines a fix deleted or modified

HUNK_RE = re.compile(r"@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")


def deleted_lines(diff_text: str) -> list[tuple[int, str]]:
    """(0-indexed old line, text) of every line a -U0 unified diff removes.

    A modified line appears as removed then added, so this covers both.
    A removed line whose text starts with "--" (such as `--i;`) shows as
    "---i;". Only rows before a file's first hunk are headers, so the parser
    tracks whether it is inside a hunk.
    """
    lines: list[tuple[int, str]] = []
    old_line = 0
    in_hunk = False
    for row in diff_text.split("\n"):
        if row.startswith("diff "):
            in_hunk = False
            continue
        hunk = HUNK_RE.match(row)
        if hunk:
            old_line = int(hunk.group(1)) - 1
            in_hunk = True
        elif in_hunk and row.startswith("-"):
            lines.append((old_line, row[1:]))
            old_line += 1
    return lines


def buggy_lines(repo: Repo, fix: Fix, old_path: str, new_path: str) -> list[tuple[int, str]]:
    """Traceable lines of `old_path` (in the fix's parent) that the fix removed or changed."""
    diff = repo.text("diff", "-U0", "-M", "--no-color", "--no-ext-diff", fix.parent, fix.commit,
                     "--", old_path, new_path)
    return [(line, text) for line, text in deleted_lines(diff) if is_traceable(text)]


# --------------------------------------------------------------------------
# Step 3: trace lines back with LHDiff

@dataclass
class Step:
    commit: str
    kind: str      # change_kind of the line at this commit
    path: str      # file path after the commit
    line: int      # 0-indexed line after the commit


@dataclass
class Trace:
    """Where one line of the fix's parent came from."""
    status: str = "unresolved"   # introduced | depth-limit | too-large | lost-at-gap | history-end
    bic: str = ""                # commit that introduced the line (LHDiff BIC)
    bic_path: str = ""
    bic_line: int = -1           # 0-indexed, in the BIC's version
    steps: list[Step] = field(default_factory=list)  # newest first, the BIC excluded

    @property
    def last_edit(self) -> Step | None:
        """The newest step that changed the line non-cosmetically, else None."""
        for step in self.steps:
            if step.kind == "modified":
                return step
        return None

    def kind_at(self, commit: str) -> str:
        """How the line changed at `commit`: a change kind, "origin" or "not-in-trace"."""
        if commit == self.bic:
            return "origin"
        for step in self.steps:
            if step.commit == commit:
                return step.kind
        return "not-in-trace"


@dataclass(frozen=True)
class LineMap:
    """LHDiff's result for one file pair, inverted: new line -> old line (-1 = none)."""
    old_of: array[int]
    split_olds: frozenset[int]


class Tracker:
    """Runs LHDiff on blob pairs, with an in-memory and an on-disk cache."""

    def __init__(self, repo: Repo, cache_dir: Path | None, max_file_lines: int,
                 backend: str = "difflib") -> None:
        self.repo = repo
        self.max_file_lines = max_file_lines
        self.backend = backend
        self.maps: dict[tuple[str, str], LineMap] = {}
        self.lines_cache: dict[str, list[str]] = {}
        self.calls = 0
        self.hits = 0
        self.seconds = 0.0
        self.tmp = tempfile.TemporaryDirectory(prefix="szz-")
        # The backend changes LHDiff's answers, so it is part of the cache key.
        self.cache_dir = (cache_dir / f"{pipeline_digest()}-{backend}" if cache_dir else None)
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def close(self) -> None:
        """Delete the temporary blob files."""
        self.tmp.cleanup()

    def _path(self, blob_id: str) -> str:
        path = Path(self.tmp.name) / f"{blob_id}.java"
        if not path.exists():
            path.write_bytes(git_numbered(self.repo.blob(blob_id)))
        return str(path)

    def _load(self, cached: Path) -> LineMap | None:
        """A cached LineMap, or None if the file is missing or unreadable."""
        try:
            data = json.loads(gzip.decompress(cached.read_bytes()))
            return LineMap(array("i", data["old_of"]), frozenset(data["split_olds"]))
        except FileNotFoundError:
            return None
        except (OSError, EOFError, ValueError, KeyError, TypeError):
            cached.unlink(missing_ok=True)  # a damaged entry (e.g. an interrupted write)
            return None

    @staticmethod
    def _store(cached: Path, result: LineMap) -> None:
        """Write atomically: a killed run leaves the old entry or none, never half a file."""
        data = gzip.compress(json.dumps(
            {"old_of": list(result.old_of), "split_olds": sorted(result.split_olds)}).encode())
        handle, temp = tempfile.mkstemp(dir=cached.parent, prefix=".tmp-")
        try:
            with os.fdopen(handle, "wb") as out:
                out.write(data)
            os.replace(temp, cached)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise

    def lines(self, blob_id: str) -> list[str]:
        """The lines of a blob (cached)."""
        if blob_id not in self.lines_cache:
            if len(self.lines_cache) > 64:
                self.lines_cache.clear()
            self.lines_cache[blob_id] = read_lines(self._path(blob_id))
        return self.lines_cache[blob_id]

    def line_map(self, old_blob: str, new_blob: str) -> LineMap:
        """LHDiff(old, new), inverted. Cached per blob pair."""
        key = (old_blob, new_blob)
        if key in self.maps:
            self.hits += 1
            return self.maps[key]
        cached = self.cache_dir / f"{old_blob}_{new_blob}.json.gz" if self.cache_dir else None
        loaded = self._load(cached) if cached else None
        if loaded is not None:
            result = loaded
            self.hits += 1
        else:
            start = time.perf_counter()
            mapping = lhdiff.run(self._path(old_blob), self._path(new_blob), backend=self.backend)
            self.seconds += time.perf_counter() - start
            self.calls += 1
            old_of = array("i", [-1]) * len(self.lines(new_blob))
            for old, news in mapping.items():
                for new in news:
                    old_of[new] = old
            result = LineMap(old_of, frozenset(o for o, ns in mapping.items() if len(ns) > 1))
            if cached:
                self._store(cached, result)
        self.maps[key] = result
        # Drop the temporary blob files of big pairs once mapped; lines stay cached.
        for blob in key:
            Path(self.tmp.name, f"{blob}.java").unlink(missing_ok=True)
        return result


#: Bump when the input given to LHDiff changes (e.g. `git_numbered`), to
#: invalidate the disk cache.
CACHE_FORMAT = "2"


def pipeline_digest() -> str:
    """Hash of the tracker's source, so a code change invalidates the disk cache."""
    digest = hashlib.sha256(CACHE_FORMAT.encode())
    here = Path(__file__).resolve().parent
    for name in ("preprocess.py", "similarity.py", "simhash.py", "resolve.py", "split.py",
                 "lhdiff.py"):
        digest.update((here / name).read_bytes())
    return digest.hexdigest()[:12]


def git_numbered(data: bytes) -> bytes:
    """`data` changed so that `read_lines` numbers its lines the way git does.

    git splits lines on LF only, but `read_lines` also splits on a lone CR.
    A stray CR inside a line would shift every later line by one between
    the fix's diff (git) and the tracker. Each line keeps a trailing CR
    (a CRLF line ending, which both treat the same); any other CR becomes
    a space, so the line count matches git's.
    """
    out = []
    for line in data.split(b"\n"):
        ending = b"\r" if line.endswith(b"\r") else b""
        body = line[:-1] if ending else line
        out.append(body.replace(b"\r", b" ") + ending)
    return b"\n".join(out)


@dataclass(frozen=True)
class Change:
    """One commit in a file's first-parent history."""
    commit: str
    parents: tuple[str, ...]
    status: str    # git's name-status letter: A, M, R100, ...
    before: str    # the file's path in the first parent
    after: str     # the file's path in the commit


def file_history(repo: Repo, start: str, path: str) -> list[Change]:
    """The commits that changed `path`, newest first, following renames.

    Walks first parents only (`--first-parent`): each commit is compared with
    its first parent, and consecutive commits in the list are consecutive
    versions of the file. Without it, `git log` lists commits from every
    branch by date, and a side-branch commit would be diffed against a
    parent that is not the next version in the list. Merges on the walked
    line are listed (compared with their first parent); `trace_lines`
    follows a line into a merge's other parents when it came from there.
    """
    out = repo.text("log", "--follow", "--first-parent", "--diff-merges=first-parent", "-M",
                    "--format=%x1e%H %P", "--name-status", start, "--", path)
    history = []
    for record in out.split("\x1e")[1:]:
        rows = [row for row in record.strip().split("\n") if row]
        commit, *parents = rows[0].split()
        status, before, after = "M", path, path
        for row in rows[1:]:
            parts = row.split("\t")
            status, before, after = parts[0], parts[1], parts[-1]
        history.append(Change(commit, tuple(parents), status, before, after))
        path = before
    return history


def trace_lines(tracker: Tracker, start: str, path: str, lines: Sequence[int],
                max_depth: int) -> dict[int, Trace]:
    """Trace 0-indexed `lines` of `path` at commit `start` back to the commits
    that introduced them. Returns one Trace per line.

    All lines of one file are walked together, so each commit pair is diffed
    once however many lines are traced. A line that a merge brought in from
    another parent is traced on into that parent's history (recursively, with
    the depth that is left).
    """
    repo = tracker.repo
    traces = {line: Trace() for line in lines}
    live = {line: line for line in lines}       # traced line -> its index in `current`
    current = repo.blob_id(start, path)
    if current is None:
        raise GitError(f"{path} does not exist at {start}")
    depth = 0

    def finish(status: str, commit: str = "", at_path: str = "") -> None:
        """End the trace of every live line with `status` (and BIC)."""
        for original, index in live.items():
            trace = traces[original]
            trace.status, trace.bic, trace.bic_path = status, commit, at_path
            trace.bic_line = index if commit else -1
        live.clear()

    for change in file_history(repo, start, path):
        commit, after = change.commit, change.after
        if not live:
            break
        if depth >= max_depth:
            finish("depth-limit")
            break
        newer = repo.blob_id(commit, after)
        if newer is None:
            finish("history-end")
            break
        if newer != current:
            # The version we hold is not this commit's result (for example a
            # rename git did not follow). Map our lines onto it first.
            if too_large(tracker, newer, current):
                finish("too-large")
                break
            gap = tracker.line_map(newer, current)
            for original in list(live):
                older = gap.old_of[live[original]]
                if older < 0:
                    traces[original].status = "lost-at-gap"
                    del live[original]
                else:
                    live[original] = older
            current = newer
        first = change.parents[0] if change.parents else ""
        older_blob = (None if change.status.startswith("A") or not first
                      else repo.blob_id(first, change.before))
        is_merge = len(change.parents) > 1
        if older_blob is None and not is_merge:
            finish("introduced", commit, after)  # the file was created here
            break
        # At a merge whose first parent lacks the file, every line is new
        # relative to it; merged_from looks for it in the other parents.
        if older_blob is not None and too_large(tracker, older_blob, newer):
            finish("too-large")
            break
        mapped = tracker.line_map(older_blob, newer) if older_blob is not None else None
        old_text = tracker.lines(older_blob) if older_blob is not None else []
        new_text = tracker.lines(newer)
        renames: frozenset[Swap] | None = None
        from_merge: dict[tuple[str, str, str], dict[int, int]] = {}  # parent -> line -> index
        for original in list(live):
            index = live[original]
            trace = traces[original]
            older = mapped.old_of[index] if mapped is not None else -1
            kind = ""
            if mapped is not None and older >= 0:
                if renames is None and swapped_identifiers(old_text[older], new_text[index]):
                    renames = consistent_renames(old_text, new_text, mapped.old_of)
                kind = change_kind(old_text[older], new_text[index], older in mapped.split_olds,
                                   renames or frozenset())
            if is_merge and kind != "same":
                # A merge: the line came from another parent if that parent had
                # it unchanged, changed only cosmetically while the first parent
                # had a real difference, or at all when the first parent lacks it.
                source = merged_from(tracker, change, newer, index, new_text)
                if source is not None and (
                        older < 0 or source[4] == "same"
                        or (kind == "modified" and source[4] in COSMETIC)):
                    parent, parent_path, parent_blob, parent_index, merge_kind = source
                    trace.steps.append(Step(commit, merge_kind, after, index))
                    from_merge.setdefault((parent, parent_path, parent_blob), {})[original] = (
                        parent_index)
                    del live[original]
                    continue
            if older < 0:
                trace.status, trace.bic, trace.bic_path, trace.bic_line = (
                    "introduced", commit, after, index)
                del live[original]
                continue
            trace.steps.append(Step(commit, kind, after, index))
            live[original] = older
        for (parent, parent_path, _), group in from_merge.items():
            if depth + 1 >= max_depth:
                for original in group:
                    traces[original].status = "depth-limit"
                continue
            sub = trace_lines(tracker, parent, parent_path, sorted(set(group.values())),
                              max_depth - depth - 1)
            for original, parent_index in group.items():
                found, trace = sub[parent_index], traces[original]
                trace.steps.extend(found.steps)
                trace.status, trace.bic = found.status, found.bic
                trace.bic_path, trace.bic_line = found.bic_path, found.bic_line
        if older_blob is None:   # a merge that added the file: nothing older on this line
            finish("introduced", commit, after)
            break
        current = older_blob
        depth += 1
    if live:
        finish("history-end")
    return traces


def merged_from(tracker: Tracker, change: Change, newer: str, index: int,
                new_text: Sequence[str]) -> tuple[str, str, str, int, str] | None:
    """Where a line of a merge came from, if not from its first parent.

    Returns (parent, the file's path there, its blob, the line's index there,
    change kind) for the first other parent whose version of the file has the
    line, else None.
    """
    for parent in change.parents[1:]:
        path = change.before
        blob = tracker.repo.blob_id(parent, path)
        if blob is None and change.after != path:
            path = change.after
            blob = tracker.repo.blob_id(parent, path)
        if blob == newer:   # the merge took this parent's version of the file as it was
            return parent, path, newer, index, "same"
        if blob is None or too_large(tracker, blob, newer):
            continue
        mapped = tracker.line_map(blob, newer)
        older = mapped.old_of[index]
        if older >= 0:
            old_text = tracker.lines(blob)
            renames = (consistent_renames(old_text, new_text, mapped.old_of)
                       if swapped_identifiers(old_text[older], new_text[index]) else frozenset())
            kind = change_kind(old_text[older], new_text[index], older in mapped.split_olds,
                               renames)
            return parent, path, blob, older, kind
    return None


def too_large(tracker: Tracker, *blobs: str) -> bool:
    """True if any of the blobs is longer than the tracker allows."""
    return any(len(tracker.lines(blob)) > tracker.max_file_lines for blob in blobs)


# --------------------------------------------------------------------------
# Step 4: plain SZZ with git blame

@dataclass(frozen=True)
class Blame:
    commit: str
    path: str
    line: int  # 0-indexed, in the blamed commit's version


def blame_lines(repo: Repo, commit: str, path: str) -> list[Blame]:
    """`git blame` of every line of `path` at `commit` (no -w, -M or -C: plain SZZ)."""
    out = repo.text("blame", "--line-porcelain", commit, "--", path)
    result: list[Blame] = []
    sha, orig, filename = "", 0, path
    for row in out.split("\n"):
        if row.startswith("\t"):
            result.append(Blame(sha, filename, orig - 1))
        elif re.match(r"[0-9a-f]{40} \d+ \d+", row):
            sha, orig_text = row.split()[:2]
            orig = int(orig_text)
        elif row.startswith("filename "):
            filename = row[len("filename "):]
    return result


# --------------------------------------------------------------------------
# Diff snippets for the manual check

def diff_snippet(repo: Repo, commit: str, path: str, line: int, context: int = 3) -> str:
    """The part of `commit`'s diff of `path` around new line `line` (0-indexed).

    The traced line is marked with ">>". Empty if the commit's diff of that
    path does not contain the line (for example a rename that git shows as a
    whole-file addition is still shown, but a pure move may show nothing).
    """
    if not commit:
        return ""
    # A merge is diffed against its first parent, as the trace compared it
    # (plain `git show` prints a combined diff the parser can't read).
    out = repo.text("show", "--format=", "--no-color", "--diff-merges=first-parent", "-U3",
                    commit, "--", path)
    rows: list[tuple[int, str]] = []   # (new line or -1, text)
    new_line = 0
    in_hunk = False   # "+++"/"---" are headers only before a file's first hunk
    for row in out.split("\n"):
        hunk = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", row)
        if row.startswith("diff "):
            in_hunk = False
        elif hunk:
            new_line = int(hunk.group(1)) - 1
            rows.append((-2, "..."))
            in_hunk = True
        elif in_hunk and row[:1] in (" ", "+"):
            rows.append((new_line, row))
            new_line += 1
        elif in_hunk and row.startswith("-"):
            rows.append((-1, row))
    target = next((i for i, (n, _) in enumerate(rows) if n == line), None)
    if target is None:
        return ""
    window = rows[max(0, target - context):target + context + 1]
    return "\n".join((">>" if i == target - max(0, target - context) else "  ") + text[:160]
                     for i, (_, text) in enumerate(window) if text != "...")


# --------------------------------------------------------------------------
# Running everything

@dataclass
class Row:
    """One buggy line of one fix, with LHDiff's and blame's answers.

    The primary LHDiff answer (`bic`) is the line's last real edit: the
    newest commit that changed it non-cosmetically, or the commit where it
    first appeared if it was never changed. `first_appeared` is the
    secondary answer.
    """
    fix: str
    fix_subject: str
    file: str
    line: int          # 1-indexed, in the fix's parent
    text: str
    trace: Trace
    blame: Blame

    @property
    def bic_location(self) -> tuple[str, str, int]:
        """(commit, path, 0-indexed line after it) of the primary answer."""
        step = self.trace.last_edit
        if step:
            return step.commit, step.path, step.line
        if self.trace.status == "introduced":
            return self.trace.bic, self.trace.bic_path, self.trace.bic_line
        return "", "", -1

    @property
    def bic(self) -> str:
        """The last real edit ("" if the trace stopped before finding one)."""
        return self.bic_location[0]

    @property
    def first_appeared(self) -> str:
        """The commit that introduced the line ("" if the trace stopped early)."""
        return self.trace.bic

    @property
    def blame_kind(self) -> str:
        """How the LHDiff trace saw the line change at blame's commit."""
        return self.trace.kind_at(self.blame.commit)


def analyse(repo: Repo, fixes: Iterable[Fix], tracker: Tracker, max_depth: int,
            max_fixes: int | None = None, log: bool = True,
            failures: list[str] | None = None
            ) -> tuple[list[Fix], list[Row], dict[str, int]]:
    """Trace the buggy lines of each fix until `max_fixes` fixes had some.

    A fix that only adds lines (or only changes comments, imports or braces)
    has nothing to trace. It is counted in "fixes_without_traceable_lines"
    and does not count towards `max_fixes`. A fix that fails (a git error,
    or LHDiff failing on one version) is counted in "fixes_failed", described
    in `failures`, and skipped, so one bad commit does not stop the run.
    """
    rows: list[Row] = []
    analysed: list[Fix] = []
    counts: Counter[str] = Counter()
    for fix in fixes:
        if max_fixes is not None and len(analysed) >= max_fixes:
            break
        counts["fix_commits_scanned"] += 1
        try:
            fix_rows = fix_lines(repo, fix, tracker, max_depth)
        except Exception as error:  # skip this fix, keep the rest of the run
            counts["fixes_failed"] += 1
            message = f"{fix.commit}: {type(error).__name__}: {error}"
            if failures is not None:
                failures.append(message)
            if log:
                print(f"szz.py: skipped fix {message}", file=sys.stderr, flush=True)
            continue
        if not fix_rows:
            counts["fixes_without_traceable_lines"] += 1
            continue
        analysed.append(fix)
        rows += fix_rows
        if log:
            print(f"[{len(analysed)}] {fix.commit[:10]} {fix.subject[:60]!r}: {len(fix_rows)} "
                  f"lines (lhdiff runs {tracker.calls}, cache hits {tracker.hits})", flush=True)
    counts["fixes_analysed"] = len(analysed)
    return analysed, rows, dict(counts)


def fix_lines(repo: Repo, fix: Fix, tracker: Tracker, max_depth: int) -> list[Row]:
    """The traced and blamed buggy lines of one fix ([] if it has none)."""
    rows: list[Row] = []
    for old_path, new_path in fix.files:
        lines = buggy_lines(repo, fix, old_path, new_path)
        if not lines:
            continue
        traces = trace_lines(tracker, fix.parent, old_path, [n for n, _ in lines], max_depth)
        blames = blame_lines(repo, fix.parent, old_path)
        for line, text in lines:
            rows.append(Row(fix.commit, fix.subject, old_path, line + 1, text.strip(),
                            traces[line], blames[line]))
    return rows


def short(commit: str) -> str:
    """A commit hash shortened to 10 characters."""
    return commit[:10]


LINE_FIELDS = ["fix", "fix_subject", "file", "line", "text", "bic", "bic_first_appeared",
               "blame_bic", "agree", "agree_first_appeared", "blame_kind", "trace_status",
               "trace_steps", "changes"]


def line_record(row: Row) -> dict[str, object]:
    """One row of lines.csv for a traced line."""
    return {
        "fix": row.fix, "fix_subject": row.fix_subject, "file": row.file, "line": row.line,
        "text": row.text, "bic": row.bic, "bic_first_appeared": row.first_appeared,
        "blame_bic": row.blame.commit,
        "agree": row.bic == row.blame.commit,
        "agree_first_appeared": row.first_appeared == row.blame.commit,
        "blame_kind": row.blame_kind, "trace_status": row.trace.status,
        "trace_steps": len(row.trace.steps) + (1 if row.trace.bic else 0),
        "changes": " ".join(f"{short(s.commit)}:{s.kind}" for s in row.trace.steps
                            if s.kind != "same"),
    }


def summarise(rows: list[Row], counts: dict[str, int]) -> dict[str, object]:
    """The counts for summary.json. "agree", "disagree" and the cosmetic counts
    use the primary answer (last real edit); "*_first_appeared" the secondary."""
    resolved = [r for r in rows if r.bic]
    disagree = [r for r in resolved if r.bic != r.blame.commit]
    first = [r for r in rows if r.trace.status == "introduced"]
    first_disagree = [r for r in first if r.first_appeared != r.blame.commit]
    return {
        **counts,
        "fixes_with_lines": len({r.fix for r in rows}),
        "lines_traced": len(rows),
        "lines_resolved": len(resolved),
        "lines_resolved_first_appeared": len(first),
        "unresolved_by_status": dict(Counter(r.trace.status for r in rows if not r.bic)),
        "bics": len({r.bic for r in resolved}),
        "bics_first_appeared": len({r.first_appeared for r in first}),
        "bics_blame": len({r.blame.commit for r in rows}),
        "agree": len(resolved) - len(disagree),
        "disagree": len(disagree),
        "disagree_by_blame_kind": dict(Counter(r.blame_kind for r in disagree)),
        "blame_stopped_at_cosmetic_change": sum(r.blame_kind in COSMETIC for r in disagree),
        "agree_first_appeared": len(first) - len(first_disagree),
        "disagree_first_appeared": len(first_disagree),
        "disagree_first_appeared_by_blame_kind": dict(Counter(r.blame_kind
                                                              for r in first_disagree)),
        "mean_steps": (round(sum(len(r.trace.steps) + 1 for r in first) / len(first), 2)
                       if first else 0),
        "max_steps": max((len(r.trace.steps) + 1 for r in first), default=0),
    }


MANUAL_FIELDS = ["fix_hash", "fix_message", "file", "line", "line_text", "lhdiff_bic",
                 "lhdiff_first_appeared", "blame_bic", "lhdiff_bic_diff", "blame_bic_diff",
                 "ai_assessment", "ai_reason"]
#: Written by hand (an AI-assisted assessment, preliminary and not
#: human-verified), never by this script: a rerun copies them over unchanged.
KEPT_FIELDS = ("ai_assessment", "ai_reason")
Key = tuple[str, str, str]  # (fix hash, file, 1-indexed line)


def manual_record(repo: Repo, row: Row) -> dict[str, str]:
    """The computed columns of manual_check.csv for one row."""
    commit, path, line = row.bic_location
    return {
        "fix_hash": row.fix, "fix_message": row.fix_subject, "file": row.file,
        "line": str(row.line), "line_text": row.text, "lhdiff_bic": row.bic,
        "lhdiff_first_appeared": row.first_appeared, "blame_bic": row.blame.commit,
        "lhdiff_bic_diff": diff_snippet(repo, commit, path, line),
        "blame_bic_diff": diff_snippet(repo, row.blame.commit, row.blame.path, row.blame.line),
    }


def write_manual_check(repo: Repo, rows: list[Row], path: Path, size: int, seed: int,
                       resample: bool = False) -> tuple[int, int]:
    """Write the sample of rows to assess. Returns (rows kept, rows drawn).

    The sample is frozen: once `path` exists, a rerun keeps exactly its rows
    (recomputing their LHDiff and blame columns when the run still has them,
    else leaving them as they were), whatever the other settings. With
    `resample`, a new seeded sample is drawn instead. The assessment columns
    (KEPT_FIELDS) are never written by this function, only carried over for
    rows that stay in the sample.
    """
    previous: list[dict[str, str]] = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as handle:
            previous = list(csv.DictReader(handle))
    by_key = {(r.fix, r.file, str(r.line)): r for r in rows}

    def key(record: dict[str, str]) -> Key:
        """The (fix, file, line) key of a manual_check.csv record."""
        return record.get("fix_hash", ""), record.get("file", ""), record.get("line", "")

    if previous and not resample:
        keys = [key(old) for old in previous]
        drawn = 0
    else:
        sample = random.Random(seed).sample(rows, min(size, len(rows)))
        keys = [(r.fix, r.file, str(r.line)) for r in sample]
        drawn = len(keys)
    old_by_key = {key(old): old for old in previous}
    # Build every record first (this runs git), then replace the file in one
    # step, so a failure or Ctrl-C part way leaves the old file intact.
    records = []
    for k in keys:
        old = old_by_key.get(k, {})
        row = by_key.get(k)
        record = manual_record(repo, row) if row else {f: old.get(f, "") for f in MANUAL_FIELDS}
        for name in KEPT_FIELDS:
            record[name] = old.get(name, "")
        records.append(record)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=MANUAL_FIELDS, lineterminator="\n",
                                    extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return len(keys) - drawn, drawn


def examples(repo: Repo, rows: list[Row], limit: int = 10) -> list[dict[str, str]]:
    """Disagreements where blame stopped at a cosmetic change and LHDiff went on."""
    out = []
    for row in rows:
        if not row.bic or row.bic == row.blame.commit or row.blame_kind not in COSMETIC:
            continue
        commit, path, line = row.bic_location
        out.append({"fix": row.fix, "file": row.file, "line": str(row.line), "text": row.text,
                    "blame_bic": row.blame.commit, "blame_kind": row.blame_kind,
                    "bic": row.bic, "bic_first_appeared": row.first_appeared,
                    "blame_diff": diff_snippet(repo, row.blame.commit, row.blame.path,
                                               row.blame.line),
                    "bic_diff": diff_snippet(repo, commit, path, line)})
        if len(out) >= limit:
            break
    return out


def record_runtime(path: Path, this_run: dict[str, float]) -> dict[str, object]:
    """The runtime block for summary.json: this run, plus the latest cold- and
    warm-cache runs.

    A run that called LHDiff at all is recorded as `cold_cache` (it had to
    compute results); one served entirely from the on-disk cache is
    `warm_cache`. The other kind is carried over from the existing
    summary.json at `path`, so both figures survive a rerun.
    """
    previous: dict[str, object] = {}
    if path.exists():
        try:
            old = json.loads(path.read_text(encoding="utf-8")).get("runtime", {})
            previous = old if isinstance(old, dict) else {}
        except (OSError, ValueError):
            previous = {}
    kind = "cold_cache" if this_run["lhdiff_runs"] else "warm_cache"
    runtime: dict[str, object] = {"this_run": {**this_run, "cache": kind.split("_")[0]}}
    for name in ("cold_cache", "warm_cache"):
        if name == kind:
            runtime[name] = dict(this_run)
        elif isinstance(previous.get(name), dict):
            runtime[name] = previous[name]
    return runtime


def main(argv: list[str] | None = None) -> int:
    """Command line: run SZZ on a repository and write the results."""
    parser = argparse.ArgumentParser(description="SZZ with LHDiff in place of git blame.")
    parser.add_argument("--repo", required=True, type=Path, help="git repository to analyse")
    parser.add_argument("--rev", default="HEAD", help="where to start looking for fixes")
    parser.add_argument("--max-fixes", type=int, default=50,
                        help="stop after this many fixes with lines to trace")
    parser.add_argument("--max-depth", type=int, default=300,
                        help="most history steps per line")
    parser.add_argument("--max-file-lines", type=int, default=12000,
                        help="skip file versions longer than this")
    parser.add_argument("--issue-pattern", default=DEFAULT_ISSUE_PATTERN,
                        help="regex for issue IDs; '' to match keywords only")
    parser.add_argument("--out", type=Path, default=Path("results/szz"))
    parser.add_argument("--cache-dir", type=Path, default=None,
                        help="on-disk LHDiff cache (default: .szz-cache next to the repo)")
    parser.add_argument("--sample", type=int, default=25, help="rows in manual_check.csv")
    parser.add_argument("--seed", type=int, default=3110)
    parser.add_argument("--resample", action="store_true",
                        help="draw a new manual_check.csv sample; without it an existing "
                             "sample is kept as it is")
    args = parser.parse_args(argv)

    try:
        repo = Repo(args.repo)
        head = repo.rev(args.rev)
    except GitError as error:
        print(f"szz.py: {error}", file=sys.stderr)
        return 2
    issue_re = re.compile(args.issue_pattern) if args.issue_pattern else None
    cache_dir = args.cache_dir or args.repo.resolve().parent / ".szz-cache"
    tracker = Tracker(repo, cache_dir, args.max_file_lines)
    failures: list[str] = []
    start = time.perf_counter()
    try:
        fixes, rows, counts = analyse(repo, find_fixes(repo, head, issue_re), tracker,
                                      args.max_depth, args.max_fixes, failures=failures)
        args.out.mkdir(parents=True, exist_ok=True)
        with (args.out / "lines.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=LINE_FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(line_record(row) for row in rows)
        with (args.out / "fixes.csv").open("w", newline="", encoding="utf-8") as handle:
            table = csv.writer(handle, lineterminator="\n")
            table.writerow(["fix", "subject", "files", "lines", "bics", "bics_first_appeared",
                            "blame_bics", "lines_agreeing"])
            for fix in fixes:
                mine = [r for r in rows if r.fix == fix.commit]
                table.writerow([fix.commit, fix.subject, " ".join(new for _, new in fix.files),
                                len(mine),
                                " ".join(sorted({short(r.bic) for r in mine if r.bic})),
                                " ".join(sorted({short(r.first_appeared) for r in mine
                                                 if r.first_appeared})),
                                " ".join(sorted({short(r.blame.commit) for r in mine})),
                                sum(r.bic == r.blame.commit for r in mine)])
        kept, drawn = write_manual_check(repo, rows, args.out / "manual_check.csv", args.sample,
                                         args.seed, args.resample)
        summary = summarise(rows, counts)
        summary["failures"] = failures
        summary["examples"] = examples(repo, rows)
    except GitError as error:
        print(f"szz.py: {error}", file=sys.stderr)
        return 2
    finally:
        tracker.close()
    elapsed = time.perf_counter() - start
    summary["settings"] = {
        "repo": args.repo.name, "rev": head, "max_fixes": args.max_fixes,
        "max_depth": args.max_depth, "max_file_lines": args.max_file_lines,
        "issue_pattern": args.issue_pattern, "lhdiff_backend": tracker.backend,
        "lhdiff_threshold": lhdiff.DEFAULT_THRESHOLD, "sample": args.sample, "seed": args.seed,
        "history": "first parent; lines a merge took from another parent are followed there",
    }
    this_run = {"seconds": round(elapsed, 1), "lhdiff_runs": tracker.calls,
                "lhdiff_seconds": round(tracker.seconds, 1), "cache_hits": tracker.hits}
    summary["runtime"] = record_runtime(args.out / "summary.json", this_run)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for name in ("fix_commits_scanned", "fixes_without_traceable_lines", "fixes_failed",
                 "fixes_analysed", "lines_traced", "lines_resolved", "bics", "bics_blame",
                 "agree", "disagree", "blame_stopped_at_cosmetic_change",
                 "agree_first_appeared"):
        print(f"{name}: {summary.get(name, 0)}")
    print(f"runtime: {elapsed:.1f} s ({tracker.calls} LHDiff runs, {tracker.hits} cache hits)")
    print(f"manual_check.csv: {kept} rows kept, {drawn} newly drawn")
    print(f"Wrote {args.out}/lines.csv, fixes.csv, summary.json, manual_check.csv")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
