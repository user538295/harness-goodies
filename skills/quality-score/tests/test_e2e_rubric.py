"""End to end on the whole rubric (T-8): the real entry script as a child process, canned judge output. The workbook's Rubric sheet lists
the twelve core areas and the twelve extras with their 1/3/5 anchors, and a run with `plan --no-extras` leaves the extras out of every
sheet and out of "scored X of Y". That a real judge scores a project without build or CI low, and that extras on and off agree, is covered
by the manual tests of the plan."""
import json
import os
import tempfile
import unittest

from openpyxl import load_workbook

from scoring.rubric import TEST_AREAS, load as load_rubric
from tests import test_rubric_extras, test_rubric_extras_8_12
from tests.support import RUBRIC_PATH, make_files
from tests.test_cli import report_beside, tree_hash
from tests.test_e2e_core_areas import write_results
from tests.test_e2e_profiles import ALWAYS, OVERALL_LABEL, SCORED_TEXT, SUMMARY_AREA, SUMMARY_SCORED, SUMMARY_TOTAL, run_entry

PROJECT = {"README.md": "# demo\n", "app/__init__.py": "", "app/main.py": "def main():\n    return 1\n", "app/util.py": "X = 1\n",
           "tests/test_main.py": "from app.main import main\n"}
CORE_AREA_COUNT = 12
EXTRA_TOPIC_COUNT = 12
EXTRA_TOPICS = {**test_rubric_extras.EXTRA_IDS, **test_rubric_extras_8_12.EXTRA_IDS}
RUBRIC_ID, RUBRIC_AREA, RUBRIC_TYPE, RUBRIC_EXTRA, RUBRIC_APPLIES_TO, RUBRIC_ONE, RUBRIC_THREE, RUBRIC_FIVE = range(8)
SCORES_ID, SCORES_EXTRA = 0, 3
YES, NO = "yes", "no"
SCORE = 4


def canned(item, part):
    """A judge that scores every item a plain 4 with the first file as evidence."""
    return {"score": SCORE, "notApplicable": False, "matchedAnchor": item.anchors.five, "evidence": [{"file": part["files"][0], "line": 1}],
            "rationale": "canned"}


class RubricRunCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = os.path.realpath(folder.name)
        self.project = os.path.join(root, "demo")
        self.answers = os.path.join(root, "answers")
        os.makedirs(self.answers)
        make_files(self.project, PROJECT)
        self.before = tree_hash(self.project)
        self.workbooks = []
        self.rubric = load_rubric(RUBRIC_PATH)

    def run_pipeline(self, *options):
        """plan, validate and build from inside the project with canned judge output; returns the workbook."""
        code, out, err = run_entry(["plan", *options], self.project)
        self.assertEqual((0, ""), (code, err))
        plan = json.loads(out)
        results = write_results(plan, self.answers, canned)
        code, out, err = run_entry(["validate", "--work-dir", plan["workDir"]] + results, self.project)
        self.assertEqual(0, code, err)
        code, out, err = run_entry(["build", "--work-dir", plan["workDir"]] + results, self.project)
        self.assertEqual(0, code, err)
        self.workbooks.append(out.splitlines()[0])
        self.assertEqual(self.before, tree_hash(self.project, skip=tuple(self.workbooks) + tuple(report_beside(path) for path in self.workbooks)))  # the workbooks and their reports are the only things added
        return load_workbook(self.workbooks[-1], data_only=True)

    def sheet_rows(self, workbook, name):
        return list(workbook[name].iter_rows(min_row=2, values_only=True))

    def scored_text(self, workbook):
        """(scored, total) of the closing "scored X of Y" line of the Summary sheet."""
        [text] = [cell for row in workbook["Summary"].iter_rows(values_only=True) for cell in row
                  if isinstance(cell, str) and SCORED_TEXT.match(cell)]
        return tuple(int(number) for number in SCORED_TEXT.match(text).groups())

    def area_totals(self, workbook):
        """The overall (scored, total) row of the Summary sheet and the sum of its per-area rows."""
        rows = self.sheet_rows(workbook, "Summary")
        [overall] = [row for row in rows if row[SUMMARY_AREA] == OVERALL_LABEL]
        areas = [row for row in rows if row[SUMMARY_AREA] not in (None, OVERALL_LABEL) and row[SUMMARY_SCORED] is not None]
        return (overall[SUMMARY_SCORED], overall[SUMMARY_TOTAL]), (sum(row[SUMMARY_SCORED] for row in areas), sum(row[SUMMARY_TOTAL] for row in areas))


