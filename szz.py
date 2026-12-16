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
3. `trace_lines`: walk `git log --follow` from the fix's parent. At each
   commit C, run LHDiff on (file at C's parent, file at C) and invert the
   mapping. A line that no older line maps to was introduced by C: that is
   the LHDiff BIC. The trace also records how the line changed at each step
   (whitespace, rename, split or a real modification), which gives a second
   answer, the last commit that changed the line non-cosmetically.
4. `blame_lines`: plain SZZ with `git blame` on the fix's parent, for the
   same lines.

Usage:
    python3 szz.py --repo work/commons-lang --max-fixes 50 --out results/szz/

Writes lines.csv (one row per traced line), fixes.csv (one row per fix),
summary.json (the counts) and manual_check.csv (a random sample to check by
hand; existing assessments and verdicts in it are kept on a rerun).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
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


def change_kind(old: str, new: str, split: bool = False) -> str:
    """Classify how `old` became `new`.

    Returns "split" if the old line became several new lines, "same" if the
    text is identical, "whitespace" if only whitespace differs, "final" if
    only `final` modifiers were added or removed (a common mass clean-up),
    "rename" if only identifiers differ (same tokens otherwise), and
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
    if len(a) == len(b):
        diffs = [(x, y) for x, y in zip(a, b) if x != y]
        if diffs and all(IDENTIFIER_RE.fullmatch(x) and IDENTIFIER_RE.fullmatch(y)
                         and x not in JAVA_KEYWORDS and y not in JAVA_KEYWORDS
                         for x, y in diffs):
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
        proc = subprocess.run(["git", "-C", str(self.path), *args],
                              capture_output=True, check=False)
        if check and proc.returncode != 0:
            raise GitError(f"git {' '.join(args)}: {proc.stderr.decode(errors='replace').strip()}")
        return proc.stdout

    def text(self, *args: str) -> str:
        return self.run(*args).decode("utf-8", errors="replace")

    def rev(self, name: str) -> str:
        return self.text("rev-parse", "--verify", name).strip()

    def blob_id(self, commit: str, path: str) -> str | None:
        """The blob of `path` at `commit`, or None if it does not exist there."""
        key = (commit, path)
        if key not in self._blob_ids:
            out = self.run("rev-parse", "--verify", "-q", f"{commit}:{path}", check=False)
            self._blob_ids[key] = out.decode().strip() or None
        return self._blob_ids[key]

    def blob(self, blob_id: str) -> bytes:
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
    """
    lines: list[tuple[int, str]] = []
    old_line = 0
    for row in diff_text.split("\n"):
        hunk = HUNK_RE.match(row)
        if hunk:
            old_line = int(hunk.group(1)) - 1
        elif row.startswith("-") and not row.startswith("---"):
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
        self.cache_dir = cache_dir / pipeline_digest() if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def close(self) -> None:
        self.tmp.cleanup()

    def _path(self, blob_id: str) -> str:
        path = Path(self.tmp.name) / f"{blob_id}.java"
        if not path.exists():
            path.write_bytes(self.repo.blob(blob_id))
        return str(path)

    def lines(self, blob_id: str) -> list[str]:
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
        if cached and cached.exists():
            data = json.loads(gzip.decompress(cached.read_bytes()))
            result = LineMap(array("i", data["old_of"]), frozenset(data["split_olds"]))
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
                cached.write_bytes(gzip.compress(json.dumps(
                    {"old_of": list(old_of), "split_olds": sorted(result.split_olds)}).encode()))
        self.maps[key] = result
        # Drop the temporary blob files of big pairs once mapped; lines stay cached.
        for blob in key:
            Path(self.tmp.name, f"{blob}.java").unlink(missing_ok=True)
        return result


def pipeline_digest() -> str:
    """Hash of the tracker's source, so a code change invalidates the disk cache."""
    digest = hashlib.sha256()
    here = Path(__file__).resolve().parent
    for name in ("preprocess.py", "similarity.py", "simhash.py", "resolve.py", "split.py",
                 "lhdiff.py"):
        digest.update((here / name).read_bytes())
    return digest.hexdigest()[:12]


def file_history(repo: Repo, start: str, path: str) -> list[tuple[str, str, str, str]]:
    """(commit, status, path before, path after) for each commit that changed
    `path`, newest first, following renames (`git log --follow`)."""
    out = repo.text("log", "--follow", "-M", "--format=%x1e%H", "--name-status", start, "--", path)
    history = []
    for record in out.split("\x1e")[1:]:
        rows = [row for row in record.strip().split("\n") if row]
        commit = rows[0]
        status, before, after = "M", path, path
        for row in rows[1:]:
            parts = row.split("\t")
            status, before, after = parts[0], parts[1], parts[-1]
        history.append((commit, status, before, after))
        path = before
    return history


def trace_lines(tracker: Tracker, start: str, path: str, lines: Sequence[int],
                max_depth: int) -> dict[int, Trace]:
    """Trace 0-indexed `lines` of `path` at commit `start` back to the commits
    that introduced them. Returns one Trace per line.

    All lines of one file are walked together, so each commit pair is diffed
    once however many lines are traced.
    """
    repo = tracker.repo
    traces = {line: Trace() for line in lines}
    live = {line: line for line in lines}       # traced line -> its index in `current`
    current = repo.blob_id(start, path)
    if current is None:
        raise GitError(f"{path} does not exist at {start}")
    depth = 0

    def finish(status: str, commit: str = "", at_path: str = "") -> None:
        for original, index in live.items():
            trace = traces[original]
            trace.status, trace.bic, trace.bic_path = status, commit, at_path
            trace.bic_line = index if commit else -1
        live.clear()

    for commit, status, before, after in file_history(repo, start, path):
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
            # The version we hold is not this commit's result (a merge in
            # between). Map our lines onto it first.
            if too_large(tracker, newer, current):
                finish("too-large")
                break
            gap = tracker.line_map(newer, current)
            for original in list(live):
                older = gap.old_of[live[original]]
                if older < 0:
                    trace = traces[original]
                    trace.status = "lost-at-gap"
                    del live[original]
                else:
                    live[original] = older
            current = newer
        older_blob = None if status.startswith("A") else repo.blob_id(f"{commit}^", before)
        if older_blob is None:
            finish("introduced", commit, after)  # the file was created here
            break
        if too_large(tracker, older_blob, newer):
            finish("too-large")
            break
        mapped = tracker.line_map(older_blob, newer)
        old_text, new_text = tracker.lines(older_blob), tracker.lines(newer)
        for original in list(live):
            index = live[original]
            trace = traces[original]
            older = mapped.old_of[index]
            if older < 0:
                trace.status, trace.bic, trace.bic_path, trace.bic_line = (
                    "introduced", commit, after, index)
                del live[original]
                continue
            kind = change_kind(old_text[older], new_text[index], older in mapped.split_olds)
            trace.steps.append(Step(commit, kind, after, index))
            live[original] = older
        current = older_blob
        depth += 1
    if live:
        finish("history-end")
    return traces


def too_large(tracker: Tracker, *blobs: str) -> bool:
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
    out = repo.text("show", "--format=", "--no-color", "-U3", commit, "--", path)
    rows: list[tuple[int, str]] = []   # (new line or -1, text)
    new_line = 0
    for row in out.split("\n"):
        hunk = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", row)
        if hunk:
            new_line = int(hunk.group(1)) - 1
            rows.append((-2, "..."))
        elif row[:1] in (" ", "+") and not row.startswith("+++"):
            rows.append((new_line, row))
            new_line += 1
        elif row.startswith("-") and not row.startswith("---"):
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
    fix: str
    fix_subject: str
    file: str
    line: int          # 1-indexed, in the fix's parent
    text: str
    trace: Trace
    blame: Blame

    @property
    def last_edit(self) -> str:
        step = self.trace.last_edit
        return step.commit if step else self.trace.bic

    @property
    def blame_kind(self) -> str:
        return self.trace.kind_at(self.blame.commit)


def analyse(repo: Repo, fixes: Iterable[Fix], tracker: Tracker, max_depth: int,
            max_fixes: int | None = None, log: bool = True
            ) -> tuple[list[Fix], list[Row], dict[str, int]]:
    """Trace the buggy lines of each fix until `max_fixes` fixes had some.

    A fix that only adds lines (or only changes comments, imports or braces)
    has nothing to trace. It is counted in "fixes_without_traceable_lines"
    and does not count towards `max_fixes`.
    """
    rows: list[Row] = []
    analysed: list[Fix] = []
    counts: Counter[str] = Counter()
    for fix in fixes:
        if max_fixes is not None and len(analysed) >= max_fixes:
            break
        counts["fix_commits_scanned"] += 1
        work = [(old, new, lines) for old, new in fix.files
                if (lines := buggy_lines(repo, fix, old, new))]
        if not work:
            counts["fixes_without_traceable_lines"] += 1
            continue
        analysed.append(fix)
        fix_rows = 0
        for old_path, new_path, lines in work:
            traces = trace_lines(tracker, fix.parent, old_path, [n for n, _ in lines], max_depth)
            blames = blame_lines(repo, fix.parent, old_path)
            for line, text in lines:
                rows.append(Row(fix.commit, fix.subject, old_path, line + 1, text.strip(),
                                traces[line], blames[line]))
                fix_rows += 1
        if log:
            print(f"[{len(analysed)}] {fix.commit[:10]} {fix.subject[:60]!r}: {fix_rows} lines "
                  f"(lhdiff runs {tracker.calls}, cache hits {tracker.hits})", flush=True)
    counts["fixes_analysed"] = len(analysed)
    return analysed, rows, dict(counts)


def short(commit: str) -> str:
    return commit[:10]


LINE_FIELDS = ["fix", "fix_subject", "file", "line", "text", "lhdiff_bic", "lhdiff_status",
               "lhdiff_steps", "lhdiff_last_edit", "blame_bic", "agree", "agree_last_edit",
               "blame_kind", "changes"]


def line_record(row: Row) -> dict[str, object]:
    return {
        "fix": row.fix, "fix_subject": row.fix_subject, "file": row.file, "line": row.line,
        "text": row.text, "lhdiff_bic": row.trace.bic, "lhdiff_status": row.trace.status,
        "lhdiff_steps": len(row.trace.steps) + (1 if row.trace.bic else 0),
        "lhdiff_last_edit": row.last_edit, "blame_bic": row.blame.commit,
        "agree": row.trace.bic == row.blame.commit,
        "agree_last_edit": row.last_edit == row.blame.commit,
        "blame_kind": row.blame_kind,
        "changes": " ".join(f"{short(s.commit)}:{s.kind}" for s in row.trace.steps
                            if s.kind != "same"),
    }


def summarise(rows: list[Row], counts: dict[str, int]) -> dict[str, object]:
    resolved = [r for r in rows if r.trace.status == "introduced"]
    disagree = [r for r in resolved if r.trace.bic != r.blame.commit]
    kinds = Counter(r.blame_kind for r in disagree)
    cosmetic = [r for r in disagree if r.blame_kind in COSMETIC]
    return {
        **counts,
        "fixes_with_lines": len({r.fix for r in rows}),
        "lines_traced": len(rows),
        "lines_resolved": len(resolved),
        "unresolved_by_status": dict(Counter(r.trace.status for r in rows
                                             if r.trace.status != "introduced")),
        "bics_lhdiff": len({r.trace.bic for r in resolved}),
        "bics_lhdiff_last_edit": len({r.last_edit for r in resolved}),
        "bics_blame": len({r.blame.commit for r in rows}),
        "agree": sum(r.trace.bic == r.blame.commit for r in resolved),
        "agree_last_edit": sum(r.last_edit == r.blame.commit for r in resolved),
        "disagree": len(disagree),
        "disagree_by_blame_kind": dict(kinds),
        "blame_stopped_at_cosmetic_change": len(cosmetic),
        "mean_steps": (round(sum(len(r.trace.steps) + 1 for r in resolved) / len(resolved), 2)
                       if resolved else 0),
        "max_steps": max((len(r.trace.steps) + 1 for r in resolved), default=0),
    }


MANUAL_FIELDS = ["fix_hash", "fix_message", "file", "line", "line_text", "lhdiff_bic",
                 "blame_bic", "lhdiff_bic_diff", "blame_bic_diff", "claude_assessment",
                 "claude_reason", "human_verdict", "notes"]
KEPT_FIELDS = ("claude_assessment", "claude_reason", "human_verdict", "notes")


def write_manual_check(repo: Repo, rows: list[Row], path: Path, size: int, seed: int) -> None:
    """A seeded random sample of rows for checking by hand.

    Assessments and verdicts already in `path` are kept for rows that are
    sampled again, so a rerun never erases the group's work.
    """
    previous: dict[tuple[str, str, str], dict[str, str]] = {}
    if path.exists():
        with path.open(newline="", encoding="utf-8") as handle:
            for old in csv.DictReader(handle):
                previous[(old["fix_hash"], old["file"], old["line"])] = old
    sample = random.Random(seed).sample(rows, min(size, len(rows)))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANUAL_FIELDS, lineterminator="\n")
        writer.writeheader()
        for row in sample:
            record = {
                "fix_hash": row.fix, "fix_message": row.fix_subject, "file": row.file,
                "line": str(row.line), "line_text": row.text, "lhdiff_bic": row.trace.bic,
                "blame_bic": row.blame.commit,
                "lhdiff_bic_diff": diff_snippet(repo, row.trace.bic, row.trace.bic_path,
                                                row.trace.bic_line),
                "blame_bic_diff": diff_snippet(repo, row.blame.commit, row.blame.path,
                                               row.blame.line),
            }
            kept = previous.get((row.fix, row.file, str(row.line)), {})
            for name in KEPT_FIELDS:
                record[name] = kept.get(name, "")
            writer.writerow(record)


