"""Evidence ingestion of clean-code-review findings and `ocr scan` output (contract C4)."""
import json
import os
import tempfile
import unittest
from datetime import datetime

from openpyxl import load_workbook

from scoring import rubric as rubric_module
from scoring.aggregate import build_rows, summarize
from scoring.environment import NOT_STARTED_CODE, ProcessResult
from scoring.evidence import (CLEAN_CODE_REVIEW, MAX_EVIDENCE_PER_ITEM, NOT_RUN, OCR_COMMAND, OPEN_CODE_REVIEW, RAN, EvidenceIngester,
                              CitedFinding, IngestResult, EvidenceRecord, _citation, attach, item_for, note_lines, parse_evidence, parse_finding_line,
                              run_info_facts)
from scoring.validator import EvidenceRef, JudgedScore, MergeResult
from scoring.presentation import RunInfo, WorkbookInput
from scoring.xlsx_writer import write
from tests.support import RUBRIC_PATH, make_files

RULES = rubric_module.load(RUBRIC_PATH).evidence_rules
CCR_REPORT = """## Clean Code Review

**3 findings** (post-deduplication)

### `src/service.ts`

[solid-05] · Major · Dependency Inversion Principle | src/service.ts:14 | Replace direct dependency on PostgresClient with an interface
[clarity-08] · Moderate · Magic Numbers/Strings | src/other.ts:12-15 | Extract 365 into named constant DAYS_IN_YEAR
[safety-01] · Critical · Resource Leak | (location unknown) | Wrap FileStream in a using block
[nope-99] · Minor · Unknown Check | src/x.ts:3 | Whatever
"""
OCR_OUTPUT = {"status": "success", "comments": [
    {"path": "a.py", "content": "Remove the\n  unused parameters.", "start_line": 2, "end_line": 2, "category": "maintainability", "severity": "low"},
    {"path": "a.py", "content": "Do not eval input.", "start_line": 4, "end_line": 6, "category": "security", "severity": "critical"},
    {"path": "a.py", "content": "no line", "category": "bug", "severity": "high"},
]}


def ocr_run(output=None, code=0, stderr=""):
    calls = []

    def run(argv, cwd):
        calls.append((list(argv), cwd))
        return ProcessResult(code, json.dumps(OCR_OUTPUT if output is None else output) if not isinstance(output, str) else output, stderr)
    run.calls = calls
    return run


def no_ocr(argv, cwd):
    return ProcessResult(NOT_STARTED_CODE, "", "not found")


class FolderTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def report(self, text=CCR_REPORT):
        make_files(self.folder, {"report.txt": text})
        return os.path.join(self.folder, "report.txt")


class ParseTest(unittest.TestCase):
    def test_parse_finding_line_to_evidence_record(self):
        finding = parse_finding_line("[solid-05] · Major · Dependency Inversion Principle | src/service.ts:14 | Inject a port | not split")
        self.assertEqual(("solid-05", "Major", "src/service.ts", 14, None), finding[:5])
        self.assertEqual("Dependency Inversion Principle: Inject a port | not split", finding.text)
        ranged = parse_finding_line("[clarity-08] · Moderate · Magic Numbers | `a/b.ts:12-15` | Extract")
        self.assertEqual(("a/b.ts", 12, 15), (ranged.file, ranged.start, ranged.end))
        self.assertIsNone(parse_finding_line("### `src/service.ts`"))
        self.assertIsNone(parse_finding_line("[safety-01] · Critical · Leak | (location unknown) | Wrap").file)

    def test_map_rule_to_rubric_item(self):
        self.assertEqual("solid-05", item_for(RULES, CLEAN_CODE_REVIEW, "solid-05"))
        self.assertEqual("solid-01", item_for(RULES, CLEAN_CODE_REVIEW, "solid-08"))  # no exact rule: the solid-* prefix
        self.assertEqual("readability-01", item_for(RULES, CLEAN_CODE_REVIEW, "clarity-03"))  # exact beats the clarity-* prefix
        self.assertEqual("clean-code-01", item_for(RULES, CLEAN_CODE_REVIEW, "clarity-17"))
        self.assertEqual("code-structure-01", item_for(RULES, CLEAN_CODE_REVIEW, "clarity-16"))
        self.assertEqual("antipatterns-01", item_for(RULES, OPEN_CODE_REVIEW, "maintainability"))
        self.assertEqual("clean-code-01", item_for(RULES, OPEN_CODE_REVIEW, "anything-else"))
        self.assertIsNone(item_for(RULES, CLEAN_CODE_REVIEW, "nope-99"))
        longest = {CLEAN_CODE_REVIEW: {"a-*": "one", "a-b*": "two"}}
        self.assertEqual("two", item_for(longest, CLEAN_CODE_REVIEW, "a-bc"))

    def test_shipped_rules_cover_every_clean_code_review_check(self):
        for group, count in (("clarity", 18), ("smells", 27), ("solid", 15), ("arch", 18), ("tests", 13), ("safety", 32), ("ddd", 9)):
            for number in range(1, count + 1):
                self.assertIsNotNone(item_for(RULES, CLEAN_CODE_REVIEW, "%s-%02d" % (group, number)))


