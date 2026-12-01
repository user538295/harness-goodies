"""The profile engine: one `Profile` (data) read into feature sets and `Reading`s. The `Profile` enums select small module-level
functions through the dispatch tables above `ProfileAdapter`: grouping (`group_by_path`, `group_by_header_link`), units
(`units_from_headings`, `units_from_files`) and done rules (`done_by_boxes`, `done_by_status`, `done_by_ledger`); `read_files` reads the related files.
A document is a brief (a spec or an intent) or a plan (what holds the task units); every scan skips fenced code. Whatever cannot be
read becomes a `missing` line of its set or reading, never an exception."""
import os
import posixpath
import re
from dataclasses import dataclass

from estimation.adapters.base import FeatureSet, HoursSource, Reading, SetsResult, Unit
from estimation.adapters.globs import glob_root, glob_to_regex
from estimation.adapters.ledger import read_progress
from estimation.adapters.markdown import scan_lines
from estimation.adapters.profiles import DoneRuleKind, GroupBy, UnitKind
from estimation.doc_text import link_target
from estimation.errors import EstimateError

TITLE_KEY_LENGTH = 60
HEADING = re.compile(r"^ {0,3}(#{1,6})(?:\s+(.*\S))?\s*$")
TITLE_LINE = re.compile(r"^ {0,3}#\s+(.*\S)\s*$")
BOX = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\[([ xX])\](?=\s|$)")
STATUS_LINE = re.compile(r"^\s*(?:\*\*|__)?status(?:\*\*|__)?:\s*(?:\*\*|__)?\s*(.+)$", re.IGNORECASE)
STATUS_EDGES = "`*_.,;:()\"'"
NUMBER_PREFIX = re.compile(r"^(\d+)-")
MARKDOWN_LINK = re.compile(r"^\[[^\]]*\]\(\s*(?:<([^>]+)>|((?:[^()\s]|\([^()\s]*\))+))(?:\s+[^)]*)?\)$")
LINK_EDGES = "`<> \t"
PATH_LIKE = re.compile(r"^[^\s<>\[\]()*]+$")
PATH_MARKS = "/."  # a bare (not linked) value without one of these is a word such as `none` or `TBD`, not a path
PLACEHOLDERS = ("n/a",)
NOT_GROUPED = "%s: the group pattern captures nothing in the path"
CITED_OUTSIDE = "%s: cited document %s lies outside the project"
CITED_MISSING = "%s: cited document %s not found among the briefs"
CITED_UNREADABLE = "%s: cited document %s cannot be read"
OUTSIDE_ROOT = "%s: resolves outside the project root"
NOT_A_FILE = "%s: not a regular file"


@dataclass(frozen=True)
class _Block:
    """One unit as the documents state it, before a done rule and a key are applied."""
    id: str
    title: str
    lines: tuple[str, ...]
    boxes: tuple[bool, ...]  # one flag per checkbox, True when ticked


@dataclass
class _Open:
    """A unit heading whose block is still being read; `order` is its place among the units of the document."""
    order: int
    level: int
    id: str
    title: str
    texts: list

    def block(self):
        return _block(self.id, self.title, self.texts)


@dataclass(frozen=True)
class _Extracted:
    blocks: tuple[_Block, ...]
    plan_docs: tuple[str, ...]  # the documents that hold units: every plan for headings, the tickets that are units for files


