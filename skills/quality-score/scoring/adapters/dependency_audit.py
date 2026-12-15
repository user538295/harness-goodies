"""The dependency-audit adapter (C3, S36, S37): counts the project's outdated (npm) or known-vulnerable (pip-audit) dependencies. Both lookups
go to a package registry, so the project's package list leaves the machine; the adapter therefore does nothing unless it was built with
`online=True` (the user's `--online` opt-in). A default run spawns no process here and the item falls back to judged. An online lookup that
fails (tool crash, unreadable output, a registry that cannot be reached) never stops the run: the item falls back to judged with a note.
The tools only read manifests and the registry; `pip-audit` runs with `--disable-pip --no-deps`, so no project code or build script runs."""
import json
import os
from dataclasses import dataclass, replace
from typing import Callable, Dict, Tuple

from scoring.adapters.base import OK, Measurement, MeasuringAdapter, VERSION_PATTERN

TOOL_ID = "dependency-audit"
SEPARATOR = ", "
ACCEPTED_CODES = (0, 1)  # both tools exit 1 when they found something to report
NOTE_FAILED = "online dependency lookup failed (%s: %s); the dependency item is judged from the code instead"
NOTE_MISSING = "online dependency lookup skipped, %s is not installed; the dependency item is judged from the code instead"
NO_OUTPUT = "no readable output"


class LookupFailure(Exception):
    """A lookup did not give a usable answer; the message says why."""


def _document(result) -> Dict:
    """The tool's JSON object, or a LookupFailure that names the cause (the tool's own error text when it gave one)."""
    try:
        document = json.loads(result.stdout)
    except ValueError:
        document = None
    if not isinstance(document, dict):
        document = None
    elif isinstance(document.get("error"), dict):
        raise LookupFailure(str(document["error"].get("summary") or document["error"].get("code") or NO_OUTPUT))
    stderr = next((line.strip() for line in result.stderr.splitlines() if line.strip()), "")
    if result.code not in ACCEPTED_CODES:
        raise LookupFailure(stderr or "exit code %d" % result.code)
    if document is None:
        raise LookupFailure(stderr or NO_OUTPUT)
    return document


def _outdated_npm(result) -> int:
    """`npm outdated --json` lists the dependencies whose latest release is not the one in use (the declared one when nothing is installed)."""
    entries = [entry for entry in _document(result).values() if isinstance(entry, dict)]
    return sum(1 for entry in entries if entry.get("latest") and entry["latest"] != (entry.get("current") or entry.get("wanted")))


def _vulnerable_pip_audit(result) -> int:
    dependencies = _document(result).get("dependencies")
    if not isinstance(dependencies, list):
        raise LookupFailure(NO_OUTPUT)
    return sum(1 for dependency in dependencies if isinstance(dependency, dict) and dependency.get("vulns"))


@dataclass(frozen=True)
class Ecosystem:
    manifest: str
    executable: str
    arguments: Tuple[str, ...]
    count: Callable


ECOSYSTEMS = (
    Ecosystem("package.json", "npm", ("outdated", "--json"), _outdated_npm),
    Ecosystem("requirements.txt", "pip-audit",
              ("--disable-pip", "--no-deps", "--requirement", "requirements.txt", "--format", "json", "--progress-spinner", "off"),
              _vulnerable_pip_audit),
)


class DependencyAuditAdapter(MeasuringAdapter):
    tool_id = TOOL_ID

    def __init__(self, which: Callable, run: Callable, online: bool = False):
        super().__init__(which, run)
        self.online = online
        self._versions: Dict[str, str] = {}
        self._audits: Dict[str, Measurement] = {}

    def available(self) -> bool:
        return any(self._which(ecosystem.executable) is not None for ecosystem in ECOSYSTEMS)

    def requires_network(self) -> bool:
        return self.online

    def measure(self, project_path: str, item_id: str) -> Measurement:
        """Every rubric item this tool measures (security and dependency health) reads the same count, so one project is looked up once."""
        if project_path not in self._audits:
            self._audits[project_path] = self._audit(project_path, item_id)
        return replace(self._audits[project_path], itemId=item_id)

    def _audit(self, project_path: str, item_id: str) -> Measurement:
        if not self.online:
            return self.unavailable(item_id)
        found = [ecosystem for ecosystem in ECOSYSTEMS if os.path.isfile(os.path.join(project_path, ecosystem.manifest))]
        if not found:
            return self.unavailable(item_id)
        missing = [ecosystem.executable for ecosystem in found if self._which(ecosystem.executable) is None]
        if missing:
            return self.unavailable(item_id, NOTE_MISSING % SEPARATOR.join(missing))
        flagged = 0
        for ecosystem in found:
            try:
                flagged += ecosystem.count(self._run([self._which(ecosystem.executable), *ecosystem.arguments], project_path))
            except LookupFailure as failure:
                return self.unavailable(item_id, NOTE_FAILED % (ecosystem.executable, failure))
        tools = SEPARATOR.join(self._tool_label(ecosystem.executable, project_path) for ecosystem in found)
        return Measurement(item_id, OK, float(flagged), self.tool_id, tools, SEPARATOR.join(ecosystem.manifest for ecosystem in found))

    def _tool_label(self, executable: str, project_path: str) -> str:
        if executable not in self._versions:
            result = self._run([self._which(executable), "--version"], project_path)
            found = VERSION_PATTERN.search(result.stdout) if result.code == 0 else None
            self._versions[executable] = "%s %s" % (executable, found.group(0)) if found else executable
        return self._versions[executable]