MESSAGE_WITH_SEMICOLON = "Split `Booking`; use a discriminated union (see also: arch-10)"


class ParseEvidenceTest(unittest.TestCase):
    def test_plain_references_stay_plain(self):
        self.assertEqual((["a.py:1", "dir/b.py:20-25"], []), parse_evidence("a.py:1; dir/b.py:20-25"))

    def test_an_empty_cell_has_no_references_and_no_findings(self):
        self.assertEqual(([], []), parse_evidence(""))

    def test_a_finding_with_a_semicolon_in_its_message_stays_one_finding(self):
        cell = "a.py:1; src/x.py:7 (clean-code-review smells-04: Code Duplication: %s); b.py:2" % MESSAGE_WITH_SEMICOLON
        self.assertEqual((["a.py:1", "b.py:2"], [CitedFinding("src/x.py:7", "clean-code-review", "smells-04", "Code Duplication: " + MESSAGE_WITH_SEMICOLON)]),
                         parse_evidence(cell))

    def test_a_message_that_contains_a_reference_shaped_part_stays_one_finding(self):
        message = "Duplicated in a.py:3; keep one"
        cell = "src/x.py:7 (open-code-review R1: see; a.py:3; %s); b.py:2" % message
        self.assertEqual((["b.py:2"], [CitedFinding("src/x.py:7", "open-code-review", "R1", "see; a.py:3; " + message)]), parse_evidence(cell))

    def test_a_finding_with_a_line_range_keeps_its_source(self):
        self.assertEqual((["t.py:4"], [CitedFinding("s.py:3-9", "open-code-review", "R12", "Unused variable x")]),
                         parse_evidence("s.py:3-9 (open-code-review R12: Unused variable x); t.py:4"))

    def test_a_file_name_with_a_space_is_one_reference(self):
        self.assertEqual((["my file.py:3", "b.py:4"], []), parse_evidence("my file.py:3; b.py:4"))

    def test_what_attach_writes_parses_back_to_the_cited_records(self):
        """The parser reads the format `_citation` writes: if one changes without the other, this fails."""
        records = [EvidenceRecord(CLEAN_CODE_REVIEW, "smells-04", "solid-01", "major", "src/a.py", 7, None, "Duplication: " + MESSAGE_WITH_SEMICOLON),
                   EvidenceRecord(OPEN_CODE_REVIEW, "R12", "solid-01", "low", "src/b.py", 3, 9, "Unused; a.py:3; x")]
        cell = "x.py:1; " + "; ".join(_citation(record) for record in records)
        self.assertEqual((["x.py:1"], [CitedFinding("src/a.py:7", "clean-code-review", "smells-04", records[0].text),
                                       CitedFinding("src/b.py:3-9", "open-code-review", "R12", records[1].text)]), parse_evidence(cell))

    def test_awkward_paths_and_messages_round_trip(self):
        for path in ("app/(auth)/page.tsx", "src/a;b.py", "my dir/(x); y.py", "a (b) c.py"):
            for text in ("plain", "Title: with (parens) and; semicolons", "ends with paren (x)"):
                record = EvidenceRecord(OPEN_CODE_REVIEW, "R1", "solid-01", "low", path, 3, 5, text)
                other = EvidenceRecord(CLEAN_CODE_REVIEW, "s-1", "solid-01", "low", "z.py", 1, None, "t")
                cell = "; ".join(["p/(q).py:9", _citation(record), _citation(other)])
                self.assertEqual((["p/(q).py:9"], [CitedFinding("%s:3-5" % path, "open-code-review", "R1", text),
                                                   CitedFinding("z.py:1", "clean-code-review", "s-1", "t")]), parse_evidence(cell), (path, text))


