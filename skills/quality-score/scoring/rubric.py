"""The rubric data file `rubric.json` (C1): the single source of truth for item IDs, areas, anchors, applicability and the
thresholds that turn a tool number into a score. `load` reads it into a `Rubric` and rejects a file whose `version` is not
RUBRIC_VERSION, a duplicate area or item id, an unknown area, type or applicability, an item without its 1, 3 or 5 sentence, a
measured item without a measured spec (and a judged item with one), thresholds that are not four strictly increasing numbers and an
`evidenceRules` entry (C4: per evidence source, a source rule id, or a prefix ending in `*`, mapped to an item id) with an unknown source
or item or an empty rule, and the `signals` of an item (the measured signals the judge receives as evidence, see SIGNAL_IDS) that are not a
list of distinct known ids or that sit on a measured item.
Thresholds are the inclusive upper bounds of bands 1-4 (a value equal to a threshold falls in that lower band, so exactly 85 percent
with [40, 60, 75, 85] is band 4); anything above the last one is band 5.
Item ids are permanent: a later version adds items and never renames or reuses one."""
import json
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from scoring.errors import RubricError

RUBRIC_VERSION = "1"
MEASURED = "measured"
JUDGED = "judged"
ITEM_TYPES = (MEASURED, JUDGED)
APPLICABILITIES = ("always", "ui", "database", "api", "personalData")
ALWAYS = "always"
# The project-profile layer (attribute of the detector's Layers) an item with that appliesTo needs.
LAYER_APPLICABILITY = {"ui": "ui", "database": "database", "api": "api", "personalData": "personal_data"}
# Test items are never N/A: a project without tests still scores them (low).
TEST_AREAS = ("test-coverage", "test-quality")
ANCHOR_KEYS = ("one", "three", "five")
SCORE_BANDS = 5
THRESHOLD_COUNT = SCORE_BANDS - 1  # upper bounds between five bands
CLEAN_CODE_REVIEW = "cleanCodeReview"
OPEN_CODE_REVIEW = "openCodeReview"
EVIDENCE_SOURCES = (CLEAN_CODE_REVIEW, OPEN_CODE_REVIEW)
DUPLICATION_SIGNAL = "duplication"
UNRESOLVABLE_IMPORTS_SIGNAL = "unresolvable-imports"
STUB_MARKERS_SIGNAL = "stub-markers"
SIGNAL_IDS = (DUPLICATION_SIGNAL, UNRESOLVABLE_IMPORTS_SIGNAL, STUB_MARKERS_SIGNAL)


@dataclass(frozen=True)
class Anchors:
    one: str
    three: str
    five: str


@dataclass(frozen=True)
class MeasuredSpec:
    tool_id: str
    thresholds: Tuple[float, ...]
    higher_is_better: bool


@dataclass(frozen=True)
class RubricItem:
    id: str
    area: str
    type: str
    extra: bool
    applies_to: str
    anchors: Anchors
    measured: Optional[MeasuredSpec]
    signals: Tuple[str, ...] = ()  # measured signals a judged item receives as evidence (never a score by themselves)


@dataclass(frozen=True)
class Area:
    id: str
    name: str


@dataclass(frozen=True)
class Rubric:
    version: str
    areas: Tuple[Area, ...]
    items: Tuple[RubricItem, ...]
    evidence_rules: Dict[str, Dict[str, str]] = field(default_factory=dict)  # source -> source rule id (or `prefix*`) -> item id

    def without_extras(self) -> "Rubric":
        """The rubric of a run with the extra items switched off: the core items only (every area stays), and only the evidence rules that
        map to a core item."""
        items = tuple(item for item in self.items if not item.extra)
        kept = {item.id for item in items}
        rules = {source: {rule: target for rule, target in mapping.items() if target in kept} for source, mapping in self.evidence_rules.items()}
        return Rubric(self.version, self.areas, items, rules)


def applies(item, layers):
    """Whether `item` applies to a project with `layers`: test items always do, others when appliesTo is always or its layer is present."""
    return item.area in TEST_AREAS or item.applies_to == ALWAYS or bool(getattr(layers, LAYER_APPLICABILITY[item.applies_to]))


def not_applicable_ids(rubric, layers):
    """The ids of the rubric items that do not apply to a project with `layers`, in rubric order."""
    return tuple(item.id for item in rubric.items if not applies(item, layers))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _mapping(value, what):
    if not isinstance(value, dict):
        raise RubricError("%s must be an object" % what)
    return value


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _areas(document):
    areas = document.get("areas")
    if not isinstance(areas, list) or not areas:
        raise RubricError("areas must be a non-empty list")
    result, seen = [], set()
    for raw in areas:
        raw = _mapping(raw, "an area")
        if not _text(raw.get("id")) or not _text(raw.get("name")):
            raise RubricError("an area needs a non-empty id and name")
        if raw["id"] in seen:
            raise RubricError("duplicate area id %s" % raw["id"])
        seen.add(raw["id"])
        result.append(Area(raw["id"], raw["name"]))
    return tuple(result)


