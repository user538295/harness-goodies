"""Profiles: the data that tells the profile adapter where one planning toolkit keeps its documents, how they group into features,
what a task unit is and when it is done. Presets ship in `skills/estimate/adapters/*.json`; a project adds or replaces profiles in
`.harness-goodies/estimation.json` under `adapters`. A profile that fails validation is skipped with a warning; loading never raises."""
import json
import os
import re
from dataclasses import dataclass
from enum import Enum

from estimation.adapters.globs import GLOB_MAX_LENGTH
from estimation.adapters.harness_goodies import NAME as FALLBACK_NAME
from estimation.adapters.regex_check import has_nested_quantifier

PATTERN_MAX_LENGTH = 200
DOC_KINDS = ("brief", "plan")
OWNER_PLAN_PATH = "plan-path"
DEFAULT_EXCLUDE_STATUS = ("wontfix",)
HOURS_KEY = "hours"
HOURS_REFUSED = "'hours' is not allowed: hours come from the estimator, not from the documents"
PRESET_SUFFIX = ".json"
LEDGER_GROUPS = 3  # unit id, base hash, head hash


class GroupBy(Enum):
    PATH = "path"
    HEADER_LINK = "header-link"


class UnitKind(Enum):
    HEADINGS = "headings"
    FILES = "files"


class DoneRuleKind(Enum):
    BOXES = "boxes"
    STATUS = "status"
    LEDGER = "ledger"


@dataclass(frozen=True)
class DocGlob:
    kind: str
    glob: str


@dataclass(frozen=True)
class Group:
    by: GroupBy
    pattern: str


@dataclass(frozen=True)
class Units:
    kind: UnitKind
    doc: str
    pattern: str | None
    exclude_status: tuple[str, ...]
    exclude_pattern: str | None


@dataclass(frozen=True)
class Ledger:
    glob: str
    owner: str | None
    pattern: str


@dataclass(frozen=True)
class Done:
    rule: DoneRuleKind
    statuses: tuple[str, ...]
    ledger: Ledger | None


@dataclass(frozen=True)
class Profile:
    name: str
    docs: tuple[DocGlob, ...]
    group: Group
    units: Units
    done: Done
    files_pattern: str | None


@dataclass(frozen=True)
class LoadedProfiles:
    profiles: tuple[Profile, ...]
    warnings: tuple[str, ...]


class _Invalid(Exception):
    """Why a profile is skipped, named by its field (`units.pattern: invalid regex …`)."""


def _fail(field, reason):
    raise _Invalid("%s: %s" % (field, reason))


def _object(value, field, allowed):
    if not isinstance(value, dict):
        _fail(field, "must be an object")
    for key in value:
        if key == HOURS_KEY:
            raise _Invalid(HOURS_REFUSED)
        if key not in allowed:
            _fail("%s.%s" % (field, key) if field else key, "unknown key")
    return value


def _text(value, field):
    if not isinstance(value, str) or not value:
        _fail(field, "must be a non-empty string")
    return value


def _enum(kind, value, field):
    try:
        return kind(value)
    except ValueError:
        _fail(field, "unknown value %r (one of %s)" % (value, ", ".join(member.value for member in kind)))


def _strings(value, field):
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        _fail(field, "must be a list of non-empty strings")
    return tuple(value)


def _pattern(value, field, groups=0):
    _text(value, field)
    if len(value) > PATTERN_MAX_LENGTH:
        _fail(field, "pattern is longer than %d characters" % PATTERN_MAX_LENGTH)
    try:
        compiled = re.compile(value)
    except (re.error, OverflowError) as error:
        _fail(field, "invalid regex: %s" % error)
    if has_nested_quantifier(value):
        _fail(field, "a repeated group holds a quantifier or an alternative, which can backtrack without end")
    if compiled.groups < groups:
        _fail(field, "needs at least %d capture group%s" % (groups, "" if groups == 1 else "s"))
    return value


def _glob(value, field):
    _text(value, field)
    if len(value) > GLOB_MAX_LENGTH:
        _fail(field, "glob is longer than %d characters" % GLOB_MAX_LENGTH)
    parts = value.split("/")
    if value.startswith("/") or "\\" in value or re.match(r"^[A-Za-z]:", value) or ".." in parts:
        _fail(field, "must be a relative path without '..'")
    return value


def _docs(value):
    if not isinstance(value, list) or not value:
        _fail("docs", "must be a non-empty list")
    docs = []
    for index, item in enumerate(value):
        field = "docs[%d]" % index
        _object(item, field, ("kind", "glob"))
        kind = _text(item.get("kind"), field + ".kind")
        if kind not in DOC_KINDS:
            _fail(field + ".kind", "unknown value %r (one of %s)" % (kind, ", ".join(DOC_KINDS)))
        docs.append(DocGlob(kind, _glob(item.get("glob"), field + ".glob")))
    if not any(doc.kind == "plan" for doc in docs):
        _fail("docs", "needs at least one document of kind 'plan'")
    return tuple(docs)