class IngestTest(FolderTestCase):
    def test_absent_source_run_info_shows_not_run(self):
        result = EvidenceIngester(RULES, no_ocr).ingest(self.folder)
        self.assertEqual(IngestResult((), (), ()), result)
        self.assertEqual((("clean-code-review", NOT_RUN), ("open-code-review", NOT_RUN)), run_info_facts(result))
        rubric = rubric_module.load(RUBRIC_PATH)
        rows = build_rows(rubric, MergeResult((), ()), (), ())
        info = RunInfo(datetime(2026, 12, 15), "demo", None, rubric.version, (), (), (), (), 0, evidenceSources=run_info_facts(result))
        path = write(WorkbookInput(attach(rows, result.records), summarize(rubric, rows), info, rubric), self.folder)
        sheet = load_workbook(path)["Run Info"]
        values = {sheet.cell(row=index, column=1).value: sheet.cell(row=index, column=2).value for index in range(2, sheet.max_row + 1)}
        self.assertEqual(NOT_RUN, values["clean-code-review"])
        self.assertEqual(NOT_RUN, values["open-code-review"])

    def test_failing_ocr_stub_visible_note_run_continues(self):
        for run in (ocr_run(code=1, stderr="no provider configured\nmore"), ocr_run(output="not json"), ocr_run(output={"status": "error", "message": "boom"})):
            with self.subTest(run=run):
                result = EvidenceIngester(RULES, run, self.report()).ingest(self.folder)
                self.assertEqual((CLEAN_CODE_REVIEW,), result.sourcesRun)
                ocr_notes = [note for note in result.notes if note.source == OPEN_CODE_REVIEW]
                self.assertEqual(1, len(ocr_notes))
                self.assertTrue(ocr_notes[0].note.startswith("did not run:"))
                self.assertIn("open-code-review: did not run:", "\n".join(note_lines(result)))
                self.assertEqual({CLEAN_CODE_REVIEW}, {record.source for record in result.records})
        self.assertIn("no provider configured", EvidenceIngester(RULES, ocr_run(code=1, stderr="no provider configured\nmore"), None).ingest(self.folder).notes[0].note)

    def test_fixture_findings_add_evidence_to_items(self):
        run = ocr_run()
        result = EvidenceIngester(RULES, run, self.report()).ingest(self.folder)
        self.assertEqual([(list(OCR_COMMAND), self.folder)], run.calls)
        self.assertEqual((CLEAN_CODE_REVIEW, OPEN_CODE_REVIEW), result.sourcesRun)
        self.assertEqual((("clean-code-review", RAN), ("open-code-review", RAN)), run_info_facts(result))
        by_rule = {record.sourceRuleId: record for record in result.records}
        self.assertEqual({"solid-05", "clarity-08", "maintainability", "security"}, set(by_rule))
        self.assertEqual(("solid-05", "src/service.ts", 14, None), (by_rule["solid-05"].itemId, by_rule["solid-05"].file, by_rule["solid-05"].startLine, by_rule["solid-05"].endLine))
        self.assertEqual((12, 15), (by_rule["clarity-08"].startLine, by_rule["clarity-08"].endLine))
        self.assertEqual((4, 6, "Do not eval input."), (by_rule["security"].startLine, by_rule["security"].endLine, by_rule["security"].text))
        self.assertEqual("Remove the unused parameters.", by_rule["maintainability"].text)
        self.assertEqual(2, len(result.notes))  # the unlocated and unmapped ccr findings, and the ocr comment without a line
        rubric = rubric_module.load(RUBRIC_PATH)
        scores = [JudgedScore(item, 3, False, "Fine", (EvidenceRef("a.py", 1),), "ok") for item in ("solid-05", "security-01", "clean-code-03")]
        rows = attach(build_rows(rubric, MergeResult(tuple(scores), ()), (), ()), result.records)
        by_id = {row.itemId: row for row in rows}
        self.assertEqual("a.py:1; src/service.ts:14 (clean-code-review solid-05: Dependency Inversion Principle: Replace direct dependency on "
                         "PostgresClient with an interface)", by_id["solid-05"].evidence)
        self.assertTrue(by_id["security-01"].evidence.startswith("a.py:1; a.py:4-6 (open-code-review security: Do not eval input.)"))
        self.assertIn("src/other.ts:12-15 (clean-code-review clarity-08", by_id["clean-code-03"].evidence)
        self.assertEqual("", by_id["antipatterns-01"].evidence)  # unscored rows take no evidence
        self.assertEqual("", by_id["readability-01"].evidence)

    def test_unreadable_findings_file_is_a_note(self):
        result = EvidenceIngester(RULES, no_ocr, os.path.join(self.folder, "absent.txt")).ingest(self.folder)
        self.assertEqual((), result.sourcesRun)
        self.assertEqual(CLEAN_CODE_REVIEW, result.notes[0].source)
        self.assertIn("cannot read the findings file", result.notes[0].note)

    def test_attach_keeps_the_most_severe_findings_within_the_cap(self):
        from scoring.evidence import EvidenceRecord
        records = [EvidenceRecord(OPEN_CODE_REVIEW, "bug", "solid-01", "low", "f.py", number, None, "t") for number in range(1, 30)]
        records.append(EvidenceRecord(OPEN_CODE_REVIEW, "bug", "solid-01", "critical", "f.py", 99, None, "t"))
        rubric = rubric_module.load(RUBRIC_PATH)
        scores = (JudgedScore("solid-01", 3, False, "Fine", (EvidenceRef("a.py", 1),), "ok"),)
        row = next(row for row in attach(build_rows(rubric, MergeResult(scores, ()), (), ()), records) if row.itemId == "solid-01")
        cited = row.evidence.split("; ")[1:]
        self.assertEqual(MAX_EVIDENCE_PER_ITEM, len(cited))
        self.assertTrue(cited[0].startswith("f.py:99 "))


if __name__ == "__main__":
    unittest.main()
