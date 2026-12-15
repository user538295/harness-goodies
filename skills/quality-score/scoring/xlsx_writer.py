"""The workbook writer (contract C6): four fixed sheets in a fixed column order, written with openpyxl.
Summary holds live formulas over the Scores sheet (per-area average, scored and total, the overall mean and the text `scored X of Y`), so
editing a score cell in Excel or Numbers updates them; N/A and unscored rows have no numeric score and drop out. Every formula cell also
carries a cached value equal to what aggregate.py computed (an absent average or overall is the empty text), and the workbook recalculates on
load. The file is named `quality-score-<project>-<YYYY-MM-DD>.xlsx` and never overwrites: a clash adds `-HHMMSS`."""
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Dict, Optional, Tuple, Union

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from scoring.aggregate import NOT_APPLICABLE, SCORED, TYPE_JUDGED_TOOL_UNAVAILABLE, ScoreRow, Summary, scored_text
from scoring.errors import OutputError
from scoring.rubric import Rubric
from scoring.xlsx_cache import FULL_CALC_ON_LOAD, inject_cached_values

SUMMARY_SHEET, SCORES_SHEET, RUBRIC_SHEET, RUN_INFO_SHEET = "Summary", "Scores", "Rubric", "Run Info"
SHEET_TITLES = (SUMMARY_SHEET, SCORES_SHEET, RUBRIC_SHEET, RUN_INFO_SHEET)
SUMMARY_HEADER = ("Area", "Average", "Scored", "Total")
SCORES_HEADER = ("ID", "Area", "Type", "Extra", "Status", "Score", "Matched anchor", "Evidence", "Rationale")
RUBRIC_HEADER = ("ID", "Area", "Type", "Extra", "Applies to", "Score 1", "Score 3", "Score 5")
RUN_INFO_HEADER = ("Field", "Value")
OVERALL_LABEL = "Overall"
JUDGED_TOOL_UNAVAILABLE_LABEL = "judged (tool unavailable)"
TYPE_LABELS = {TYPE_JUDGED_TOOL_UNAVAILABLE: JUDGED_TOOL_UNAVAILABLE_LABEL}  # the row types the workbook shows differently from their internal value
NOT_APPLICABLE_LABEL = "not applicable"
STATUS_LABELS = {NOT_APPLICABLE: NOT_APPLICABLE_LABEL}  # the row statuses the workbook shows differently from their internal value; the Summary formulas compare against these texts
SCORES_AREA_COLUMN, SCORES_STATUS_COLUMN, SCORES_SCORE_COLUMN = "B", "E", "F"
FIRST_DATA_ROW = 2
LIST_SEPARATOR = ", "
DATE_FORMAT = "%Y-%m-%d"
TIME_SUFFIX_FORMAT = "%H%M%S"
FILE_PREFIX = "quality-score"
FILE_EXTENSION = ".xlsx"
UNSAFE_NAME_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
YES, NO = "yes", "no"
EMPTY_CACHE = ""
NO_COMMIT = "n/a"
MIN_COLUMN_WIDTH, COLUMN_WIDTH_PADDING = 12, 4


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


def file_name(project: str, date: datetime, clash: bool = False, now: Optional[datetime] = None) -> str:
    """`quality-score-<project>-<YYYY-MM-DD>.xlsx`, with `-HHMMSS` (of `now`) before the extension when `clash` is set."""
    safe_project = UNSAFE_NAME_CHARS.sub("-", project).strip("-") or "project"
    suffix = "-" + now.strftime(TIME_SUFFIX_FORMAT) if clash else ""
    return "%s-%s-%s%s%s" % (FILE_PREFIX, safe_project, date.strftime(DATE_FORMAT), suffix, FILE_EXTENSION)


def free_path(folder: str, project: str, date: datetime, now: datetime) -> str:
    """The path for the workbook in `folder`: never an existing file (a time suffix on a clash, then a counter if even that is taken)."""
    path = os.path.join(folder, file_name(project, date))
    if not os.path.exists(path):
        return path
    path = os.path.join(folder, file_name(project, date, True, now))
    base, counter = path[:-len(FILE_EXTENSION)], 1
    while os.path.exists(path):
        counter += 1
        path = "%s-%d%s" % (base, counter, FILE_EXTENSION)
    return path


def _text(value):
    return ILLEGAL_CHARACTERS_RE.sub("", value)


def _put(sheet, row, values):
    """Appends one row; strings stay text even when they start with `=`."""
    for column, value in enumerate(values, start=1):
        cell = sheet.cell(row=row, column=column)
        if isinstance(value, str):
            cell.value = _text(value)
            cell.data_type = "s"
        else:
            cell.value = value


def _header(sheet, titles):
    _put(sheet, 1, titles)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "A2"
    for column in range(1, len(titles) + 1):
        sheet.column_dimensions[get_column_letter(column)].width = max(MIN_COLUMN_WIDTH, len(titles[column - 1]) + COLUMN_WIDTH_PADDING)


def _scores_range(column):
    return "%s!$%s:$%s" % (SCORES_SHEET, column, column)


def _write_scores(sheet, rows):
    _header(sheet, SCORES_HEADER)
    for index, row in enumerate(rows, start=FIRST_DATA_ROW):
        _put(sheet, index, (row.itemId, row.area, TYPE_LABELS.get(row.type, row.type), YES if row.extra else NO,
                            STATUS_LABELS.get(row.status, row.status), row.score, row.matchedAnchor or "",
                            row.evidence, row.rationale))