def _group(value):
    _object(value, "group", ("by", "pattern"))
    return Group(_enum(GroupBy, value.get("by"), "group.by"), _pattern(value.get("pattern"), "group.pattern", groups=1))


def _units(value):
    _object(value, "units", ("kind", "doc", "pattern", "exclude_status", "exclude_pattern"))
    kind = _enum(UnitKind, value.get("kind"), "units.kind")
    doc = value.get("doc", "plan")
    if doc not in DOC_KINDS:
        _fail("units.doc", "unknown value %r (one of %s)" % (doc, ", ".join(DOC_KINDS)))
    if kind is UnitKind.HEADINGS:
        for key in ("exclude_status", "exclude_pattern"):
            if key in value:
                _fail("units." + key, "is allowed only with kind 'files'")
        return Units(kind, doc, _pattern(value.get("pattern"), "units.pattern"), (), None)
    if "pattern" in value:
        _fail("units.pattern", "is allowed only with kind 'headings'")
    exclude = _strings(value["exclude_status"], "units.exclude_status") if "exclude_status" in value else DEFAULT_EXCLUDE_STATUS
    excluded = _pattern(value["exclude_pattern"], "units.exclude_pattern") if "exclude_pattern" in value else None
    return Units(kind, doc, None, exclude, excluded)


def _ledger(value):
    _object(value, "done.ledger", ("glob", "owner", "pattern"))
    owner = value.get("owner")
    if owner is not None and owner != OWNER_PLAN_PATH:
        _fail("done.ledger.owner", "unknown value %r (only %r)" % (owner, OWNER_PLAN_PATH))
    return Ledger(_glob(value.get("glob"), "done.ledger.glob"), owner,
                  _pattern(value.get("pattern"), "done.ledger.pattern", groups=LEDGER_GROUPS))


def _done(value):
    _object(value, "done", ("rule", "statuses", "ledger"))
    rule = _enum(DoneRuleKind, value.get("rule"), "done.rule")
    if "statuses" in value and rule is not DoneRuleKind.STATUS:
        _fail("done.statuses", "is allowed only with the 'status' rule")
    if "ledger" in value and rule is not DoneRuleKind.LEDGER:
        _fail("done.ledger", "is allowed only with the 'ledger' rule")
    if rule is DoneRuleKind.LEDGER and "ledger" not in value:
        _fail("done.ledger", "is required by the 'ledger' rule")
    statuses = _strings(value["statuses"], "done.statuses") if "statuses" in value else ()
    return Done(rule, statuses, _ledger(value["ledger"]) if "ledger" in value else None)


def _profile(raw):
    _object(raw, "", ("name", "docs", "group", "units", "done", "files"))
    name = _text(raw.get("name"), "name")
    if name == FALLBACK_NAME:
        _fail("name", "%r is the name of the built-in adapter" % name)
    files = None
    if "files" in raw:
        _object(raw["files"], "files", ("pattern",))
        files = _pattern(raw["files"].get("pattern"), "files.pattern", groups=1)
    for key in ("docs", "group", "units", "done"):
        if key not in raw:
            _fail(key, "is required")
    return Profile(name, _docs(raw["docs"]), _group(raw["group"]), _units(raw["units"]), _done(raw["done"]), files)


def _label(raw, fallback):
    name = raw.get("name") if isinstance(raw, dict) else None
    return name if isinstance(name, str) and name else fallback


def _parsed(raw, fallback, profiles, warnings):
    label = _label(raw, fallback)
    if not isinstance(raw, dict):
        warnings.append("adapters[%s]: not an object" % label)
        return
    try:
        profile = _profile(raw)
    except _Invalid as error:
        warnings.append("adapters[%s]: %s" % (label, error))
        return
    profiles[profile.name] = profile  # a later profile of the same name replaces the earlier one, keeping its position


def _preset_files(folder):
    try:
        return sorted(name for name in os.listdir(folder) if name.endswith(PRESET_SUFFIX))
    except OSError:
        return []


def _read_preset(folder, file):
    try:
        with open(os.path.join(folder, file), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def load_profiles(preset_folder, user):
    """The presets of `preset_folder` (sorted by profile name), then the `user` profiles (the raw `adapters` list of the project's
    estimation.json, or None); a user profile with a preset's name replaces it in place. Never raises."""
    warnings = []
    presets = {}
    for file in _preset_files(preset_folder):
        raw = _read_preset(preset_folder, file)
        if raw is None:
            warnings.append("adapters[%s]: cannot read the preset file" % file)
            continue
        _parsed(raw, file[:-len(PRESET_SUFFIX)], presets, warnings)
    profiles = dict(sorted(presets.items()))
    if user is not None and not isinstance(user, list):
        warnings.append("adapters: must be a list")
        user = []
    for index, raw in enumerate(user or []):
        _parsed(raw, str(index), profiles, warnings)
    return LoadedProfiles(tuple(profiles.values()), tuple(warnings))
