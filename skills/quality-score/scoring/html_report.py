"""The HTML report: one self-contained page, written beside the workbook by every `build`, that charts the same rows the workbook holds (area
scores, a heatmap, the items that need attention, the review findings parsed out of the Evidence column, a what-if calculator and every item's
evidence). The page loads nothing from the network: the data is embedded as JSON and `report_template.html` draws it with its own script.
The file has the workbook's name with `.html`, and an existing file is never overwritten."""
import json
import os
import re
from typing import Dict, List, Optional, Tuple

from scoring.aggregate import SCORED, TYPE_JUDGED, TYPE_MEASURED, UNSCORED, ScoreRow
from scoring.errors import OutputError
from scoring.evidence import SOURCE_LABELS, CitedFinding, parse_evidence
from scoring.presentation import (FIELD_COMMIT, FIELD_DATE, FIELD_FILES_READ, FIELD_LANGUAGES, FIELD_PROJECT, FIELD_RUBRIC_VERSION, FIELD_TOOLS_RAN,
                                  JUDGED_TOOL_UNAVAILABLE_LABEL, NOT_APPLICABLE_LABEL, STATUS_LABELS, TYPE_LABELS, WorkbookInput, report_path, run_info_fields)
from scoring.rubric import CLEAN_CODE_REVIEW, Anchors, RubricItem

TEMPLATE_FILE = "report_template.html"
DATA_PLACEHOLDER = "__DATA__"
RATIONALE_SEPARATOR = " | "  # how the judge merge joins the rationales of the slices; the merge keeps no list, so a rationale holding this text is split too
ELSEWHERE_MAX_LENGTH = 190  # a longer part has real content even when it mentions another slice
ELSEWHERE_PHRASES = ("other slice", "another slice", "holds only", "judged by the slice")  # how a judge says another slice settles the item
TITLE_SEPARATOR = ": "
RUNG_PREFIX = re.compile(r"^[1-5]: ")  # a judge may quote its anchor as "5: <sentence>"
JSON_ESCAPES = {"<": "\\u003c", ">": "\\u003e", "&": "\\u0026", "\u2028": "\\u2028", "\u2029": "\\u2029"}
ANCHOR_RUNGS = (("1", "one"), ("3", "three"), ("5", "five"))  # (rung, attribute of Anchors) for the three quoted rubric anchors
CLEAN_CODE_REVIEW_LABEL = SOURCE_LABELS[CLEAN_CODE_REVIEW]


def _finding(found: CitedFinding) -> Dict[str, str]:
    """A clean-code-review finding's text is `<title>: <message>` (a text without the separator is all title); any other source's text is
    all message."""
    title, message = "", found.text
    if found.source == CLEAN_CODE_REVIEW_LABEL:
        title, separator, tail = found.text.partition(TITLE_SEPARATOR)
        message = tail if separator else ""
    return {"loc": found.loc, "source": found.source, "rule": found.rule, "title": title, "msg": message}


def _mentions_other_slice(part: str) -> bool:
    lowered = part.lower()
    return any(phrase in lowered for phrase in ELSEWHERE_PHRASES)


def _rationale_parts(rationale: str) -> List[Dict]:
    """The slice rationales merged into a row's Rationale, each marked `elsewhere` when it only says that another slice settles the item
    (a short part that names the other slices): the page shows those dimmed. Display only, never a score."""
    return [{"text": part, "elsewhere": len(part) < ELSEWHERE_MAX_LENGTH and _mentions_other_slice(part)}
            for part in (rationale.split(RATIONALE_SEPARATOR) if rationale else [])]


def _anchor_rung(row: ScoreRow, anchors: Anchors) -> Optional[str]:
    """"1", "3" or "5" when the row quotes that rubric anchor (with or without a rung prefix), else None: the text is the judge's own."""
    quoted = RUNG_PREFIX.sub("", row.matchedAnchor or "")
    if not quoted:
        return None
    return next((rung for rung, attribute in ANCHOR_RUNGS if quoted == getattr(anchors, attribute)), None)


