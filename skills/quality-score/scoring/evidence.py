"""Evidence ingestion (contract C4): findings of the two optional sources, normalised to `EvidenceRecord`s and mapped to rubric item ids by
the `evidenceRules` of the rubric data. Both sources judge the project's files, never commits.
- clean-code-review is an agent skill, so its report arrives as a text file (`findings_file`): every line in the finding-line format of its
  synthesizer (`[check-id] · Severity · Name | path:line | action`) is a record, every other line is ignored.
- open-code-review is the `ocr` command: `ocr scan --format json` runs in the project folder (whole project by default) and its `comments`
  are the records (`category` is the source rule).
An absent source (no findings file, `ocr` not installed) is a normal state: no records, no note, not in `sourcesRun`. A source that
fails (unreadable file, `ocr` exits non-zero or prints something else than the scan JSON) adds a note and the run continues. A finding
that cannot be used (no location, no rubric item) is counted in one note per source, never dropped silently."""
import json
import re
from dataclasses import dataclass, replace
from typing import Dict, Iterable, List, NamedTuple, Optional, Tuple

from scoring.aggregate import SCORED
from scoring.environment import NOT_STARTED_CODE, ProcessResult
from scoring.rubric import CLEAN_CODE_REVIEW, EVIDENCE_SOURCES, OPEN_CODE_REVIEW

OCR_COMMAND = ("ocr", "scan", "--format", "json", "--audience", "agent")
OCR_SUCCESS = "success"
WILDCARD = "*"
RAN, NOT_RUN = "ran", "not run"
SOURCE_LABELS = {CLEAN_CODE_REVIEW: "clean-code-review", OPEN_CODE_REVIEW: "open-code-review"}
MAX_EVIDENCE_PER_ITEM = 10
EVIDENCE_SEPARATOR = "; "  # between the references and citations of an Evidence cell
UNRANKED = 0
SEVERITY_RANK = {"critical": 4, "major": 3, "high": 3, "moderate": 2, "medium": 2, "minor": 1, "low": 1}
FINDING_LINE = re.compile(r"^\[(?P<rule>[A-Za-z]+-\d+)\] · (?P<severity>\S+) · (?P<name>.+?) \| (?P<location>.+?) \| (?P<action>.*)$")
LOCATION = re.compile(r"^(?P<file>.+?):(?P<start>\d+)(?:-(?P<end>\d+))?$")
WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class EvidenceRecord:
    source: str
    sourceRuleId: str
    itemId: str
    severity: str
    file: str
    startLine: int
    endLine: Optional[int]
    text: str


@dataclass(frozen=True)
class SourceNote:
    source: str
    note: str


@dataclass(frozen=True)
class IngestResult:
    records: Tuple[EvidenceRecord, ...]
    sourcesRun: Tuple[str, ...]
    notes: Tuple[SourceNote, ...]


@dataclass(frozen=True)
class _Outcome:
    """What one source produced: records, whether it ran, and its notes."""
    records: Tuple[EvidenceRecord, ...] = ()
    ran: bool = False
    notes: Tuple[str, ...] = ()


def never_run(argv, cwd):
    """A process runner that starts nothing: the source behind it was not asked for, so it counts as absent."""
    return ProcessResult(NOT_STARTED_CODE, "", "not requested")


def item_for(rules: Dict[str, Dict[str, str]], source: str, rule_id: str) -> Optional[str]:
    """The item id of `rule_id` for `source`: an exact rule wins, else the longest `prefix*` that matches (a lone `*` matches every rule)."""
    source_rules = rules.get(source, {})
    if rule_id in source_rules:
        return source_rules[rule_id]
    prefixes = [rule[:-1] for rule in source_rules if rule.endswith(WILDCARD) and rule_id.startswith(rule[:-1])]
    return source_rules[max(prefixes, key=len) + WILDCARD] if prefixes else None


def _squash(text):
    return WHITESPACE.sub(" ", text).strip()


def _skipped_note(count):
    return "%d finding(s) left out: no usable location or no rubric item" % count


class Finding(NamedTuple):
    rule: str
    severity: str
    file: Optional[str]  # None when the line has no `file:line` location
    start: int
    end: Optional[int]
    text: str


