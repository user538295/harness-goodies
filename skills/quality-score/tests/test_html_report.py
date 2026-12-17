"""The HTML report that `build` writes beside the workbook: the evidence cell parsed into plain references and review findings, the data
payload, the self-contained page and the never-overwriting file write."""
import json
import os
import re
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime
from unittest import mock

from scoring import html_report
from scoring import rubric as rubric_module
from scoring.aggregate import SCORED, TYPE_JUDGED, TYPE_MEASURED, UNSCORED, build_rows, summarize
from scoring.detector import REPORT_MARKER, REPORT_MARKER_SCAN_BYTES, is_own_report
from scoring.errors import OutputError
from scoring.evidence import EvidenceRecord, attach
from scoring.rubric import CLEAN_CODE_REVIEW
from scoring.xlsx_writer import file_name, free_path
from scoring.validator import EvidenceRef, JudgedScore, MergeResult
from scoring.presentation import (FIELD_COMMIT, FIELD_DATE, FIELD_FILES_READ, FIELD_LANGUAGES, FIELD_PROJECT, FIELD_RUBRIC_VERSION, FIELD_TOOLS_RAN,
                                   JUDGED_TOOL_UNAVAILABLE_LABEL, NOT_APPLICABLE_LABEL, RunInfo, WorkbookInput)
from tests.support import RUBRIC_PATH

DATE = datetime(2026, 12, 15, 9, 30, 0)
DATA_SCRIPT = re.compile(r'<script type="application/json" id="data">(?P<json>.*?)</script>', re.DOTALL)
MESSAGE_WITH_SEMICOLON = "Split `Booking`; use a discriminated union (see also: arch-10)"
RATIONALE_PARTS = ("client looks fine", "server has a gap")
ELSEWHERE_PART = "Judged on production code held by other slices; this slice holds only tests."
LONG_PART_THAT_MENTIONS_OTHER_SLICES = "The queue is drained in order and the retry limit holds under load, and the timeout is enforced; the other slices " + "x" * 200


def finding(item_id, location="src/a.py", line=7, rule="smells-04", text="Code Duplication: " + MESSAGE_WITH_SEMICOLON,
            source=CLEAN_CODE_REVIEW):
    return EvidenceRecord(source, rule, item_id, "major", location, line, None, text)


def make_input(project="demo", records=(), extras=True):
    rubric = rubric_module.load(RUBRIC_PATH)
    if not extras:
        rubric = rubric.without_extras()
    ids = [item.id for item in rubric.items]
    first = rubric.items[0]
    scores = [JudgedScore(ids[0], 5, False, first.anchors.five, (EvidenceRef("a.py", 1), EvidenceRef("b.py", 2)), " | ".join(RATIONALE_PARTS)),
              JudgedScore(ids[1], 2, False, "Somewhere between", (EvidenceRef("a.py", 3),), "weak")]
    rows = attach(build_rows(rubric, MergeResult(tuple(scores), ()), (), (ids[2],)), records)
    info = RunInfo(DATE, project, "abc1234", rubric.version, ("python",), ("core",), ("cloc",), (), 7)
    return WorkbookInput(rows, summarize(rubric, rows), info, rubric)


def page_data(page):
    return json.loads(DATA_SCRIPT.search(page).group("json"))


def page_project(page):
    return dict(page_data(page)["runInfo"])["Project"]


class FolderTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name