def _item(row: ScoreRow, rubric_item: RubricItem) -> Dict:
    plain, findings = parse_evidence(row.evidence)
    anchors = rubric_item.anchors
    return {"id": row.itemId, "area": row.area, "type": TYPE_LABELS.get(row.type, row.type), "extra": row.extra,
            "status": STATUS_LABELS.get(row.status, row.status), "score": row.score, "anchor": row.matchedAnchor,
            "anchorMatch": _anchor_rung(row, anchors), "evidence": plain, "findings": [_finding(found) for found in findings],
            "rationale": _rationale_parts(row.rationale), "applies": rubric_item.applies_to,
            "a1": anchors.one, "a3": anchors.three, "a5": anchors.five}


def _labels() -> Dict:
    """The texts the page compares against, owned here and in presentation.py so the page never spells them itself."""
    types = {"measured": TYPE_LABELS.get(TYPE_MEASURED, TYPE_MEASURED), "judged": TYPE_LABELS.get(TYPE_JUDGED, TYPE_JUDGED),
             "toolUnavailable": JUDGED_TOOL_UNAVAILABLE_LABEL}
    statuses = {"scored": STATUS_LABELS.get(SCORED, SCORED), "unscored": STATUS_LABELS.get(UNSCORED, UNSCORED), "notApplicable": NOT_APPLICABLE_LABEL}
    fields = {"date": FIELD_DATE, "project": FIELD_PROJECT, "commit": FIELD_COMMIT, "rubricVersion": FIELD_RUBRIC_VERSION,
              "languages": FIELD_LANGUAGES, "toolsRan": FIELD_TOOLS_RAN, "filesRead": FIELD_FILES_READ}
    return {"types": types, "statuses": statuses, "fields": fields}


def _distinct_findings(items: List[Dict]) -> List[Dict]:
    """Every finding once, whatever number of items it is mapped to (same location, rule and source), with the ids of the items citing it."""
    distinct: Dict[Tuple[str, str, str], Dict] = {}
    for item in items:
        for found in item["findings"]:
            entry = distinct.setdefault((found["loc"], found["rule"], found["source"]), {**found, "items": []})
            entry["items"].append(item["id"])
    return list(distinct.values())


def report_payload(workbook_input: WorkbookInput) -> Dict:
    """Everything the page draws, as plain JSON types."""
    info, summary, rubric = workbook_input.runInfo, workbook_input.summary, workbook_input.rubric
    rubric_items = {item.id: item for item in rubric.items}
    names = {area.id: area.name for area in rubric.areas}
    items = [_item(row, rubric_items[row.itemId]) for row in workbook_input.rows]
    return {"runInfo": [list(field) for field in run_info_fields(info)], "overall": summary.overall,
            "scoredItems": summary.scoredItems, "totalItems": summary.totalItems,
            "areas": [{"id": area.area, "name": names[area.area], "average": area.average, "scored": area.scored} for area in summary.areas],
            "items": items, "findings": _distinct_findings(items), "labels": _labels()}


def _embedded_json(payload: Dict) -> str:
    """The payload as JSON that is safe inside a `<script>` block: no `<`, `>`, `&` or line separator survives unescaped."""
    text = json.dumps(payload, ensure_ascii=False)
    for character, escape in JSON_ESCAPES.items():
        text = text.replace(character, escape)
    return text


def render(workbook_input: WorkbookInput) -> str:
    """The page for one run."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), TEMPLATE_FILE), encoding="utf-8") as handle:
        template = handle.read()
    return template.replace(DATA_PLACEHOLDER, _embedded_json(report_payload(workbook_input)), 1)


def _discard(path: str) -> None:
    """Removes the file `_store` created; a file that cannot be removed must not hide the failure that led here."""
    try:
        os.remove(path)
    except OSError:
        pass


def _store(path: str, page: bytes) -> None:
    """Creates `path` with an exclusive open, so an existing file is never overwritten, and fills it; a failed fill leaves no file behind."""
    with open(path, "xb") as handle:
        try:
            handle.write(page)
        except BaseException:
            _discard(path)
            raise


def write(workbook_input: WorkbookInput, workbook_path: str) -> str:
    """Writes the report beside the workbook at `workbook_path`, under its name with `.html`, and returns its path. The workbook's name is
    already unique, so the pair always shares a name; a stale report with that name is an error, never overwritten."""
    page = render(workbook_input).encode("utf-8")
    path = report_path(workbook_path)
    try:
        _store(path, page)
    except OSError as error:
        raise OutputError("cannot write the HTML report beside %s: %s" % (workbook_path, error.strerror or error)) from error
    return path
