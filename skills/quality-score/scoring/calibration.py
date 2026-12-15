"""The calibration catalogue (BE-22): the planted cases of the fixture projects under `benchmark/` and the tolerance two independent runs
must agree within (S30, S31). `benchmark/calibration.json` holds a `version`, the `tolerance` (the largest allowed difference, in score
points, between two runs on one judged item) and the `cases`. A case names a fixture `project` folder, a `file` inside it, a judged
rubric `item`, the `band` of scores a reviewer should give it (`[low, high]`, or "notApplicable" for an item the project's layers
switch off) and a `why`. `load` rejects what a run could not use: a file that is not in the project, an unknown or measured item, a band
that is not an ordered pair of scores, "notApplicable" on an item that always applies, and a tolerance outside the score range."""
import json
import os
from dataclasses import dataclass
from typing import Optional, Tuple, Union

from scoring.errors import CalibrationError
from scoring.rubric import ALWAYS, JUDGED, SCORE_BANDS

CATALOGUE_FILE = "calibration.json"
CATALOGUE_VERSION = "1"
NOT_APPLICABLE = "notApplicable"
LOWEST_SCORE = 1
CASE_TEXT_KEYS = ("id", "project", "file", "item", "why")


@dataclass(frozen=True)
class Band:
    low: int
    high: int


@dataclass(frozen=True)
class Case:
    id: str
    project: str
    file: str
    item: str
    band: Union[Band, str]  # NOT_APPLICABLE when the item must drop out for this project
    why: str


@dataclass(frozen=True)
class Catalogue:
    tolerance: int
    cases: Tuple[Case, ...]


def in_band(case, score):
    """Whether `score` (None for not applicable) is what the case expects."""
    if case.band == NOT_APPLICABLE:
        return score is None
    return score is not None and case.band.low <= score <= case.band.high


def disagreements(first, second, tolerance):
    """The ids, sorted, on which two runs disagree. Each run maps item id to its score (None for not applicable): scores differing by
    more than `tolerance` disagree, not applicable agrees only with not applicable, and an item only one run scored disagrees."""
    return tuple(item for item in sorted(set(first) | set(second))
                 if item not in first or item not in second or not _agree(first[item], second[item], tolerance))


def _agree(one, other, tolerance):
    if one is None or other is None:
        return one is None and other is None
    return abs(one - other) <= tolerance


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _band(raw, case_id):
    if raw == NOT_APPLICABLE:
        return NOT_APPLICABLE
    valid = (isinstance(raw, list) and len(raw) == 2 and all(_whole(score) for score in raw)
             and LOWEST_SCORE <= raw[0] <= raw[1] <= SCORE_BANDS)
    if not valid:
        raise CalibrationError("case %s band must be [low, high] scores from %d to %d with low <= high, or %r"
                               % (case_id, LOWEST_SCORE, SCORE_BANDS, NOT_APPLICABLE))
    return Band(raw[0], raw[1])


def _case(raw, root, items):
    if not isinstance(raw, dict):
        raise CalibrationError("a case must be an object")
    for key in CASE_TEXT_KEYS:
        if not _text(raw.get(key)):
            raise CalibrationError("a case needs a non-empty %s (case %s)" % (key, raw.get("id")))
    project = os.path.realpath(os.path.join(root, raw["project"]))
    target = os.path.realpath(os.path.join(project, *raw["file"].split("/")))
    if os.path.commonpath([project, target]) != project or not os.path.isfile(target):
        raise CalibrationError("case %s file %s is not a file of project %s" % (raw["id"], raw["file"], raw["project"]))
    item = items.get(raw["item"])
    if item is None:
        raise CalibrationError("case %s has unknown item %s" % (raw["id"], raw["item"]))
    if item.type != JUDGED:
        raise CalibrationError("case %s item %s is not judged" % (raw["id"], raw["item"]))
    band = _band(raw.get("band"), raw["id"])
    if band == NOT_APPLICABLE and item.applies_to == ALWAYS:
        raise CalibrationError("case %s expects %s not applicable, but it always applies" % (raw["id"], raw["item"]))
    return Case(raw["id"], raw["project"], raw["file"], raw["item"], band, raw["why"])


def load(path, rubric):
    """The catalogue in the JSON file at `path`, its project folders next to it, checked against `rubric`; a CalibrationError names
    what is wrong."""
    try:
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    except OSError as error:
        raise CalibrationError("cannot read %s: %s" % (path, error.strerror or error))
    except ValueError as error:
        raise CalibrationError("%s is not valid JSON: %s" % (path, error))
    if not isinstance(document, dict) or document.get("version") != CATALOGUE_VERSION:
        raise CalibrationError("the catalogue version must be %r" % CATALOGUE_VERSION)
    tolerance = document.get("tolerance")
    if not _whole(tolerance) or not 0 <= tolerance < SCORE_BANDS:
        raise CalibrationError("tolerance must be a whole number from 0 to %d" % (SCORE_BANDS - 1))
    raw_cases = document.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise CalibrationError("cases must be a non-empty list")
    items = {item.id: item for item in rubric.items}
    root = os.path.dirname(os.path.abspath(path))
    cases = tuple(_case(raw, root, items) for raw in raw_cases)
    seen = set()
    for case in cases:
        if case.id in seen:
            raise CalibrationError("duplicate case id %s" % case.id)
        seen.add(case.id)
    return Catalogue(tolerance, cases)