class RubricSheetTest(RubricRunCase):
    def test_rubric_sheet_lists_core_areas_and_extras_with_anchors(self):
        rows = self.sheet_rows(self.run_pipeline(), "Rubric")
        with open(RUBRIC_PATH, encoding="utf-8") as handle:
            shipped = json.load(handle)  # compared with the file, not with the loader under test
        self.assertEqual([item["id"] for item in shipped["items"]], [row[RUBRIC_ID] for row in rows])
        for row, item in zip(rows, shipped["items"]):
            anchors = item["anchors"]
            self.assertEqual((item["area"], item["type"], YES if item["extra"] else NO, item["appliesTo"], anchors["one"], anchors["three"], anchors["five"]),
                             row[RUBRIC_AREA:], row[RUBRIC_ID])
            self.assertEqual(3, len({row[RUBRIC_ONE], row[RUBRIC_THREE], row[RUBRIC_FIVE]}), row[RUBRIC_ID])  # three different, non-empty anchors
            self.assertTrue(all(isinstance(text, str) and text.strip() for text in row[RUBRIC_ONE:]), row[RUBRIC_ID])
        core = [row for row in rows if row[RUBRIC_EXTRA] == NO]
        extras = [row for row in rows if row[RUBRIC_EXTRA] == YES]
        self.assertEqual({area["id"] for area in shipped["areas"]}, {row[RUBRIC_AREA] for row in core})
        self.assertEqual(CORE_AREA_COUNT, len({row[RUBRIC_AREA] for row in core}))
        self.assertEqual(EXTRA_TOPIC_COUNT, len(EXTRA_TOPICS))
        self.assertEqual(sorted(item_id for ids in EXTRA_TOPICS.values() for item_id in ids), sorted(row[RUBRIC_ID] for row in extras))
        for topic, ids in EXTRA_TOPICS.items():  # every one of the twelve extras is on the sheet, tagged extra
            self.assertEqual(set(ids), {row[RUBRIC_ID] for row in extras} & set(ids), topic)
        self.assertEqual(len(shipped["items"]), len(core) + len(extras))


class ExtrasOffRunTest(RubricRunCase):
    def test_extras_off_run_totals_exclude_extras(self):
        applicable = [item for item in self.rubric.items if item.applies_to == ALWAYS or item.area in TEST_AREAS]
        core_total = len([item for item in applicable if not item.extra])
        self.assertLess(core_total, len(applicable))
        off = self.run_pipeline("--no-extras")
        self.assertEqual((core_total, core_total), self.scored_text(off))
        overall, per_area = self.area_totals(off)
        self.assertEqual((core_total, core_total), overall)
        self.assertEqual(overall, per_area)
        core_ids = [item.id for item in self.rubric.items if not item.extra]
        for sheet in ("Scores", "Rubric"):  # no extra item is on any item sheet
            self.assertEqual(sorted(core_ids), sorted(row[SCORES_ID] for row in self.sheet_rows(off, sheet)), sheet)
        self.assertEqual({NO}, {row[SCORES_EXTRA] for row in self.sheet_rows(off, "Scores")})

    def test_extras_on_and_off_summaries_differ_by_exactly_the_extras(self):
        applicable = [item for item in self.rubric.items if item.applies_to == ALWAYS or item.area in TEST_AREAS]
        extras = len([item for item in applicable if item.extra])
        on_scored, on_total = self.scored_text(self.run_pipeline())
        off_scored, off_total = self.scored_text(self.run_pipeline("--no-extras"))
        self.assertEqual((len(applicable), len(applicable)), (on_scored, on_total))
        self.assertEqual((extras, extras), (on_scored - off_scored, on_total - off_total))


if __name__ == "__main__":
    unittest.main()
