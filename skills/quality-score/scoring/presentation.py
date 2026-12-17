"""What the workbook writer and the HTML report both show: the run facts, the row labels and the Run Info rows, so the two outputs cannot
disagree about a label or a date format."""
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Tuple, Union

from scoring.aggregate import NOT_APPLICABLE, TYPE_JUDGED_TOOL_UNAVAILABLE, ScoreRow, Summary
from scoring.rubric import Rubric

JUDGED_TOOL_UNAVAILABLE_LABEL = "judged (tool unavailable)"
TYPE_LABELS = {TYPE_JUDGED_TOOL_UNAVAILABLE: JUDGED_TOOL_UNAVAILABLE_LABEL}  # the row types shown differently from their internal value
NOT_APPLICABLE_LABEL = "not applicable"
STATUS_LABELS = {NOT_APPLICABLE: NOT_APPLICABLE_LABEL}  # the row statuses shown differently from their internal value; the Summary formulas compare against these texts
LIST_SEPARATOR = ", "
DATE_FORMAT = "%Y-%m-%d"
WORKBOOK_EXTENSION = ".xlsx"
REPORT_EXTENSION = ".html"
NO_COMMIT = "n/a"
FIELD_DATE, FIELD_PROJECT, FIELD_COMMIT, FIELD_RUBRIC_VERSION = "Date", "Project", "Commit", "Rubric version"
FIELD_LANGUAGES, FIELD_LAYERS, FIELD_TOOLS_RAN, FIELD_ONLINE_CHECKS, FIELD_FILES_READ = "Languages", "Layers", "Tools ran", "Online checks", "Files read"


@dataclass(frozen=True)
class RunInfo:
    date: datetime
    project: str
    commit: Optional[str]
    rubricVersion: str
    languages: Tuple[str, ...]
    layers: Tuple[str, ...]
    toolsRan: Tuple[str, ...]
    onlineChecks: Tuple[str, ...]
    filesRead: int
    sizeFacts: Tuple[Tuple[str, Union[int, str]], ...] = ()
    evidenceSources: Tuple[Tuple[str, str], ...] = ()  # (optional evidence source, "ran" or "not run")
    itemFacts: Tuple[Tuple[str, int], ...] = ()  # (label, count) of the scored, not applicable and unscored rows


@dataclass(frozen=True)
class WorkbookInput:
    rows: Tuple[ScoreRow, ...]
    summary: Summary
    runInfo: RunInfo
    rubric: Rubric


def run_info_fields(info: RunInfo) -> Tuple[Tuple[str, Union[int, str]], ...]:
    """The (field, value) rows of the Run Info sheet, in sheet order; the HTML report lists the same rows."""
    return ((FIELD_DATE, info.date.strftime(DATE_FORMAT)), (FIELD_PROJECT, info.project), (FIELD_COMMIT, info.commit or NO_COMMIT),
            (FIELD_RUBRIC_VERSION, info.rubricVersion), (FIELD_LANGUAGES, LIST_SEPARATOR.join(info.languages)),
            (FIELD_LAYERS, LIST_SEPARATOR.join(info.layers)), (FIELD_TOOLS_RAN, LIST_SEPARATOR.join(info.toolsRan)),
            (FIELD_ONLINE_CHECKS, LIST_SEPARATOR.join(info.onlineChecks)), (FIELD_FILES_READ, info.filesRead),
            *info.itemFacts, *info.sizeFacts, *info.evidenceSources)


def report_path(workbook_path: str) -> str:
    """The report that shares the workbook's name."""
    return os.path.splitext(workbook_path)[0] + REPORT_EXTENSION


def pair_taken(path: str) -> bool:
    """Whether the workbook `path` or the report that shares its name is there: the pair needs a name where both are free."""
    stem = os.path.splitext(path)[0]
    return os.path.exists(stem + WORKBOOK_EXTENSION) or os.path.exists(stem + REPORT_EXTENSION)