def examples(repo: Repo, rows: list[Row], limit: int = 10) -> list[dict[str, str]]:
    """Disagreements where blame stopped at a cosmetic change and LHDiff went on."""
    out = []
    for row in rows:
        if row.trace.status != "introduced" or row.trace.bic == row.blame.commit:
            continue
        if row.blame_kind not in COSMETIC:
            continue
        out.append({"fix": row.fix, "file": row.file, "line": str(row.line), "text": row.text,
                    "blame_bic": row.blame.commit, "blame_kind": row.blame_kind,
                    "lhdiff_bic": row.trace.bic, "lhdiff_last_edit": row.last_edit,
                    "blame_diff": diff_snippet(repo, row.blame.commit, row.blame.path,
                                               row.blame.line),
                    "lhdiff_diff": diff_snippet(repo, row.trace.bic, row.trace.bic_path,
                                                row.trace.bic_line)})
        if len(out) >= limit:
            break
    return out


def main(argv: list[str] | None = None) -> int:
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
    start = time.perf_counter()
    try:
        fixes, rows, counts = analyse(repo, find_fixes(repo, head, issue_re), tracker,
                                      args.max_depth, args.max_fixes)
        args.out.mkdir(parents=True, exist_ok=True)
        with (args.out / "lines.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=LINE_FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(line_record(row) for row in rows)
        with (args.out / "fixes.csv").open("w", newline="", encoding="utf-8") as handle:
            table = csv.writer(handle, lineterminator="\n")
            table.writerow(["fix", "subject", "files", "lines", "lhdiff_bics", "blame_bics",
                             "lines_agreeing"])
            for fix in fixes:
                mine = [r for r in rows if r.fix == fix.commit]
                table.writerow([fix.commit, fix.subject, " ".join(new for _, new in fix.files),
                                 len(mine), " ".join(sorted({short(r.trace.bic) for r in mine
                                                              if r.trace.bic})),
                                 " ".join(sorted({short(r.blame.commit) for r in mine})),
                                 sum(r.trace.bic == r.blame.commit for r in mine)])
        write_manual_check(repo, rows, args.out / "manual_check.csv", args.sample, args.seed)
        summary = summarise(rows, counts)
        summary["examples"] = examples(repo, rows)
    finally:
        tracker.close()
    elapsed = time.perf_counter() - start
    summary["settings"] = {
        "repo": args.repo.name, "rev": head, "max_fixes": args.max_fixes,
        "max_depth": args.max_depth, "max_file_lines": args.max_file_lines,
        "issue_pattern": args.issue_pattern, "lhdiff_backend": tracker.backend,
        "lhdiff_threshold": lhdiff.DEFAULT_THRESHOLD, "sample": args.sample, "seed": args.seed,
    }
    summary["runtime"] = {"seconds": round(elapsed, 1), "lhdiff_runs": tracker.calls,
                          "lhdiff_seconds": round(tracker.seconds, 1),
                          "cache_hits": tracker.hits}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for key in ("fix_commits_scanned", "fixes_without_traceable_lines", "fixes_analysed", "lines_traced", "lines_resolved",
                "bics_lhdiff", "bics_blame", "agree", "agree_last_edit", "disagree",
                "blame_stopped_at_cosmetic_change"):
        print(f"{key}: {summary.get(key, 0)}")
    print(f"runtime: {elapsed:.1f} s ({tracker.calls} LHDiff runs, {tracker.hits} cache hits)")
    print(f"Wrote {args.out}/lines.csv, fixes.csv, summary.json, manual_check.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
