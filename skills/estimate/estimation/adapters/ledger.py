"""The superpowers execution ledger (`<worktree>/.superpowers/sdd/<workspace>/progress.md`): which units it records as complete, with
what commit range, and which commits follow the last range. A ledger lives in the worktree that ran the plan and is deleted after the
final review, so one that is missing is silent; one that names a range git does not hold becomes a `missing` line. The ledgers sit
outside the tracked project files, so they are read straight from disk, never through the project, and only when their real path lies
under the worktree root."""
import os
import posixpath
import re
from dataclasses import dataclass
from typing import NamedTuple

from estimation.adapters.globs import Glob, glob_root
from estimation.adapters.markdown import scan
from estimation.adapters.profiles import LEDGER_GROUPS, OWNER_PLAN_PATH
from estimation.errors import EstimateError
from estimation.line_kinds import VENDORED_SEGMENTS

LEDGER_HASH = re.compile(r"^[0-9a-f]{7,64}$")
LEDGER_HEADER_PREFIX = "# SDD ledger — plan:"
PLAN_PATH_FILE = "plan-path"
PLAN_PATH_LIMIT = 4096  # the longest path a marker may hold
SKIPPED_FOLDERS = frozenset((".git",)) | VENDORED_SEGMENTS
UNREADABLE = "%s: cannot read the ledger: %s"
UNCLOSED_FENCE = "%s: an unclosed code fence from line %d hides the rest of the ledger"
RANGE_UNREADABLE = "%s: task %s: %s"
CANDIDATES_UNREADABLE = "%s: commits after the last task: %s"
ROOTS_UNREADABLE = "worktrees: %s"


@dataclass(frozen=True)
class Found:
    """One ledger file: where it is, the worktree root it lies in and its text."""
    root: str
    relative: str   # root-relative, with `/`
    folder: str     # the real folder of the file
    text: str


class LedgerEntry(NamedTuple):
    """One ledger line: the unit it records as complete and the commit range of its task."""
    unit: str
    base: str
    head: str


@dataclass(frozen=True)
class Progress:
    recorded: frozenset[tuple[str, str]]  # (plan document, unit id) of every unit a ledger of that plan records as complete
    commits: tuple[str, ...]       # the union of their ranges, oldest first
    candidates: tuple[str, ...]    # the commits from each ledger's last range head to the HEAD of its worktree, not claimed
    missing: tuple[str, ...]


def read_ledger(text, pattern):
    """The `LedgerEntry` of every ledger line (outside fenced code) that matches `pattern` (groups: id, base, head), in file order; a
    line with no id or whose hashes are absent or not `LEDGER_HASH` is no ledger line. A unit named twice has two entries."""
    matcher = re.compile(pattern)
    entries = []
    for line in scan(text).lines:
        found = matcher.search(line.text)
        if not found:
            continue
        unit, base, head = found.groups()[:LEDGER_GROUPS]
        if unit and all(value and LEDGER_HASH.match(value) for value in (base, head)):
            entries.append(LedgerEntry(unit, base, head))
    return entries


def _inside(path, base):
    base = base.rstrip("/")
    return path[len(base) + 1:] if path.startswith(base + "/") else None


def _normalized(raw, worktree_root, project_root):
    """The path a ledger names for its plan, as a project-relative string: a relative value is relative to the worktree root, an absolute
    one inside the worktree or project root is made relative to it, one outside both stays absolute. Strings only: a worktree's copy of the
    plan is never a real path of the main checkout."""
    value = posixpath.normpath(raw.strip() or ".")
    if not posixpath.isabs(value):
        return value
    for base in (worktree_root, project_root):
        relative = _inside(value, posixpath.normpath(base.replace(os.sep, "/")))
        if relative is not None:
            return relative
    return value


def owned_plan(raw, worktree_root, project_root, plan_docs):
    """The one of the project-relative `plan_docs` that the owner value `raw` of a ledger names, else None."""
    named = _normalized(raw, worktree_root, project_root)
    return next((path for path in plan_docs if posixpath.normpath(path) == named), None)


def _first_line(text):
    return next(iter(text.splitlines()), "")


def _real_file(path, real_root):
    """The real path of `path` when it is a regular file whose real path lies under `real_root` (a link out of it, a pipe or a device
    is not), else None."""
    real = os.path.realpath(path)
    if os.path.commonpath([real, real_root]) != real_root or not os.path.isfile(real):
        return None
    return real


