"""The fallback adapter: harness-goodies' own planning documents (`…brief.md`, `…team-plan.md`, `…plan.md`, `…tasks.md`) and any other
Markdown file with a task section. A planning doc is a `.md` file named `…brief.md`, `…team-plan.md`, `…plan.md` or `…tasks.md`
(after `-`, `_` or nothing). Docs join one set when they share a folder and a stem, when a front-matter
`brief`/`team-plan`/`plan`/`tasks` value names the other, or when they share a folder and a normalized first `# ` heading; links in
the text (a References section cites other features) never join docs. A set's plan doc is the doc that holds tasks, a tasks file
before a team plan before a plan. Each checkbox of a task section is a unit (see `_units`); the hours are the document's own."""
import os
import posixpath
import re
from dataclasses import dataclass

from estimation.adapters.base import FeatureSet, HoursSource, Reading, SetsResult, Unit
from estimation.doc_text import HOURS_DECIMALS, HOURS_LINE, link_target, unique_keys
from estimation.task_section import read_task_section

NAME = "harness-goodies"
BRIEF, TEAM_PLAN, PLAN, TASKS = "brief", "team-plan", "plan", "tasks"
PLAN_DOC_KINDS = (TASKS, TEAM_PLAN, PLAN)  # the kinds that can hold tasks, the preferred plan doc first
PLANNING_NAME = re.compile(r"(?:^|[-_])(brief|team-plan|plan|tasks)\.md$", re.IGNORECASE)  # leftmost: team-plan wins over plan
FRONT_MATTER_MARK = "---"
LINK_LINE = re.compile(r"^(brief|team-plan|plan|tasks)\s*:(.*)$")
VALUE_COMMENT = re.compile(r"\s#.*$")
QUOTES = "\"'"
HEADING_MARK = "# "
TITLE_LABEL = re.compile(r"^(?:feature brief|brief):\s*", re.IGNORECASE)
TITLE_SUFFIX = re.compile(r"\s[—–-]\s(?:team plan|task breakdown|plan|tasks|brief)$", re.IGNORECASE)
TASK_HEADING = re.compile(r"^#### Task (\S+)\s+[—–-]\s+(.*?)\s*$")
ID_TOKEN = re.compile(r"[A-Z]+-\d+")
TITLE_LEAD = " *—–-:"
LINK_NOT_FOUND = "%s: front matter %s: %s not found"
SEVERAL_TASK_LISTS = "several task lists: %s"
NO_SECTION = "no task section (## Tasks, ## Task breakdown)"
EMPTY_SECTION = "task section holds no tasks"
FLAT_LIST = "phases: a flat task list (no ### phase headings)"
NO_HOURS = "estimatedHours: no task line ends with '· <hours>h'"


@dataclass(frozen=True)
class PlanningDoc:
    path: str  # project-relative
    kind: str
    stem: str  # the name before `[-_]<kind>.md`, lower case
    links: tuple[tuple[str, str], ...]  # front-matter (key, value)
    title: str | None  # the normalized first `# ` heading

    @property
    def folder(self):
        return posixpath.dirname(self.path)


def _title(line):
    title = " ".join(line[len(HEADING_MARK):].split())
    title = TITLE_SUFFIX.sub("", TITLE_LABEL.sub("", title)).casefold()
    return title or None


def _parsed(path, match, text):
    lines = text.splitlines()
    links, body = [], lines
    if lines and lines[0].strip() == FRONT_MATTER_MARK:
        end = next((index for index in range(1, len(lines)) if lines[index].strip() == FRONT_MATTER_MARK), None)
        if end is not None:
            for line in lines[1:end]:
                link = LINK_LINE.match(line)
                value = link and VALUE_COMMENT.sub("", link.group(2)).strip().strip(QUOTES)
                if value:
                    links.append((link.group(1), value))
            body = lines[end + 1:]
    heading = next((line for line in body if line.startswith(HEADING_MARK)), None)
    name = posixpath.basename(path)
    return PlanningDoc(path, match.group(1).lower(), name[:match.start()].lower(), tuple(links),
                       heading and _title(heading))


def _inside_file(root, path):
    """Whether the project-relative `path` is a regular file whose real path (links followed) lies under the real project `root`."""
    full = os.path.realpath(os.path.join(root, *path.split("/")))
    return os.path.commonpath([full, root]) == root and os.path.isfile(full)


def _planning_docs(project, paths):
    docs = []
    root = os.path.realpath(project.root)
    for path in sorted(paths):
        match = PLANNING_NAME.search(posixpath.basename(path))
        if match is None or not _inside_file(root, path):
            continue
        docs.append(_parsed(path, match, project.read_text(path)))
    return docs