def _anchors(raw, item_id):
    raw = raw if isinstance(raw, dict) else {}
    for key in ANCHOR_KEYS:
        if not _text(raw.get(key)):
            raise RubricError("item %s needs a non-empty %s anchor" % (item_id, key))
    return Anchors(*(raw[key] for key in ANCHOR_KEYS))


def _measured(raw, item_id):
    raw = _mapping(raw, "the measured spec of %s" % item_id)
    thresholds = raw.get("thresholds")
    valid = (isinstance(thresholds, list) and len(thresholds) == THRESHOLD_COUNT and all(_number(t) for t in thresholds)
             and all(low < high for low, high in zip(thresholds, thresholds[1:])))
    if not valid:
        raise RubricError("item %s thresholds must be %d strictly increasing numbers" % (item_id, THRESHOLD_COUNT))
    if not _text(raw.get("toolId")):
        raise RubricError("item %s measured spec needs a toolId" % item_id)
    if not isinstance(raw.get("higherIsBetter"), bool):
        raise RubricError("item %s measured spec needs a boolean higherIsBetter" % item_id)
    return MeasuredSpec(raw["toolId"], tuple(thresholds), raw["higherIsBetter"])


def _signals(raw, item_id, item_type):
    signals = raw if isinstance(raw, list) else None
    if signals is None or any(signal not in SIGNAL_IDS for signal in signals) or len(set(signals)) != len(signals):
        raise RubricError("item %s signals must be distinct ids from %s" % (item_id, ", ".join(SIGNAL_IDS)))
    if signals and item_type == MEASURED:
        raise RubricError("measured item %s must not have signals" % item_id)
    return tuple(signals)


def _item(raw, area_ids):
    raw = _mapping(raw, "an item")
    item_id = raw.get("id")
    if not _text(item_id):
        raise RubricError("an item needs a non-empty id")
    if not isinstance(raw.get("area"), str) or raw["area"] not in area_ids:
        raise RubricError("item %s has unknown area %s" % (item_id, raw.get("area")))
    if raw.get("type") not in ITEM_TYPES:
        raise RubricError("item %s has unknown type %s" % (item_id, raw.get("type")))
    if raw.get("appliesTo") not in APPLICABILITIES:
        raise RubricError("item %s has unknown appliesTo %s" % (item_id, raw.get("appliesTo")))
    if not isinstance(raw.get("extra"), bool):
        raise RubricError("item %s needs a boolean extra" % item_id)
    anchors = _anchors(raw.get("anchors"), item_id)
    has_spec = "measured" in raw
    if raw["type"] == MEASURED and not has_spec:
        raise RubricError("measured item %s needs a measured spec" % item_id)
    if raw["type"] == JUDGED and has_spec:
        raise RubricError("judged item %s must not have a measured spec" % item_id)
    spec = _measured(raw["measured"], item_id) if has_spec else None
    signals = _signals(raw.get("signals", []), item_id, raw["type"])
    return RubricItem(item_id, raw["area"], raw["type"], raw["extra"], raw["appliesTo"], anchors, spec, signals)


def _evidence_rules(document, item_ids):
    raw = _mapping(document.get("evidenceRules", {}), "evidenceRules")
    rules = {}
    for source, mapping in raw.items():
        if source not in EVIDENCE_SOURCES:
            raise RubricError("evidenceRules has unknown source %s" % source)
        rules[source] = {}
        for rule, item_id in _mapping(mapping, "evidenceRules of %s" % source).items():
            if not _text(rule):
                raise RubricError("evidenceRules of %s has an empty rule" % source)
            if not isinstance(item_id, str) or item_id not in item_ids:
                raise RubricError("evidenceRules of %s maps %s to unknown item %s" % (source, rule, item_id))
            rules[source][rule] = item_id
    return rules


def load(path):
    """The rubric of the JSON file at `path`; a RubricError names what is wrong."""
    try:
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    except OSError as error:
        raise RubricError("cannot read %s: %s" % (path, error.strerror or error))
    except ValueError as error:
        raise RubricError("%s is not valid JSON: %s" % (path, error))
    document = _mapping(document, "the rubric")
    if document.get("version") != RUBRIC_VERSION:
        raise RubricError("rubric version %r is not the supported version %r" % (document.get("version"), RUBRIC_VERSION))
    areas = _areas(document)
    raw_items = document.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise RubricError("items must be a non-empty list")
    area_ids = {area.id for area in areas}
    items, seen = [], set()
    for raw in raw_items:
        item = _item(raw, area_ids)
        if item.id in seen:
            raise RubricError("duplicate item id %s" % item.id)
        seen.add(item.id)
        items.append(item)
    return Rubric(RUBRIC_VERSION, areas, tuple(items), _evidence_rules(document, seen))