class PayloadTest(unittest.TestCase):
    def setUp(self):
        self.workbook = make_input(records=[finding("solid-01")])
        self.payload = html_report.report_payload(self.workbook)
        self.items = {item["id"]: item for item in self.payload["items"]}

    def test_run_facts_are_the_run_info_rows_and_nothing_else_repeats_them(self):
        facts = dict(self.payload["runInfo"])
        self.assertEqual(("demo", "2026-12-15", "abc1234", self.workbook.rubric.version, "python", "cloc", 7),
                         tuple(facts[key] for key in ("Project", "Date", "Commit", "Rubric version", "Languages", "Tools ran", "Files read")))
        self.assertEqual({"runInfo", "overall", "scoredItems", "totalItems", "areas", "items", "findings", "labels"}, set(self.payload))

    def test_the_labels_block_carries_the_constants_the_workbook_uses(self):
        self.assertEqual({"types": {"measured": TYPE_MEASURED, "judged": TYPE_JUDGED, "toolUnavailable": JUDGED_TOOL_UNAVAILABLE_LABEL},
                          "statuses": {"scored": SCORED, "unscored": UNSCORED, "notApplicable": NOT_APPLICABLE_LABEL},
                          "fields": {"date": FIELD_DATE, "project": FIELD_PROJECT, "commit": FIELD_COMMIT, "rubricVersion": FIELD_RUBRIC_VERSION,
                                     "languages": FIELD_LANGUAGES, "toolsRan": FIELD_TOOLS_RAN, "filesRead": FIELD_FILES_READ}},
                         self.payload["labels"])
        facts = dict(self.payload["runInfo"])
        self.assertTrue(set(self.payload["labels"]["fields"].values()) <= set(facts))
        self.assertTrue({item["type"] for item in self.payload["items"]} <= set(self.payload["labels"]["types"].values()))
        self.assertTrue({item["status"] for item in self.payload["items"]} <= set(self.payload["labels"]["statuses"].values()))

    def test_areas_carry_the_summary_figures_the_page_shows(self):
        self.assertEqual([(area.area, area.average, area.scored) for area in self.workbook.summary.areas],
                         [(area["id"], area["average"], area["scored"]) for area in self.payload["areas"]])
        self.assertEqual({"id", "name", "average", "scored"}, set(self.payload["areas"][0]))

    def test_a_finding_mapped_to_several_items_is_one_finding_citing_each_item(self):
        workbook = make_input(records=[finding("solid-01"), finding("solid-02"), finding("solid-01", line=9)])
        payload = html_report.report_payload(workbook)
        self.assertEqual([("src/a.py:7", ["solid-01", "solid-02"]), ("src/a.py:9", ["solid-01"])],
                         [(found["loc"], found["items"]) for found in payload["findings"]])

    def test_a_rationale_that_contains_the_separator_is_split_there(self):
        """The merge joins slice rationales with ' | ' and keeps no list, so a rationale holding that text is shown as two parts: a known limit."""
        self.assertEqual(["a", "b"], [part["text"] for part in html_report._rationale_parts("a | b")])

    def test_overall_and_counts_come_from_the_summary(self):
        summary = self.workbook.summary
        self.assertEqual(summary.overall, self.payload["overall"])
        self.assertEqual((summary.scoredItems, summary.totalItems), (self.payload["scoredItems"], self.payload["totalItems"]))
        self.assertEqual([area.id for area in self.workbook.rubric.areas], [area["id"] for area in self.payload["areas"]])

    def test_every_rubric_item_is_listed_in_rubric_order_with_its_anchors(self):
        self.assertEqual([item.id for item in self.workbook.rubric.items], [item["id"] for item in self.payload["items"]])
        first = self.workbook.rubric.items[0]
        self.assertEqual((first.anchors.one, first.anchors.three, first.anchors.five, first.applies_to),
                         tuple(self.items[first.id][key] for key in ("a1", "a3", "a5", "applies")))

    def test_a_scored_row_carries_its_references_findings_and_rationale_parts(self):
        item = self.items["solid-01"]
        self.assertEqual((5, SCORED), (item["score"], item["status"]))
        self.assertEqual(["a.py:1", "b.py:2"], item["evidence"])
        self.assertEqual(["src/a.py:7"], [found["loc"] for found in item["findings"]])
        self.assertEqual(list(RATIONALE_PARTS), [part["text"] for part in item["rationale"]])

    def test_a_rationale_part_that_says_other_slices_settle_the_item_is_marked_elsewhere(self):
        workbook = make_input()
        rationale = " | ".join(RATIONALE_PARTS + (ELSEWHERE_PART, LONG_PART_THAT_MENTIONS_OTHER_SLICES))
        rows = (replace(workbook.rows[0], rationale=rationale),) + workbook.rows[1:]
        parts = html_report.report_payload(WorkbookInput(rows, workbook.summary, workbook.runInfo, workbook.rubric))["items"][0]["rationale"]
        self.assertEqual([False, False, True, False], [part["elsewhere"] for part in parts])

    def test_every_elsewhere_phrase_marks_a_short_part_and_only_a_part_below_the_length_limit(self):
        for phrase in html_report.ELSEWHERE_PHRASES:
            short = "x " + phrase.upper() + " y"
            at_limit = short + "." * (html_report.ELSEWHERE_MAX_LENGTH - len(short))
            below = at_limit[:-1]
            self.assertEqual([(True, False)], [(html_report._rationale_parts(below)[0]["elsewhere"], html_report._rationale_parts(at_limit)[0]["elsewhere"])], phrase)

    def test_a_part_without_any_elsewhere_phrase_is_never_marked(self):
        self.assertFalse(html_report._rationale_parts("The slice reads the whole queue.")[0]["elsewhere"])

    def test_the_matched_anchor_is_named_by_its_rung_or_left_empty_for_free_text(self):
        self.assertEqual("5", self.items["solid-01"]["anchorMatch"])
        self.assertIsNone(self.items["solid-02"]["anchorMatch"])

    def test_a_matched_anchor_with_a_rung_prefix_still_names_its_rung(self):
        workbook = make_input()
        first = workbook.rubric.items[0]
        rows = (replace(workbook.rows[0], matchedAnchor="5: " + first.anchors.five),) + workbook.rows[1:]
        payload = html_report.report_payload(WorkbookInput(rows, workbook.summary, workbook.runInfo, workbook.rubric))
        self.assertEqual("5", payload["items"][0]["anchorMatch"])

    def test_not_applicable_and_unscored_rows_have_no_score_and_a_readable_status(self):
        statuses = {item["id"]: item["status"] for item in self.payload["items"]}
        self.assertEqual("not applicable", statuses["solid-03"])
        self.assertEqual(None, self.items["solid-03"]["score"])
        self.assertIn("unscored", set(statuses.values()))

    def test_a_row_type_shows_the_label_the_workbook_shows(self):
        self.assertIn("judged (tool unavailable)", {item["type"] for item in self.payload["items"]})

    def test_a_run_without_extras_lists_only_core_items(self):
        payload = html_report.report_payload(make_input(extras=False))
        self.assertEqual([False], sorted({item["extra"] for item in payload["items"]}))