class _Documents:
    """The scanned lines of the documents of one call, each read once. A document that cannot be read has no lines and a problem line."""

    def __init__(self, project):
        self.project = project
        self.root = os.path.realpath(project.root)
        self.problems = {}
        self._lines = {}

    def resolved(self, path):
        """The real path of the project-relative `path` (links followed) when it lies under the project root, else None; an
        absolute path never does."""
        if os.path.isabs(path) or path.startswith("/"):
            return None
        try:
            real = os.path.realpath(os.path.join(self.root, *path.split("/")))
            return real if os.path.commonpath([real, self.root]) == self.root else None
        except ValueError:  # a NUL in the path, or another drive
            return None

    def inside(self, path):
        return self.resolved(path) is not None

    def lines(self, path):
        """The lines of `path` outside fenced code, or None when it cannot be read."""
        if path not in self._lines:
            self._lines[path] = self._scanned(path)
        return self._lines[path]

    def _scanned(self, path):
        real = self.resolved(path)
        if real is None:
            self.problems[path] = [OUTSIDE_ROOT % path]
            return None
        if os.path.exists(real) and not os.path.isfile(real):  # a pipe or a device would block the read
            self.problems[path] = [NOT_A_FILE % path]
            return None
        try:
            text = self.project.read_text(path)
        except EstimateError as error:
            self.problems[path] = [str(error)]
            return None
        return tuple(scan_lines(text))

    def readable(self, paths):
        return [path for path in paths if self.lines(path) is not None]

    def problems_of(self, paths):
        """The problem lines of `paths`; each is read first, so that every one is checked."""
        return [line for path in paths if self.lines(path) is None for line in self.problems[path]]


def _compiled(pattern):
    return re.compile(pattern) if pattern is not None else None


def _block(unit_id, title, texts):
    boxes = tuple(found.group(1) != " " for found in map(BOX.match, texts) if found)
    return _Block(unit_id, title, tuple(texts), boxes)


def status_value(text):
    """A status as compared: without Markdown formatting around it, whitespace collapsed, lower case."""
    return " ".join(text.split()).strip(STATUS_EDGES + " ").casefold()


def _status(texts):
    """The `Status:` value (bold or plain, in full) of the first line that has one, else None."""
    for text in texts:
        found = STATUS_LINE.match(text)
        if found:
            return status_value(found.group(1))
    return None


def _normalized(title):
    return " ".join(title.casefold().split())[:TITLE_KEY_LENGTH].rstrip()


def _keys(titles):
    """The normalized title of each unit. A repeated title is numbered `-2`, `-3`, … skipping every key another unit's own title
    already is, so inserting a duplicate never takes the key of a unit that already has hours."""
    bases = [_normalized(title) for title in titles]
    reserved, taken, keys = set(bases), set(), []
    for base in bases:
        key, number = base, 1
        while key in taken or (number > 1 and key in reserved):
            number += 1
            key = "%s-%d" % (base, number)
        taken.add(key)
        keys.append(key)
    return keys


def _heading_identity(found, heading):
    """(id, title) of a unit heading: group 1 and group 2 of the units pattern, else the heading text."""
    groups = found.groups()
    unit_id = (groups[0] or "").strip() if groups else ""
    title = (groups[1] or "").strip() if len(groups) > 1 else ""
    return unit_id or heading, title or heading


def _heading_blocks(pattern, lines):
    """One block per heading that matches `pattern`, in document order. A block runs to the next heading of the same or a higher
    level, so a unit heading nested in another unit's block is a unit of its own and its lines count for the outer unit too."""
    finished, opened = [], []
    for line in lines:
        heading = HEADING.match(line.text)
        if heading:
            level = len(heading.group(1))
            while opened and opened[-1].level >= level:
                finished.append(opened.pop())
            found = pattern.search(line.text.rstrip())
            if found:
                identity = _heading_identity(found, heading.group(2) or "")
                opened.append(_Open(len(finished) + len(opened), level, *identity, []))
                continue
        for unit in opened:
            unit.texts.append(line.text)
    return [unit.block() for unit in sorted(finished + opened, key=lambda unit: unit.order)]


def units_from_headings(adapter, documents, paths):
    blocks = []
    for path in paths:
        blocks += _heading_blocks(adapter.units_pattern, documents.lines(path) or ())
    return _Extracted(tuple(blocks), tuple(path for path in paths if documents.inside(path)))


def _excluded(adapter, texts):
    return _status(texts) in adapter.exclude_status or (
        adapter.exclude_pattern is not None and any(adapter.exclude_pattern.search(text) for text in texts))