def parse_finding_line(line: str) -> Optional[Finding]:
    """The finding of one clean-code-review finding line; None for any other line."""
    match = FINDING_LINE.match(line.strip())
    if match is None:
        return None
    text = "%s: %s" % (match["name"], _squash(match["action"]))
    location = LOCATION.match(match["location"].strip().strip("`"))
    if location is None:
        return Finding(match["rule"], match["severity"], None, 0, None, text)
    end = int(location["end"]) if location["end"] else None
    return Finding(match["rule"], match["severity"], location["file"], int(location["start"]), end, text)


def _clean_code_review(rules, findings_file):
    if not findings_file:
        return _Outcome()
    try:
        with open(findings_file, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError as error:
        return _Outcome(notes=("cannot read the findings file %s: %s" % (findings_file, error.strerror or error),))
    records, skipped = [], 0
    for finding in filter(None, map(parse_finding_line, lines)):
        item = item_for(rules, CLEAN_CODE_REVIEW, finding.rule) if finding.file else None
        if item is None:
            skipped += 1
        else:
            records.append(EvidenceRecord(CLEAN_CODE_REVIEW, finding.rule, item, finding.severity, finding.file, finding.start, finding.end,
                                          finding.text))
    return _Outcome(tuple(records), True, (_skipped_note(skipped),) if skipped else ())


def _failure(reason):
    return _Outcome(notes=("did not run: %s" % reason,))


def _first_line(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[0] if lines else "no output"


def _ocr_record(rules, comment):
    if not isinstance(comment, dict):
        return None
    path, start, end = comment.get("path"), comment.get("start_line"), comment.get("end_line")
    category, content = comment.get("category"), comment.get("content")
    valid = (isinstance(path, str) and path and isinstance(start, int) and not isinstance(start, bool)
             and isinstance(category, str) and isinstance(content, str))
    item = item_for(rules, OPEN_CODE_REVIEW, category) if valid else None
    if item is None:
        return None
    end = end if isinstance(end, int) and not isinstance(end, bool) and end > start else None
    severity = comment.get("severity")
    return EvidenceRecord(OPEN_CODE_REVIEW, category, item, severity if isinstance(severity, str) else "", path, start, end, _squash(content))


def _open_code_review(rules, run, project_path):
    result = run(list(OCR_COMMAND), project_path)
    if result.code == NOT_STARTED_CODE:
        return _Outcome()
    if result.code != 0:
        return _failure("exit code %d: %s" % (result.code, _first_line(result.stderr or result.stdout)))
    try:
        document = json.loads(result.stdout)
    except ValueError:
        return _failure("its output is not JSON")
    if not isinstance(document, dict) or document.get("status") != OCR_SUCCESS or not isinstance(document.get("comments", []), list):
        message = document.get("message") if isinstance(document, dict) else None
        return _failure(str(message) if message else "its output is not a successful scan")
    comments = document.get("comments", [])
    records = [record for record in (_ocr_record(rules, comment) for comment in comments) if record is not None]
    skipped = len(comments) - len(records)
    return _Outcome(tuple(records), True, (_skipped_note(skipped),) if skipped else ())


class EvidenceIngester:
    """Reads both optional sources for one project. `rules` is `Rubric.evidence_rules`, `run` the environment's process runner,
    `findings_file` the saved clean-code-review report (None when that skill was not run)."""

    def __init__(self, rules, run, findings_file=None):
        self._rules = rules
        self._run = run
        self._findings_file = findings_file

    def ingest(self, project_path: str) -> IngestResult:
        outcomes = ((CLEAN_CODE_REVIEW, _clean_code_review(self._rules, self._findings_file)),
                    (OPEN_CODE_REVIEW, _open_code_review(self._rules, self._run, project_path)))
        records, ran, notes = [], [], []
        for source, outcome in outcomes:
            records.extend(outcome.records)
            if outcome.ran:
                ran.append(source)
            notes.extend(SourceNote(source, note) for note in outcome.notes)
        return IngestResult(tuple(records), tuple(ran), tuple(notes))


def run_info_facts(result: IngestResult) -> Tuple[Tuple[str, str], ...]:
    """One Run Info row per source: `ran`, or `not run` for an absent or failed source."""
    return tuple((SOURCE_LABELS[source], RAN if source in result.sourcesRun else NOT_RUN) for source in EVIDENCE_SOURCES)


def note_lines(result: IngestResult) -> List[str]:
    return ["%s: %s" % (SOURCE_LABELS[note.source], note.note) for note in result.notes]


def _rank(record):
    return -SEVERITY_RANK.get(record.severity.lower(), UNRANKED)


def _citation(record):
    lines = str(record.startLine) if record.endLine is None else "%d-%d" % (record.startLine, record.endLine)
    return "%s:%s (%s %s: %s)" % (record.file, lines, SOURCE_LABELS[record.source], record.sourceRuleId, record.text)


class CitedFinding(NamedTuple):
    """A review finding read back out of an Evidence cell: the parts `_citation` joined."""
    loc: str
    source: str  # the label of the source (SOURCE_LABELS), not its id
    rule: str
    text: str


_SOURCE_LABELS_PATTERN = "|".join(re.escape(label) for label in SOURCE_LABELS.values())
_LINES = r":\d+(?:-\d+)?"
# Any path (parentheses, semicolons and spaces included) up to its line numbers; a path never holds line numbers that end an entry (`:3; ` or `:3` at the end).
_LOCATION = r"(?:(?!%s(?:%s|$))[^\n])+?%s" % (_LINES, re.escape(EVIDENCE_SEPARATOR), _LINES)
# What a "; " may be followed by to start the next entry: a plain `file:line` or the opening of a finding. A "; " inside a finding's message
# is no boundary: a finding only ends at a ")" that is followed by the end of the cell or by such a start.
_NEXT_ENTRY = r"(?=%s(?:;|$| \((?:%s) \S+: ))" % (_LOCATION, _SOURCE_LABELS_PATTERN)
_FINDING = re.compile(r"(?P<loc>%s) \((?P<source>%s) (?P<rule>\S+): (?P<text>.*?)\)(?=$|%s%s)"
                      % (_LOCATION, _SOURCE_LABELS_PATTERN, re.escape(EVIDENCE_SEPARATOR), _NEXT_ENTRY), re.DOTALL)
_PLAIN = re.compile(r"%s(?=$|%s)" % (_LOCATION, re.escape(EVIDENCE_SEPARATOR)))


def parse_evidence(evidence: str) -> Tuple[List[str], List[CitedFinding]]:
    """The plain `file:line` references and the review findings of an Evidence cell, each in cell order: the inverse of what `attach` writes."""
    plain: List[str] = []
    findings: List[CitedFinding] = []
    position = 0
    while position < len(evidence):
        finding = _FINDING.match(evidence, position)
        if finding:
            findings.append(CitedFinding(*finding.group("loc", "source", "rule", "text")))
            end = finding.end()
        else:
            reference = _PLAIN.match(evidence, position)
            if reference:
                end = reference.end()
            else:  # a piece that is neither: kept whole as a plain reference
                separator_at = evidence.find(EVIDENCE_SEPARATOR, position)
                end = len(evidence) if separator_at < 0 else separator_at
            plain.append(evidence[position:end])
        position = end + len(EVIDENCE_SEPARATOR) if evidence.startswith(EVIDENCE_SEPARATOR, end) else len(evidence)
    return plain, findings


def attach(rows: Iterable, records: Iterable[EvidenceRecord]):
    """The rows with the evidence of their mapped records appended to the Evidence cell, most severe first and at most
    MAX_EVIDENCE_PER_ITEM per item. Only a scored row takes evidence: an unscored or not-applicable row stays as it is."""
    by_item: Dict[str, List[EvidenceRecord]] = {}
    for record in records:
        by_item.setdefault(record.itemId, []).append(record)
    result = []
    for row in rows:
        mapped = sorted(by_item.get(row.itemId, ()), key=_rank)[:MAX_EVIDENCE_PER_ITEM]
        if row.status != SCORED or not mapped:
            result.append(row)
            continue
        cited = EVIDENCE_SEPARATOR.join(_citation(record) for record in mapped)
        result.append(replace(row, evidence=row.evidence + EVIDENCE_SEPARATOR + cited if row.evidence else cited))
    return tuple(result)
