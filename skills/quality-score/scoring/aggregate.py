"""Scoring and aggregation (contract C6), pure: builds one ScoreRow per rubric item from the judged merge result and the measured results, then
summarises them. N/A arrives as an input (applicability rules live elsewhere). N/A and unscored rows carry no score and are left out of every
average and of the scored count; the total counts only items that apply. The overall score is the mean of the area averages, equal weight per area,
and an area without a scored row is left out of that mean (None when no area has one)."""
from dataclasses import dataclass
from typing import Dict, Iterable, Optional, Tuple

from scoring.rubric import ALWAYS, MEASURED, TEST_AREAS, Rubric
from scoring.validator import MergeResult, UNSCORED_RATIONALE

SCORED = "scored"
NOT_APPLICABLE = "notApplicable"
UNSCORED = "unscored"
TYPE_MEASURED = "measured"
TYPE_JUDGED = "judged"
TYPE_JUDGED_TOOL_UNAVAILABLE = "judgedToolUnavailable"
NOT_APPLICABLE_RATIONALE = "not applicable to this project"


@dataclass(frozen=True)
class MeasuredResult:
    itemId: str
    score: int
    evidence: str
    rationale: str


@dataclass(frozen=True)
class ScoreRow:
    itemId: str
    area: str
    type: str
    extra: bool
    status: str
    score: Optional[int]
    matchedAnchor: Optional[str]
    evidence: str
    rationale: str


@dataclass(frozen=True)
class AreaSummary:
    area: str
    average: Optional[float]
    scored: int
    total: int


@dataclass(frozen=True)
class Summary:
    areas: Tuple[AreaSummary, ...]
    overall: Optional[float]
    scoredItems: int
    totalItems: int


def _row(rubric_item, status, kind, score=None, anchor=None, evidence="", rationale=""):
    return ScoreRow(rubric_item.id, rubric_item.area, kind, rubric_item.extra, status, score, anchor, evidence, rationale)


def build_rows(rubric: Rubric, judged: MergeResult, measured: Iterable[MeasuredResult], not_applicable: Iterable[str]) -> Tuple[ScoreRow, ...]:
    """One row per rubric item, in rubric order. A measured result wins for a measured item; a measured item without one falls back to its judged
    score; either way, without a measured result it is typed judgedToolUnavailable, scored or not."""
    judged_by_id = {score.itemId: score for score in judged.scores}
    measured_by_id: Dict[str, MeasuredResult] = {result.itemId: result for result in measured}
    skipped = set(not_applicable)
    rows = []
    for rubric_item in rubric.items:
        item_id = rubric_item.id
        answer = judged_by_id.get(item_id)
        kind = TYPE_MEASURED if rubric_item.type == MEASURED else TYPE_JUDGED
        never_na = rubric_item.area in TEST_AREAS
        judged_na = rubric_item.applies_to != ALWAYS and item_id not in measured_by_id and answer is not None and answer.notApplicable
        if not never_na and (item_id in skipped or judged_na):
            rows.append(_row(rubric_item, NOT_APPLICABLE, kind, rationale=NOT_APPLICABLE_RATIONALE))
        elif item_id in measured_by_id:
            result = measured_by_id[item_id]
            rows.append(_row(rubric_item, SCORED, TYPE_MEASURED, result.score, None, result.evidence, result.rationale))
        elif kind == TYPE_MEASURED and (answer is None or answer.score is None):
            rows.append(_row(rubric_item, UNSCORED, TYPE_JUDGED_TOOL_UNAVAILABLE, rationale=UNSCORED_RATIONALE))
        elif answer is not None and answer.score is not None:
            if kind == TYPE_MEASURED:
                kind = TYPE_JUDGED_TOOL_UNAVAILABLE
            evidence = "; ".join("%s:%d" % (ref.file, ref.line) for ref in answer.evidence)
            rows.append(_row(rubric_item, SCORED, kind, answer.score, answer.matchedAnchor, evidence, answer.rationale))
        else:
            rows.append(_row(rubric_item, UNSCORED, kind, rationale=UNSCORED_RATIONALE))
    return tuple(rows)


def summarize(rubric: Rubric, rows: Iterable[ScoreRow]) -> Summary:
    rows = tuple(rows)
    areas = []
    for area in rubric.areas:
        applicable = [row for row in rows if row.area == area.id and row.status != NOT_APPLICABLE]
        scores = [row.score for row in applicable if row.status == SCORED]
        average = sum(scores) / len(scores) if scores else None
        areas.append(AreaSummary(area.id, average, len(scores), len(applicable)))
    averages = [area.average for area in areas if area.average is not None]
    overall = sum(averages) / len(averages) if averages else None
    return Summary(tuple(areas), overall, sum(a.scored for a in areas), sum(a.total for a in areas))


SCORED_FACT, NOT_APPLICABLE_FACT, UNSCORED_FACT = "Items scored", "Items not applicable", "Items unscored"


def item_facts(rows: Iterable[ScoreRow]) -> Tuple[Tuple[str, int], ...]:
    """How many rows are scored, not applicable and unscored, as the (label, value) rows Run Info lists: the overall score leaves the last two
    out, so they say how much of the rubric it rests on."""
    counts = {SCORED: 0, NOT_APPLICABLE: 0, UNSCORED: 0}
    for row in rows:
        counts[row.status] += 1
    return (SCORED_FACT, counts[SCORED]), (NOT_APPLICABLE_FACT, counts[NOT_APPLICABLE]), (UNSCORED_FACT, counts[UNSCORED])


def scored_text(summary: Summary) -> str:
    return "scored %d of %d" % (summary.scoredItems, summary.totalItems)