def _marker(folder, real_root):
    """The first line of the `plan-path` file of a ledger folder; empty when there is none, it is no regular file inside the worktree
    or it cannot be read."""
    real = _real_file(os.path.join(folder, PLAN_PATH_FILE), real_root)
    if real is None:
        return ""
    try:
        with open(real, encoding="utf-8", errors="replace") as handle:
            return handle.readline(PLAN_PATH_LIMIT).strip()
    except OSError:
        return ""


def _owner(found, owner):
    """The owner value of a ledger: its sibling `plan-path` file when the profile asks for one and it holds a value, else the first line
    after `LEDGER_HEADER_PREFIX`; None when it names none."""
    if owner == OWNER_PLAN_PATH:
        marker = _marker(found.folder, found.root)
        if marker:
            return marker
    first = _first_line(found.text)
    return first[len(LEDGER_HEADER_PREFIX):].strip() if first.startswith(LEDGER_HEADER_PREFIX) else None


def _scan(glob, root):
    """[(Found or None, problem line or None)] of the files the root-relative `glob` matches under the worktree `root`, sorted by path. A
    file whose real path leaves the real root (a link) or that is no regular file is skipped silently, and so is a glob folder that
    leaves it; one that cannot be read gives a problem line."""
    real_root = os.path.realpath(root)
    matcher = Glob(glob)
    prefix = glob_root(glob)
    start = os.path.join(real_root, *prefix.split("/")) if prefix else real_root
    if os.path.commonpath([os.path.realpath(start), real_root]) != real_root:
        return []
    results = []
    for folder, folders, files in os.walk(start):
        folders[:] = sorted(name for name in folders if name.lower() not in SKIPPED_FOLDERS)
        for name in sorted(files):
            path = os.path.join(folder, name)
            relative = os.path.relpath(path, real_root).replace(os.sep, "/")
            if not matcher.fullmatch(relative):
                continue
            real = _real_file(path, real_root)
            if real is None:
                continue
            try:
                with open(real, encoding="utf-8", errors="replace") as handle:
                    results.append((Found(real_root, relative, os.path.dirname(path), handle.read()), None))
            except OSError as error:
                results.append((None, UNREADABLE % (relative, error.strerror or error)))
    return results


def read_progress(ledger, project, ranges, plan_docs):
    """What the ledgers of the plans (`plan_docs`, project-relative) record, from every worktree of the repository (outside git: the
    project root only, and no range is resolved). `ranges` is the `RangeResolver`; only git work needs it. A ledger belongs to the one
    plan it names, so a unit id counts for that plan alone."""
    recorded, commits, candidates, missing = set(), {}, {}, []
    if not plan_docs:
        return Progress(frozenset(), (), (), ())
    roots = [project.root]
    if project.in_git:
        try:
            roots = ranges.worktree_roots()
        except EstimateError as error:
            missing.append(ROOTS_UNREADABLE % error)
    seen = set()
    for root in roots:
        real_root = os.path.realpath(root)
        if real_root in seen or not os.path.isdir(real_root):
            continue
        seen.add(real_root)
        for found, problem in _scan(ledger.glob, real_root):
            if problem:
                missing.append(problem)
                continue
            plan = owned_plan(_owner(found, ledger.owner) or "", real_root, project.root, plan_docs)
            if plan is None:
                continue
            entries = read_ledger(found.text, ledger.pattern)
            recorded.update((plan, entry.unit) for entry in entries)
            unclosed = scan(found.text).unclosed
            if unclosed is not None:
                missing.append(UNCLOSED_FENCE % (found.relative, unclosed))
            if project.in_git:
                _ranges_of(found, entries, ranges, commits, candidates, missing)
    return Progress(frozenset(recorded), tuple(commits), tuple(hash_ for hash_ in candidates if hash_ not in commits), tuple(missing))


def _ranges_of(found, entries, ranges, commits, candidates, missing):
    """Resolves the ranges of one ledger into `commits` and the commits after its last line's range into `candidates` (dicts as ordered
    sets); a range git cannot resolve adds a `missing` line."""
    resolved = True
    for entry in entries:
        try:
            commits.update(dict.fromkeys(ranges.range(entry.base, entry.head)))
            resolved = True
        except EstimateError as error:
            resolved = False
            missing.append(RANGE_UNREADABLE % (found.relative, entry.unit, error))
    if entries and resolved:
        try:
            candidates.update(dict.fromkeys(ranges.range(entries[-1].head, ranges.head_of(found.root))))
        except EstimateError as error:
            missing.append(CANDIDATES_UNREADABLE % (found.relative, error))