def summary_cache(summary: Summary) -> Dict[str, object]:
    """The cached value of every Summary formula cell, from what aggregate.py computed (an absent average or overall is the empty text)."""
    cache: Dict[str, object] = {}
    for index, area in enumerate(summary.areas, start=FIRST_DATA_ROW):
        cache["B%d" % index] = EMPTY_CACHE if area.average is None else area.average
        cache["C%d" % index], cache["D%d" % index] = area.scored, area.total
    overall_row = FIRST_DATA_ROW + len(summary.areas)
    cache["B%d" % overall_row] = EMPTY_CACHE if summary.overall is None else summary.overall
    cache["C%d" % overall_row], cache["D%d" % overall_row] = summary.scoredItems, summary.totalItems
    cache["A%d" % (overall_row + 1)] = scored_text(summary)
    return cache


def _write_summary(sheet, summary):
    """Writes the Summary formulas: scored rows only feed the average and the scored count, rows that are not N/A the total."""
    _header(sheet, SUMMARY_HEADER)
    areas, score_range, statuses = _scores_range(SCORES_AREA_COLUMN), _scores_range(SCORES_SCORE_COLUMN), _scores_range(SCORES_STATUS_COLUMN)
    for index, area in enumerate(summary.areas, start=FIRST_DATA_ROW):
        _put(sheet, index, (area.area,))
        sheet["B%d" % index] = '=IFERROR(AVERAGEIFS(%s,%s,A%d,%s,"%s"),"")' % (score_range, areas, index, statuses, SCORED)
        sheet["C%d" % index] = '=COUNTIFS(%s,A%d,%s,"%s")' % (areas, index, statuses, SCORED)
        sheet["D%d" % index] = '=COUNTIFS(%s,A%d,%s,"<>%s")' % (areas, index, statuses, NOT_APPLICABLE_LABEL)
    first, last = FIRST_DATA_ROW, FIRST_DATA_ROW + len(summary.areas) - 1
    overall_row = last + 1
    _put(sheet, overall_row, (OVERALL_LABEL,))
    sheet["B%d" % overall_row] = '=IFERROR(AVERAGE(B%d:B%d),"")' % (first, last)
    sheet["C%d" % overall_row] = "=SUM(C%d:C%d)" % (first, last)
    sheet["D%d" % overall_row] = "=SUM(D%d:D%d)" % (first, last)
    sheet["A%d" % (overall_row + 1)] = '="scored "&C%d&" of "&D%d' % (overall_row, overall_row)


def _write_rubric(sheet, rubric):
    _header(sheet, RUBRIC_HEADER)
    for index, item in enumerate(rubric.items, start=FIRST_DATA_ROW):
        _put(sheet, index, (item.id, item.area, item.type, YES if item.extra else NO, item.applies_to,
                            item.anchors.one, item.anchors.three, item.anchors.five))


def _write_run_info(sheet, info):
    _header(sheet, RUN_INFO_HEADER)
    fields = (("Date", info.date.strftime(DATE_FORMAT)), ("Project", info.project), ("Commit", info.commit or NO_COMMIT),
              ("Rubric version", info.rubricVersion), ("Languages", LIST_SEPARATOR.join(info.languages)),
              ("Layers", LIST_SEPARATOR.join(info.layers)), ("Tools ran", LIST_SEPARATOR.join(info.toolsRan)),
              ("Online checks", LIST_SEPARATOR.join(info.onlineChecks)), ("Files read", info.filesRead), *info.itemFacts, *info.sizeFacts, *info.evidenceSources)
    for index, field in enumerate(fields, start=FIRST_DATA_ROW):
        _put(sheet, index, field)


def write(workbook_input: WorkbookInput, output_folder: str, now: Callable[[], datetime] = datetime.now) -> str:
    """Writes the workbook into `output_folder` (which the caller picks, never the audited project) and returns its path."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    sheets = [workbook.create_sheet(title) for title in SHEET_TITLES]
    summary_sheet, scores_sheet, rubric_sheet, run_info_sheet = sheets
    _write_summary(summary_sheet, workbook_input.summary)
    _write_scores(scores_sheet, workbook_input.rows)
    _write_rubric(rubric_sheet, workbook_input.rubric)
    _write_run_info(run_info_sheet, workbook_input.runInfo)
    workbook.calculation.fullCalcOnLoad = FULL_CALC_ON_LOAD
    path = _reserve_path(output_folder, workbook_input.runInfo.project, workbook_input.runInfo.date, now)
    try:
        workbook.save(path)
        inject_cached_values(path, {SUMMARY_SHEET: summary_cache(workbook_input.summary)}, SHEET_TITLES)
    except BaseException:
        _discard(path)
        raise
    return path


def _discard(path):
    """Removes the file `_reserve_path` created: it is ours and holds nothing usable, and a failed run must not leave a broken workbook in
    the folder. A file that cannot be removed must not hide the failure that led here."""
    try:
        os.remove(path)
    except OSError:
        pass


def _reserve_path(folder, project, date, now):
    """Creates the folder and an empty file with an exclusive open, so a file that appears meanwhile is never overwritten."""
    try:
        os.makedirs(folder, exist_ok=True)
        while True:
            path = free_path(folder, project, date, now())
            try:
                with open(path, "xb"):
                    return path
            except FileExistsError:
                continue
    except OSError as error:
        raise OutputError("cannot write into output folder %s: %s" % (folder, error.strerror or error)) from error