def units_from_files(adapter, documents, paths):
    blocks, held = [], []
    for path in paths:
        lines = documents.lines(path)
        texts = [line.text for line in lines or ()]
        if lines is None or _excluded(adapter, texts):
            continue
        held.append(path)
        stem = posixpath.splitext(posixpath.basename(path))[0]
        number = NUMBER_PREFIX.match(stem)
        title = next((found.group(1) for found in map(TITLE_LINE.match, texts) if found), stem)
        blocks.append(_block(number.group(1) if number else stem, title, texts))
    return _Extracted(tuple(blocks), tuple(held))


def done_by_boxes(adapter, block, recorded):
    return bool(block.boxes) and all(block.boxes)


def done_by_status(adapter, block, recorded):
    return done_by_boxes(adapter, block, recorded) or _status(block.lines) in adapter.done_statuses


def done_by_ledger(adapter, block, recorded):
    """Done by its boxes, or because the ledger holds a `complete` line for the unit's id (`recorded` holds those ids)."""
    return done_by_boxes(adapter, block, recorded) or block.id in recorded


def read_files(adapter, documents, paths):
    """The project-relative files the plans name through the profile's files pattern, in order of appearance; a path that is
    absolute, has a `..` component or resolves outside the project (a link) is not related."""
    if adapter.files_pattern is None:
        return ()
    files = []
    for path in paths:
        for line in documents.lines(path) or ():
            found = adapter.files_pattern.search(line.text)
            raw = found.group(1).strip() if found and found.group(1) else ""
            name = posixpath.normpath(raw) if raw else None
            if name and name != posixpath.curdir and posixpath.pardir not in raw.split("/") and name not in files and documents.inside(name):
                files.append(name)
    return tuple(files)


def _unit_docs(adapter, documents, paths):
    return UNITS[adapter.profile.units.kind](adapter, documents, paths)


def group_by_path(adapter, documents, docs):
    """One set per capture of the group pattern over the documents' paths. A group of tickets without a brief is a set; a group with
    neither a unit nor a brief is not."""
    groups, missing = {}, []
    for path, kind in docs:
        found = adapter.group_pattern.search(path)
        if found and found.group(1):
            groups.setdefault(found.group(1), []).append((path, kind))
        else:
            missing.append(NOT_GROUPED % path)
    sets = []
    units_doc = adapter.profile.units.doc
    for key in sorted(groups):
        members = groups[key]
        extracted = _unit_docs(adapter, documents, [path for path, kind in members if kind == units_doc])
        others = tuple(documents.readable(path for path, kind in members if kind != units_doc))
        lines = documents.problems_of(path for path, _ in members)
        if extracted.blocks or others:
            sets.append(FeatureSet(tuple(sorted(extracted.plan_docs + others)), tuple(sorted(extracted.plan_docs)), tuple(lines)))
        else:
            missing += lines
    return SetsResult(tuple(sets), tuple(missing))


def _cited(pattern, lines):
    """The path the first line that cites one names: a markdown link's target, or a bare path (a bare value that is no path, such as
    `none` or `[path]`, cites nothing); None when that is a placeholder such as `n/a`."""
    for line in lines:
        found = pattern.search(line.text)
        if found and found.group(1):
            value = found.group(1).strip()
            link = MARKDOWN_LINK.match(value)
            if link:
                value = (link.group(1) or link.group(2)).strip()
            else:
                value = value.strip(LINK_EDGES)
                if not PATH_LIKE.match(value) or not any(mark in value for mark in PATH_MARKS):
                    return None
            return None if not value or value.casefold() in PLACEHOLDERS else value
    return None


