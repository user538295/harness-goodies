"""The xlsx writer and the cached formula values (contract C6)."""
import os
import tempfile
import unittest
import zipfile
from datetime import datetime
from unittest import mock

from openpyxl import Workbook, load_workbook

from scoring import rubric as rubric_module
from scoring.aggregate import NOT_APPLICABLE, SCORED, TYPE_JUDGED_TOOL_UNAVAILABLE, UNSCORED, build_rows, summarize
from scoring.errors import OutputError
from scoring.validator import EvidenceRef, JudgedScore, MergeResult
from scoring import xlsx_writer
from scoring.xlsx_cache import inject_cached_values
from scoring.presentation import NOT_APPLICABLE_LABEL, RunInfo, WorkbookInput
from scoring.xlsx_writer import RUBRIC_HEADER, SCORES_HEADER, SHEET_TITLES, file_name, free_path, summary_cache, write
from tests.support import RUBRIC_PATH

DATE = datetime(2026, 12, 15, 9, 30, 0)
LATER = datetime(2026, 12, 15, 14, 5, 7)


def make_input(project="demo", scores=None, rubric=None):
    rubric = rubric or rubric_module.load(RUBRIC_PATH)
    ids = [item.id for item in rubric.items]
    scores = [JudgedScore(ids[0], 5, False, "Best", (EvidenceRef("a.py", 1),), "=why <b> & more"),
              JudgedScore(ids[1], 3, False, "Fine", (EvidenceRef("a.py", 2),), "ok")] if scores is None else scores
    rows = build_rows(rubric, MergeResult(tuple(scores), ()), (), (ids[2],))  # the third item does not apply to the project
    info = RunInfo(DATE, project, "abc123", rubric.version, ("python",), ("core",), ("cloc",), (), 7)
    return WorkbookInput(rows, summarize(rubric, rows), info, rubric)


class FolderTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name