class RenderTest(unittest.TestCase):
    def test_the_page_embeds_the_payload_as_json(self):
        workbook = make_input(records=[finding("solid-01")])
        page = html_report.render(workbook)
        self.assertEqual(json.loads(json.dumps(html_report.report_payload(workbook))), page_data(page))
        self.assertNotIn(html_report.DATA_PLACEHOLDER, page)

    def test_text_that_looks_like_markup_cannot_close_the_script_or_open_a_tag(self):
        hostile = "</script><img src=x onerror=alert(1)> & <!-- \u2028"
        workbook = make_input(project=hostile, records=[finding("solid-01", text="T: " + hostile)])
        page = html_report.render(workbook)
        data = DATA_SCRIPT.search(page).group("json")
        self.assertNotRegex(data, r"[<>&]")
        self.assertEqual(hostile, page_project(page))
        self.assertEqual(2, page.count("</script>"))  # the data block and the page script, nothing the project name added
        self.assertNotIn("<img src=x", page)

    def test_the_page_loads_nothing_from_the_network(self):
        page = html_report.render(make_input())
        self.assertNotRegex(page, r"""(?i)(?:src|href)\s*=\s*["']?(?:https?:)?//""")
        self.assertNotRegex(page, r"(?i)@import|url\(\s*[\"']?https?:|fetch\(|XMLHttpRequest")

    def test_a_run_with_no_scored_item_still_renders(self):
        workbook = make_input()
        rows = tuple(replace(row, status=UNSCORED, score=None) for row in workbook.rows)
        page = html_report.render(WorkbookInput(rows, summarize(workbook.rubric, rows), workbook.runInfo, workbook.rubric))
        self.assertIsNone(page_data(page)["overall"])