class _Groups:
    """Union-find over the docs' paths, with the front-matter values that named no doc."""

    def __init__(self, docs):
        self.parent = {doc.path: doc.path for doc in docs}
        self.missing = {doc.path: [] for doc in docs}

    def root(self, path):
        while self.parent[path] != path:
            self.parent[path] = self.parent[self.parent[path]]
            path = self.parent[path]
        return path

    def join(self, first, second):
        self.parent[self.root(first)] = self.root(second)

    def join_alike(self, docs, key):
        """Joins the docs of one folder whose `key` is the same (and not None)."""
        firsts = {}
        for doc in docs:
            value = key(doc)
            if value is not None:
                self.join(firsts.setdefault((doc.folder, value), doc.path), doc.path)

    def sets(self):
        members = {}
        for path in self.parent:
            members.setdefault(self.root(path), []).append(path)
        return sorted(sorted(paths) for paths in members.values())


def _grouped(docs):
    groups = _Groups(docs)
    groups.join_alike(docs, lambda doc: doc.stem)
    groups.join_alike(docs, lambda doc: doc.title)
    paths = {doc.path for doc in docs}
    by_name = {(doc.folder, posixpath.basename(doc.path)): doc.path for doc in docs}
    for doc in docs:
        for key, value in doc.links:
            target = link_target(doc.folder, value, paths, by_name)
            if target is None:
                groups.missing[doc.path].append(LINK_NOT_FOUND % (doc.path, key, value))
            else:
                groups.join(doc.path, target)
    return groups


def _identity(task, position):
    """(id, title) of a task: from the `#### Task <id> — <title>` heading above its box, else from the first `[A-Z]+-\\d+` token of
    its line, else its 1-based position (display only)."""
    heading = task.heading and TASK_HEADING.match(task.heading)
    if heading:
        return heading.group(1), heading.group(2)
    token = ID_TOKEN.search(task.title)
    if token:
        return token.group(), task.title[token.end():].lstrip(TITLE_LEAD) or task.title
    return str(position), task.title


def _units(section):
    """The units of a task section: one per checkbox. Hours are the first `HOURS_LINE` of the task's block (its box line up to the next
    column-0 box or heading), so plan-maker's `**Estimate** · <n>h` line and create-tasks' indented `- <Layer> · <n>h` line both
    attach to their own task, and a box line that ends in `· <n>h` carries its own."""
    identities = [_identity(task, position) for position, task in enumerate(section.tasks, 1)]
    keys = unique_keys([unit_id for unit_id, _ in identities])
    units = []
    for task, (unit_id, title), key in zip(section.tasks, identities, keys):
        hours = HOURS_LINE.search("\n".join(task.block))
        units.append(Unit(unit_id, key, title, task.done, float(hours.group(1)) if hours else None))
    return tuple(units)


def _doc_hours(text):
    hours = [float(match) for match in HOURS_LINE.findall(text)]
    return round(sum(hours), HOURS_DECIMALS) if hours else None


class HarnessGoodiesAdapter:
    name = NAME

    def matches(self, path):
        return True  # the fallback: every path no other adapter claims

    def roots(self):
        return ()

    def sets(self, project, paths):
        docs = _planning_docs(project, paths)
        groups = _grouped(docs)
        kinds = {doc.path: doc.kind for doc in docs}
        return SetsResult(tuple(self._set(project, members, kinds, [line for path in members for line in groups.missing[path]])
                                for members in groups.sets()), ())

    @staticmethod
    def _set(project, members, kinds, missing):
        """A set of `members` (sorted); its one plan doc is the preferred kind's doc that holds tasks, and a second doc of that kind
        that holds tasks is reported."""
        for kind in PLAN_DOC_KINDS:
            holders = [path for path in members if kinds[path] == kind and _holds_tasks(project, path)]
            if holders:
                if len(holders) > 1:
                    missing = missing + [SEVERAL_TASK_LISTS % ", ".join(holders)]
                return FeatureSet(tuple(members), (holders[0],), tuple(missing))
        return FeatureSet(tuple(members), (), tuple(missing))

    def read(self, project, ranges, docs):
        (path,) = docs
        text = project.read_text(path)
        section = read_task_section(text)
        hours = _doc_hours(text)
        missing = []
        units, phases, completed = None, None, None
        if section is None:
            missing.append(NO_SECTION)
        elif not section.tasks:
            units = ()
            missing.append(EMPTY_SECTION)
        else:
            units = _units(section)
            phases = section.phases
            completed = sum(unit.done for unit in units)
            if phases is None:
                missing.append(FLAT_LIST)
        if hours is None:
            missing.append(NO_HOURS)
        return Reading(NAME, (path,), units, (path,), phases, completed, hours, HoursSource.DOC, (), (), (), tuple(missing))


def _holds_tasks(project, path):
    section = read_task_section(project.read_text(path))
    return section is not None and bool(section.tasks)