class FileNameTest(FolderTestCase):
    def test_file_name_adds_time_suffix_only_on_clash(self):
        self.assertEqual("quality-score-demo-2026-12-15.xlsx", file_name("demo", DATE))
        self.assertEqual("quality-score-demo-2026-12-15-140507.xlsx", file_name("demo", DATE, True, LATER))
        self.assertEqual("quality-score-a-b-2026-12-15.xlsx", file_name("a/b", DATE))
        first = free_path(self.folder, "demo", DATE, LATER)
        self.assertEqual("quality-score-demo-2026-12-15.xlsx", os.path.basename(first))
        open(first, "wb").close()
        second = free_path(self.folder, "demo", DATE, LATER)
        self.assertEqual("quality-score-demo-2026-12-15-140507.xlsx", os.path.basename(second))
        open(second, "wb").close()
        self.assertEqual("quality-score-demo-2026-12-15-140507-2.xlsx", os.path.basename(free_path(self.folder, "demo", DATE, LATER)))

    def test_a_stale_report_with_the_name_makes_the_pair_take_the_next_free_name(self):
        open(os.path.join(self.folder, "quality-score-demo-2026-12-15.html"), "wb").close()
        first = free_path(self.folder, "demo", DATE, LATER)
        self.assertEqual("quality-score-demo-2026-12-15-140507.xlsx", os.path.basename(first))
        open(os.path.join(self.folder, "quality-score-demo-2026-12-15-140507.html"), "wb").close()
        self.assertEqual("quality-score-demo-2026-12-15-140507-2.xlsx", os.path.basename(free_path(self.folder, "demo", DATE, LATER)))

    def test_write_never_overwrites_an_existing_file(self):
        first = write(make_input(), self.folder, lambda: LATER)
        with open(first, "rb") as handle:
            before = handle.read()
        second = write(make_input(), self.folder, lambda: LATER)
        third = write(make_input(), self.folder, lambda: LATER)
        self.assertEqual(3, len({first, second, third}))
        with open(first, "rb") as handle:
            self.assertEqual(before, handle.read())

    def test_write_into_a_file_or_unwritable_folder_raises_output_error(self):
        blocker = os.path.join(self.folder, "file")
        open(blocker, "w").close()
        with self.assertRaises(OutputError):
            write(make_input(), blocker)
        locked = os.path.join(self.folder, "locked")
        os.mkdir(locked, 0o500)
        self.addCleanup(os.chmod, locked, 0o700)
        if os.access(locked, os.W_OK):
            self.skipTest("folder permissions are not enforced")
        with self.assertRaises(OutputError):
            write(make_input(), locked)

    def test_failed_save_leaves_no_file_behind(self):
        with mock.patch.object(Workbook, "save", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                write(make_input(), self.folder)
        self.assertEqual([], os.listdir(self.folder))

    def test_a_file_that_cannot_be_removed_does_not_hide_why_the_write_failed(self):
        with mock.patch.object(Workbook, "save", side_effect=OSError("disk full")), mock.patch.object(xlsx_writer.os, "remove", side_effect=PermissionError):
            with self.assertRaisesRegex(OSError, "disk full"):
                write(make_input(), self.folder)

    def test_failed_cache_injection_leaves_no_workbook_or_temporary_file_behind(self):
        with mock.patch.object(xlsx_writer, "inject_cached_values", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                write(make_input(), self.folder)
        self.assertEqual([], os.listdir(self.folder))


class CacheTest(FolderTestCase):
    def saved(self, formulas):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "S"
        for ref, formula in formulas.items():
            sheet[ref] = formula
        path = os.path.join(self.folder, "c.xlsx")
        workbook.save(path)
        return path

    def sheet_xml(self, path):
        with zipfile.ZipFile(path) as archive:
            return archive.read("xl/worksheets/sheet1.xml").decode("utf-8")

    def test_cache_escapes_xml_and_marks_text_results(self):
        path = self.saved({"A1": "=1+1", "A2": '="x"', "A3": '=""'})
        inject_cached_values(path, {"S": {"A1": 2.5, "A2": "a<b & c>d", "A3": ""}}, ["S"])
        xml = self.sheet_xml(path)
        self.assertIn('<c r="A2" t="str"><f>"x"</f><v>a&lt;b &amp; c&gt;d</v></c>', xml)
        self.assertIn('<c r="A3" t="str"><f>""</f><v></v></c>', xml)
        self.assertIn("<f>1+1</f><v>2.5</v>", xml)
        self.assertNotIn("<v />", xml)
        self.assertEqual("a<b & c>d", load_workbook(path, data_only=True)["S"]["A2"].value)

    def test_cache_matches_formula_results(self):
        data = make_input()
        cache = summary_cache(data.summary)
        areas = data.summary.areas
        for index, area in enumerate(areas, start=2):
            self.assertEqual("" if area.average is None else area.average, cache["B%d" % index])
            self.assertEqual((area.scored, area.total), (cache["C%d" % index], cache["D%d" % index]))
        overall_row = len(areas) + 2
        self.assertEqual(data.summary.overall, cache["B%d" % overall_row])
        self.assertEqual("scored %d of %d" % (data.summary.scoredItems, data.summary.totalItems), cache["A%d" % (overall_row + 1)])
        self.assertEqual({"B", "C", "D"}, {ref[0] for ref in cache if ref[1:] == str(overall_row)})

    def test_failed_injection_removes_its_temporary_file_and_keeps_the_workbook(self):
        path = self.saved({"A1": "=1+1"})
        with mock.patch("scoring.xlsx_cache.shutil.move", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                inject_cached_values(path, {"S": {"A1": 2}}, ["S"])
        self.assertEqual(["c.xlsx"], os.listdir(self.folder))
        self.assertEqual("=1+1", load_workbook(path)["S"]["A1"].value)

    def test_empty_text_cache_is_written_as_explicit_string_value(self):
        path = self.saved({"A1": '=""'})
        inject_cached_values(path, {"S": {"A1": ""}}, ["S"])
        self.assertIn('<c r="A1" t="str"><f>""</f><v></v></c>', self.sheet_xml(path))


class WorkbookTest(FolderTestCase):
    def test_workbook_has_four_fixed_sheets_and_one_row_per_item(self):
        data = make_input()
        workbook = load_workbook(write(data, self.folder))
        self.assertEqual(["Summary", "Scores", "Rubric", "Run Info"], workbook.sheetnames)
        self.assertEqual(SHEET_TITLES, tuple(workbook.sheetnames))
        scores = workbook["Scores"]
        self.assertEqual(list(SCORES_HEADER), [c.value for c in scores[1]])
        self.assertEqual(list(RUBRIC_HEADER), [c.value for c in workbook["Rubric"][1]])
        ids = [item.id for item in data.rubric.items]
        self.assertEqual(ids, [scores.cell(row=r, column=1).value for r in range(2, scores.max_row + 1)])
        self.assertEqual(ids, [workbook["Rubric"].cell(row=r, column=1).value for r in range(2, workbook["Rubric"].max_row + 1)])
        self.assertEqual("=why <b> & more", scores["I2"].value)
        self.assertEqual("s", scores["I2"].data_type)
        summary = workbook["Summary"]
        self.assertTrue(summary["B2"].value.startswith("=IFERROR(AVERAGEIFS(Scores!$F:$F,Scores!$B:$B,A2,"))
        self.assertIn("COUNTIFS(Scores!$B:$B,A2", summary["C2"].value)
        with zipfile.ZipFile(os.path.join(self.folder, os.listdir(self.folder)[0])) as archive:
            self.assertIn('fullCalcOnLoad="1"', archive.read("xl/workbook.xml").decode("utf-8"))

    def test_scores_sheet_types_tool_unavailable_rows_with_the_display_label(self):
        data = make_input()
        by_id = {row.itemId: row for row in data.rows}
        unavailable = {item_id for item_id, row in by_id.items() if row.type == TYPE_JUDGED_TOOL_UNAVAILABLE}
        self.assertTrue(unavailable)  # the shipped rubric has measured items with no tool result
        scores = load_workbook(write(data, self.folder))["Scores"]
        types = {scores.cell(row=r, column=1).value: scores.cell(row=r, column=3).value for r in range(2, scores.max_row + 1)}
        self.assertEqual({"judged (tool unavailable)"}, {types[item_id] for item_id in unavailable})
        self.assertLessEqual(set(types.values()) - {"judged (tool unavailable)"}, {"measured", "judged"})
        for item_id in set(types) - unavailable:
            self.assertEqual(by_id[item_id].type, types[item_id])

    def test_scores_sheet_status_shows_the_display_labels(self):  # plan C6: "scored", "not applicable" or "unscored"
        data = make_input()
        by_id = {row.itemId: row for row in data.rows}
        self.assertEqual({SCORED, NOT_APPLICABLE, UNSCORED}, {row.status for row in data.rows})  # the fixture shows every status
        scores = load_workbook(write(data, self.folder))["Scores"]
        statuses = {scores.cell(row=r, column=1).value: scores.cell(row=r, column=5).value for r in range(2, scores.max_row + 1)}
        self.assertEqual({"scored", NOT_APPLICABLE_LABEL, "unscored"}, set(statuses.values()))
        for item_id, status in statuses.items():
            self.assertEqual({SCORED: "scored", NOT_APPLICABLE: NOT_APPLICABLE_LABEL, UNSCORED: "unscored"}[by_id[item_id].status], status)

    def test_summary_formulas_match_the_status_texts_in_the_scores_sheet(self):  # a live recount only works when both sides use the same text
        book = load_workbook(write(make_input(), self.folder))
        shown = {cell.value for cell in book["Scores"]["E"][1:]}
        formula = book["Summary"]["D2"].value
        self.assertIn(NOT_APPLICABLE_LABEL, shown)
        self.assertIn('"<>%s"' % NOT_APPLICABLE_LABEL, formula)
        self.assertIn('"scored"', book["Summary"]["C2"].value)
        self.assertIn("scored", shown)

    def test_rubric_sheet_types_are_the_item_types(self):
        data = make_input()
        rubric_sheet = load_workbook(write(data, self.folder))["Rubric"]
        self.assertEqual([item.type for item in data.rubric.items],
                         [rubric_sheet.cell(row=r, column=3).value for r in range(2, rubric_sheet.max_row + 1)])

    def test_workbook_scored_total_and_overall_match_scores_sheet(self):
        data = make_input()
        cached = load_workbook(write(data, self.folder), data_only=True)
        scores, summary = cached["Scores"], cached["Summary"]
        rows = [[scores.cell(row=r, column=c).value for c in range(1, 7)] for r in range(2, scores.max_row + 1)]
        averages, scored_total, total = [], 0, 0
        for index, area in enumerate(data.summary.areas, start=2):
            mine = [r for r in rows if r[1] == area.area and r[4] != NOT_APPLICABLE_LABEL]
            numbers = [r[5] for r in mine if r[4] == "scored"]
            self.assertEqual(len(numbers), summary.cell(row=index, column=3).value)
            self.assertEqual(len(mine), summary.cell(row=index, column=4).value)
            average = summary.cell(row=index, column=2).value
            if numbers:
                self.assertAlmostEqual(sum(numbers) / len(numbers), average)
                averages.append(sum(numbers) / len(numbers))
            else:
                self.assertEqual("", average or "")
            scored_total, total = scored_total + len(numbers), total + len(mine)
        overall_row = len(data.summary.areas) + 2
        self.assertAlmostEqual(sum(averages) / len(averages), summary.cell(row=overall_row, column=2).value)
        self.assertEqual(scored_total, summary.cell(row=overall_row, column=3).value)
        self.assertEqual(total, summary.cell(row=overall_row, column=4).value)
        self.assertEqual("scored %d of %d" % (scored_total, total), summary.cell(row=overall_row + 1, column=1).value)
        self.assertEqual(2, scored_total)

    def test_workbook_summary_formulas_exclude_not_applicable_and_unscored_rows(self):
        formulas = load_workbook(write(make_input(), self.folder))["Summary"]
        self.assertIn('Scores!$E:$E,"scored"', formulas["B2"].value)
        self.assertIn('Scores!$E:$E,"scored"', formulas["C2"].value)
        self.assertIn('Scores!$E:$E,"<>not applicable"', formulas["D2"].value)

    def test_workbook_every_formula_cell_has_cached_value(self):
        data = make_input()
        path = write(data, self.folder)
        formulas, values = load_workbook(path), load_workbook(path, data_only=True)
        absent = {"B%d" % index for index, area in enumerate(data.summary.areas, start=2) if area.average is None}
        count = 0
        for sheet in formulas:
            for row in sheet.iter_rows():
                for cell in row:
                    if cell.data_type == "f":
                        count += 1
                        cached = values[sheet.title][cell.coordinate].value
                        if sheet.title == "Summary" and cell.coordinate in absent:
                            self.assertIsNone(cached)
                        else:
                            self.assertIsNotNone(cached, cell.coordinate)
        self.assertGreater(count, 0)
        self.assertTrue(absent)
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
        for sheet_file in ("sheet1", "sheet2", "sheet3", "sheet4"):
            with zipfile.ZipFile(path) as archive:
                text = archive.read("xl/worksheets/%s.xml" % sheet_file).decode("utf-8")
            self.assertNotIn("<v />", text)
            self.assertNotIn("<v/>", text)
        self.assertEqual(len(absent), xml.count("<v></v>"))
        for ref in absent:
            self.assertRegex(xml, r'<c r="%s"[^>]*t="str"><f>[^<]*</f><v></v></c>' % ref)

    def test_run_info_commit_is_na_when_absent(self):
        data = make_input()
        data = WorkbookInput(data.rows, data.summary, RunInfo(DATE, "demo", None, "v", (), (), (), (), 0), data.rubric)
        sheet = load_workbook(write(data, self.folder))["Run Info"]
        self.assertEqual("n/a", next(r[1].value for r in sheet.iter_rows() if r[0].value == "Commit"))

    def test_two_runs_share_item_ids_and_rubric_version(self):
        first = load_workbook(write(make_input("one"), self.folder))
        second = load_workbook(write(make_input("two", scores=[]), self.folder))
        column = lambda book, name: [c.value for c in book[name]["A"]][1:]
        self.assertEqual(column(first, "Scores"), column(second, "Scores"))
        self.assertEqual(column(first, "Rubric"), column(second, "Rubric"))
        version = lambda book: next(row[1].value for row in book["Run Info"].iter_rows() if row[0].value == "Rubric version")
        self.assertEqual(version(first), version(second))
        self.assertEqual(rubric_module.RUBRIC_VERSION, version(first))


if __name__ == "__main__":
    unittest.main()