def group_by_header_link(adapter, documents, docs):
    """One set per plan: the plan and the brief a line of it cites. A brief several plans cite joins each of their sets. A citation
    names the brief it resolves to on disk (links followed); only one that names no file falls back to the root or the folder."""
    units_doc = adapter.profile.units.doc
    brief_paths = [path for path, kind in docs if kind != units_doc]
    known = set(brief_paths)
    readable = set(documents.readable(brief_paths))
    by_name = {(posixpath.dirname(path), posixpath.basename(path)): path for path in brief_paths}
    by_real = {real: path for path in brief_paths if (real := documents.resolved(path))}
    sets, missing = [], documents.problems_of(brief_paths)
    for plan, kind in docs:
        if kind != units_doc:
            continue
        extracted = _unit_docs(adapter, documents, [plan])
        lines = documents.problems_of([plan])
        cited = _cited(adapter.group_pattern, documents.lines(plan) or ())
        brief = None
        if cited is not None:
            folder = posixpath.dirname(plan)
            real = documents.resolved(posixpath.join(folder, cited))
            if real is None:
                lines.append(CITED_OUTSIDE % (plan, cited))
            else:
                brief = by_real.get(real) if os.path.exists(real) else link_target(folder, cited, known, by_name)
                if brief is None:
                    lines.append(CITED_MISSING % (plan, cited))
                elif brief not in readable:
                    lines.append(CITED_UNREADABLE % (plan, cited))
                    brief = None
        if extracted.plan_docs:
            members = extracted.plan_docs + ((brief,) if brief else ())
            sets.append(FeatureSet(tuple(sorted(members)), extracted.plan_docs, tuple(lines)))
        else:
            missing += lines
    return SetsResult(tuple(sets), tuple(missing))


GROUPING = {GroupBy.PATH: group_by_path, GroupBy.HEADER_LINK: group_by_header_link}
UNITS = {UnitKind.HEADINGS: units_from_headings, UnitKind.FILES: units_from_files}
DONE = {DoneRuleKind.BOXES: done_by_boxes, DoneRuleKind.STATUS: done_by_status, DoneRuleKind.LEDGER: done_by_ledger}


class ProfileAdapter:
    """The adapter of one profile, built once from it (compiled globs and patterns); the dispatch tables above pick its functions."""

    def __init__(self, profile):
        self.profile = profile
        self.name = profile.name
        self.globs = tuple((doc.kind, glob_to_regex(doc.glob)) for doc in profile.docs)
        self.group_pattern = re.compile(profile.group.pattern)
        self.units_pattern = _compiled(profile.units.pattern)
        self.exclude_pattern = _compiled(profile.units.exclude_pattern)
        self.exclude_status = frozenset(map(status_value, profile.units.exclude_status))
        self.done_statuses = frozenset(map(status_value, profile.done.statuses))
        self.files_pattern = _compiled(profile.files_pattern)

    def kind_of(self, path):
        """`brief` or `plan` for a path one of the profile's globs matches (the first glob wins), else None."""
        return next((kind for kind, glob in self.globs if glob.fullmatch(path)), None)

    def matches(self, path):
        return self.kind_of(path) is not None

    def roots(self):
        return tuple(dict.fromkeys(root for doc in self.profile.docs if (root := glob_root(doc.glob))))

    def sets(self, project, paths):
        docs = sorted((path, kind) for path in set(paths) if (kind := self.kind_of(path)))
        return GROUPING[self.profile.group.by](self, _Documents(project), docs)

    def read(self, project, ranges, docs):
        documents = _Documents(project)
        docs = tuple(sorted(set(docs)))
        extracted = _unit_docs(self, documents, [path for path in docs if self.kind_of(path) == self.profile.units.doc])
        missing = documents.problems_of(docs)
        done = DONE[self.profile.done.rule]
        plan_docs = tuple(sorted(extracted.plan_docs))
        progress = read_progress(self.profile.done.ledger, project, ranges, plan_docs) if self.profile.done.ledger else None
        recorded = progress.ids if progress else frozenset()
        units = tuple(Unit(block.id, key, block.title, done(self, block, recorded), None)
                      for block, key in zip(extracted.blocks, _keys(block.title for block in extracted.blocks)))
        files = read_files(self, documents, plan_docs)
        if progress:
            missing.extend(progress.missing)
        return Reading(self.name, docs, units, plan_docs, None, sum(unit.done for unit in units), None, HoursSource.ESTIMATE,
                       progress.commits if progress else (), progress.candidates if progress else (), files, tuple(missing))
