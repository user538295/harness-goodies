"""The superpowers execution ledger (`<worktree>/.superpowers/sdd/<workspace>/progress.md`): which units it records as complete, with
what commit range, and which commits follow the last range. A ledger lives in the worktree that ran the plan and is deleted after the
final review, so one that is missing is silent; one that names a range git does not hold becomes a `missing` line. The ledgers sit
outside the tracked project files, so they are read straight from disk, never through the project, and only when their real path lies
under the worktree root."""
import os
import posixpath
import re
from dataclasses import dataclass

from estimation.adapters.globs import glob_root, glob_to_regex
from estimation.adapters.markdown import scan_lines
from estimation.errors import EstimateError

LEDGER_HASH = re.compile(r"^[0-9a-f]{7,64}$")
LEDGER_HEADER_PREFIX = "# SDD ledger — plan:"
PLAN_PATH_FILE = "plan-path"
OWNER_PLAN_PATH = "plan-path"
SKIPPED_FOLDERS = (".git",)
UNREADABLE = "%s: cannot read the ledger: %s"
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


@dataclass(frozen=True)
class Progress:
    ids: frozenset[str]            # the units the ledgers of the plan record as complete
    commits: tuple[str, ...]       # the union of their ranges, oldest first
    candidates: tuple[str, ...]    # the commits from each ledger's last range head to the HEAD of its worktree, not claimed
    missing: tuple[str, ...]


def read_ledger(text, pattern):
    """{unit id: (base, head)} of the ledger lines (outside fenced code) that match `pattern` (groups: id, base, head); a line whose
    hash is not `LEDGER_HASH` is no ledger line. A unit named twice keeps its last line."""
    matcher = re.compile(pattern)
    entries = {}
    for line in scan_lines(text):
        found = matcher.search(line.text)
        if found and all(LEDGER_HASH.match(value) for value in found.groups()[1:3]):
            entries[found.group(1)] = (found.group(2), found.group(3))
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


def names_plan(raw, worktree_root, project_root, plan_docs):
    """Whether the owner value `raw` of a ledger names one of the project-relative `plan_docs`."""
    return _normalized(raw, worktree_root, project_root) in {posixpath.normpath(path) for path in plan_docs}


def _first_line(text):
    return next(iter(text.splitlines()), "")


def _owner(found, owner, project_root):
    """The owner value of a ledger: its sibling `plan-path` file when the profile asks for one and it holds a value, else the first line
    after `LEDGER_HEADER_PREFIX`; None when it names none."""
    if owner == OWNER_PLAN_PATH:
        try:
            with open(os.path.join(found.folder, PLAN_PATH_FILE), encoding="utf-8", errors="replace") as handle:
                marker = _first_line(handle.read()).strip()
        except OSError:
            marker = ""
        if marker:
            return marker
    first = _first_line(found.text)
    return first[len(LEDGER_HEADER_PREFIX):].strip() if first.startswith(LEDGER_HEADER_PREFIX) else None


def _scan(glob, root):
    """[(Found or None, problem line or None)] of the files the root-relative `glob` matches under the worktree `root`, sorted by path. A
    file whose real path leaves the real root (a link) is skipped silently; one that cannot be read gives a problem line."""
    real_root = os.path.realpath(root)
    matcher = glob_to_regex(glob)
    prefix = glob_root(glob)
    start = os.path.join(real_root, *prefix.split("/")) if prefix else real_root
    results = []
    for folder, folders, files in os.walk(start):
        folders[:] = sorted(name for name in folders if name not in SKIPPED_FOLDERS)
        for name in sorted(files):
            path = os.path.join(folder, name)
            relative = os.path.relpath(path, real_root).replace(os.sep, "/")
            if not matcher.fullmatch(relative):
                continue
            real = os.path.realpath(path)
            if os.path.commonpath([real, real_root]) != real_root:
                continue
            try:
                with open(real, encoding="utf-8", errors="replace") as handle:
                    results.append((Found(real_root, relative, os.path.dirname(path), handle.read()), None))
            except OSError as error:
                results.append((None, UNREADABLE % (relative, error.strerror or error)))
    return results


def read_progress(ledger, project, ranges, plan_docs):
    """What the ledgers of the plan (`plan_docs`, project-relative) record, from every worktree of the repository (outside git: the project
    root only, and no range is resolved). `ranges` is the `RangeResolver`; only git work needs it."""
    ids, commits, candidates, missing = set(), {}, {}, []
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
            elif names_plan(_owner(found, ledger.owner, project.root) or "", real_root, project.root, plan_docs):
                entries = read_ledger(found.text, ledger.pattern)
                ids.update(entries)
                if project.in_git:
                    _ranges_of(found, entries, ranges, commits, candidates, missing)
    return Progress(frozenset(ids), tuple(commits), tuple(hash_ for hash_ in candidates if hash_ not in commits), tuple(missing))


def _ranges_of(found, entries, ranges, commits, candidates, missing):
    """Resolves the ranges of one ledger into `commits` and the commits after its last range into `candidates` (dicts as ordered sets);
    a range git cannot resolve adds a `missing` line."""
    resolved = True
    for unit_id, (base, head) in entries.items():
        try:
            commits.update(dict.fromkeys(ranges.range(base, head)))
            resolved = True
        except EstimateError as error:
            resolved = False
            missing.append(RANGE_UNREADABLE % (found.relative, unit_id, error))
    if entries and resolved:
        last_head = list(entries.values())[-1][1]
        try:
            candidates.update(dict.fromkeys(ranges.range(last_head, ranges.head_of(found.root))))
        except EstimateError as error:
            missing.append(CANDIDATES_UNREADABLE % (found.relative, error))