class TemplateTest(unittest.TestCase):
    USER_FIELDS = "id|area|loc|rule|title|msg|type|status|anchor|a1|a3|a5|applies|name"

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(os.path.dirname(html_report.__file__), html_report.TEMPLATE_FILE), encoding="utf-8") as handle:
            cls.template = handle.read()

    def test_the_page_carries_the_marker_the_detector_looks_for_near_the_top(self):
        page = html_report.render(make_input())
        self.assertIn(REPORT_MARKER, page.encode("utf-8")[:REPORT_MARKER_SCAN_BYTES])

    def test_a_text_the_run_supplies_is_never_put_into_the_page_without_esc(self):
        """A `${item.id}`-style insertion of a field that holds project or judge text must go through esc(), as the data is not markup."""
        raw = re.findall(r"\$\{\s*\w+\.(?:%s)\s*\}" % self.USER_FIELDS, self.template)
        self.assertEqual([], raw)


class WriteTest(FolderTestCase):
    def workbook_path(self, name="quality-score-demo-2026-12-15.xlsx"):
        path = os.path.join(self.folder, name)
        open(path, "wb").close()
        return path

    def test_the_report_sits_beside_the_workbook_with_the_same_name(self):
        path = html_report.write(make_input(), self.workbook_path())
        self.assertEqual(os.path.join(self.folder, "quality-score-demo-2026-12-15.html"), path)
        with open(path, encoding="utf-8") as handle:
            self.assertEqual("demo", page_project(handle.read()))

    def test_the_written_report_is_one_the_detector_passes_over(self):
        path = html_report.write(make_input(), self.workbook_path())
        self.assertTrue(is_own_report(path))

    def test_every_name_the_workbook_writer_gives_leads_to_a_report_the_detector_recognises(self):
        date, now = datetime(2026, 12, 15), datetime(2026, 12, 15, 9, 30, 0)
        names = [file_name("my project!", date), file_name("demo", date, True, now)]
        taken = os.path.join(self.folder, names[1])
        with open(taken, "wb"):
            pass
        names.append(os.path.basename(free_path(self.folder, "demo", date, now)))
        for name in names:
            with self.subTest(name=name):
                self.assertTrue(is_own_report(html_report.write(make_input(), self.workbook_path(name))))

    def test_a_link_named_like_a_report_is_not_opened(self):
        target = os.path.join(self.folder, "real.html")
        with open(target, "wb") as handle:
            handle.write(REPORT_MARKER)
        link = os.path.join(self.folder, "quality-score-demo-2026-12-15.html")
        os.symlink(target, link)
        self.assertFalse(is_own_report(link))
        self.assertTrue(is_own_report(html_report.write(make_input(), self.workbook_path("quality-score-x-2026-12-15.xlsx"))))

    def test_the_report_of_a_clashing_workbook_shares_the_workbooks_name(self):
        path = html_report.write(make_input(), self.workbook_path("quality-score-demo-2026-12-15-093000-2.xlsx"))
        self.assertEqual("quality-score-demo-2026-12-15-093000-2.html", os.path.basename(path))

    def test_an_existing_report_is_never_overwritten(self):
        workbook = self.workbook_path()
        first = html_report.write(make_input(), workbook)
        with open(first, "rb") as handle:
            before = handle.read()
        with self.assertRaisesRegex(OutputError, "File exists"):
            html_report.write(make_input(project="other"), workbook)
        with open(first, "rb") as handle:
            self.assertEqual(before, handle.read())

    def test_a_missing_folder_raises_output_error(self):
        missing = os.path.join(self.folder, "gone", "quality-score-demo-2026-12-15.xlsx")
        with self.assertRaises(OutputError):
            html_report.write(make_input(), missing)

    def test_a_failed_write_leaves_no_partial_file_behind(self):
        workbook = self.workbook_path()
        created = open  # the file really is created; only filling it fails

        def failing_open(path, mode="r", **options):
            if mode != "xb":
                return created(path, mode, **options)
            created(path, mode).close()
            handle = mock.MagicMock()
            handle.__enter__.return_value.write.side_effect = OSError("disk full")
            handle.__exit__.return_value = False
            return handle

        with mock.patch.object(html_report, "open", create=True, side_effect=failing_open):
            with self.assertRaisesRegex(OutputError, "disk full"):
                html_report.write(make_input(), workbook)
        self.assertEqual([os.path.basename(workbook)], os.listdir(self.folder))


if __name__ == "__main__":
    unittest.main()
