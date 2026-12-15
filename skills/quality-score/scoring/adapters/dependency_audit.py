"""The dependency lookup adapters (C3, S36, S37). `DependencyAuditAdapter` (`dependency-audit`, security hygiene) counts the project's dependencies
with known vulnerabilities: `npm audit` (it needs a lockfile) and `pip-audit`. `OutdatedDependencyAdapter` (`dependency-outdated`,
dependency health) counts the outdated ones: `npm outdated`; a Python project has no such lookup and its item is judged. Each item reads
its own count: a stale package is not a vulnerable one. Every lookup goes to a package registry, so the project's package list leaves the
machine; the adapters therefore do nothing unless they were built with `online=True` (the user's `--online` opt-in). A default run spawns no
process here and the items fall back to judged. An online lookup that fails (tool crash, unreadable output, a registry that cannot be
reached) never stops the run: the item falls back to judged with a note. The tools only read manifests and the registry; `pip-audit` runs
with `--disable-pip --no-deps`, so no project code or build script runs. npm reads `.npmrc` from its working folder and fills `${VAR}` in it
from the environment, so a project could aim the lookup at its own registry and have a token of the user's sent there: npm therefore runs
in an empty scratch folder holding copies of the manifest and lockfile only."""
import json
import os
import shutil
import tempfile
from dataclasses import dataclass, replace
from typing import Callable, Dict, Tuple

from scoring.adapters.base import OK, Measurement, MeasuringAdapter, VERSION_PATTERN

AUDIT_TOOL_ID = "dependency-audit"
OUTDATED_TOOL_ID = "dependency-outdated"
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


def _vulnerable_npm_audit(result) -> int:
    """`npm audit --json` totals the packages with a known vulnerability; without a lockfile it answers with an error document instead."""
    vulnerabilities = _document(result).get("metadata", {}).get("vulnerabilities")
    total = vulnerabilities.get("total") if isinstance(vulnerabilities, dict) else None
    if not isinstance(total, int) or isinstance(total, bool):
        raise LookupFailure(NO_OUTPUT)
    return total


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
    copied_files: Tuple[str, ...] = ()  # when set, the tool runs in a scratch folder with copies of those of these files that exist


NPM_FILES = ("package.json", "package-lock.json", "npm-shrinkwrap.json")
SCRATCH_PREFIX = "quality-score-npm-"
AUDIT_ECOSYSTEMS = (
    Ecosystem("package.json", "npm", ("audit", "--json"), _vulnerable_npm_audit, NPM_FILES),
    Ecosystem("requirements.txt", "pip-audit",
              ("--disable-pip", "--no-deps", "--requirement", "requirements.txt", "--format", "json", "--progress-spinner", "off"),
              _vulnerable_pip_audit),
)
OUTDATED_ECOSYSTEMS = (Ecosystem("package.json", "npm", ("outdated", "--json"), _outdated_npm, NPM_FILES),)


class DependencyLookupAdapter(MeasuringAdapter):
    """Subclass per count: set `tool_id` and `ecosystems`."""
    ecosystems: Tuple[Ecosystem, ...] = ()

    def __init__(self, which: Callable, run: Callable, online: bool = False):
        super().__init__(which, run)
        self.online = online
        self._versions: Dict[str, str] = {}
        self._audits: Dict[str, Measurement] = {}

    def available(self) -> bool:
        return any(self._which(ecosystem.executable) is not None for ecosystem in self.ecosystems)

    def requires_network(self) -> bool:
        return self.online

    def measure(self, project_path: str, item_id: str) -> Measurement:
        """Every rubric item this tool measures reads the same count, so one project is looked up once."""
        if project_path not in self._audits:
            self._audits[project_path] = self._audit(project_path, item_id)
        return replace(self._audits[project_path], itemId=item_id)

    def _audit(self, project_path: str, item_id: str) -> Measurement:
        if not self.online:
            return self.unavailable(item_id)
        found = [ecosystem for ecosystem in self.ecosystems if os.path.isfile(os.path.join(project_path, ecosystem.manifest))]
        if not found:
            return self.unavailable(item_id)
        missing = [ecosystem.executable for ecosystem in found if self._which(ecosystem.executable) is None]
        if missing:
            return self.unavailable(item_id, NOTE_MISSING % SEPARATOR.join(missing))
        flagged = 0
        for ecosystem in found:
            try:
                flagged += ecosystem.count(self._lookup(ecosystem, project_path))
            except LookupFailure as failure:
                return self.unavailable(item_id, NOTE_FAILED % (ecosystem.executable, failure))
        tools = SEPARATOR.join(self._tool_label(ecosystem.executable) for ecosystem in found)
        return Measurement(item_id, OK, float(flagged), self.tool_id, tools, SEPARATOR.join(ecosystem.manifest for ecosystem in found))

    def _lookup(self, ecosystem: Ecosystem, project_path: str):
        """Runs the ecosystem's tool: in the project, or, for npm, in a scratch folder that holds copies of the manifest and lockfile only."""
        command = [self._which(ecosystem.executable), *ecosystem.arguments]
        if not ecosystem.copied_files:
            return self._run(command, project_path)
        with tempfile.TemporaryDirectory(prefix=SCRATCH_PREFIX) as scratch_folder:
            for name in ecosystem.copied_files:
                source = os.path.join(project_path, name)
                if os.path.isfile(source):
                    shutil.copy(source, scratch_folder)
            return self._run(command, scratch_folder)

    def _tool_label(self, executable: str) -> str:
        if executable not in self._versions:
            result = self._run([self._which(executable), "--version"], tempfile.gettempdir())
            found = VERSION_PATTERN.search(result.stdout) if result.code == 0 else None
            self._versions[executable] = "%s %s" % (executable, found.group(0)) if found else executable
        return self._versions[executable]


class DependencyAuditAdapter(DependencyLookupAdapter):
    tool_id = AUDIT_TOOL_ID
    ecosystems = AUDIT_ECOSYSTEMS


class OutdatedDependencyAdapter(DependencyLookupAdapter):
    tool_id = OUTDATED_TOOL_ID
    ecosystems = OUTDATED_ECOSYSTEMS
