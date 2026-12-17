"""End to end on the core areas (T-7): the real entry script as a child process on a project without any tests, canned judge output. A project
that has no tests keeps its test items in the scored rows and in the totals, low and with evidence of the absence, never not applicable.
That a real judge scores them 2 or lower is covered by the manual test of the plan."""
import json
import os
import tempfile
import unittest

from openpyxl import load_workbook

from scoring.judge_prompts import judged_items
from scoring.rubric import TEST_AREAS, load as load_rubric
from scoring.workdir import load as load_plan
from tests.support import RUBRIC_PATH, make_files
from tests.test_cli import report_beside, tree_hash
from tests.test_e2e_profiles import ALWAYS, OVERALL_LABEL, SUMMARY_AREA, SUMMARY_SCORED, SUMMARY_TOTAL, run_entry

NO_TESTS = {"README.md": "# demo\n", "app/__init__.py": "", "app/main.py": "def main():\n    return 1\n", "app/util.py": "X = 1\n"}
ABSENT_SCORE = 1
SCORED, UNSCORED, NOT_APPLICABLE = "scored", "unscored", "not applicable"
SCORES_ID, SCORES_STATUS, SCORES_SCORE, SCORES_EVIDENCE = 0, 4, 5, 7
ABSENCE_RATIONALE = "The project has no tests."


def write_results(plan, folder, answer):
    """One canned answer per slice; `answer(item, part)` gives the item's dict without `itemId`."""
    saved = load_plan(plan["workDir"])
    items = judged_items(load_rubric(saved.rubric_path), saved.profile.layers)
    paths = []
    for part in plan["slices"]:
        scores = [dict(answer(item, part), itemId=item.id) for item in items]
        path = os.path.join(folder, part["id"] + ".result.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"sliceId": part["id"], "scores": scores, "assignedFiles": part["files"], "filesRead": part["files"]}, handle)
        paths.append(path)
    return paths


def absence_aware(item, part):
    """A judge that finds no tests: the test items score low with the first file as evidence; everything else is a plain 4."""
    evidence = [{"file": part["files"][0], "line": 1}]
    if item.area in TEST_AREAS:
        return {"score": ABSENT_SCORE, "notApplicable": False, "matchedAnchor": item.anchors.one, "evidence": evidence,
                "rationale": ABSENCE_RATIONALE}
    return {"score": 4, "notApplicable": False, "matchedAnchor": item.anchors.five, "evidence": evidence, "rationale": "canned"}


def wrongly_not_applicable(item, part):
    """A judge that treats the absence of tests as a reason to skip the test items."""
    if item.area in TEST_AREAS:
        return {"score": None, "notApplicable": True, "matchedAnchor": None, "evidence": [], "rationale": ABSENCE_RATIONALE}
    return absence_aware(item, part)


class NoTestsCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = os.path.realpath(folder.name)
        self.project = os.path.join(root, "demo")
        self.answers = os.path.join(root, "answers")
        os.makedirs(self.answers)
        make_files(self.project, NO_TESTS)
        self.before = tree_hash(self.project)
        self.rubric = load_rubric(RUBRIC_PATH)
        self.test_ids = sorted(item.id for item in self.rubric.items if item.area in TEST_AREAS)

    def run_pipeline(self, answer):
        """plan, validate and build from inside the project; returns (workbook, validate output, workbook path)."""
        code, out, err = run_entry(["plan"], self.project)
        self.assertEqual((0, ""), (code, err))
        plan = json.loads(out)
        results = write_results(plan, self.answers, answer)
        code, out, err = run_entry(["validate", "--work-dir", plan["workDir"]] + results, self.project)
        self.assertEqual(0, code, err)
        validated = json.loads(out)
        code, out, err = run_entry(["build", "--work-dir", plan["workDir"]] + results, self.project)
        self.assertEqual(0, code, err)
        path = out.splitlines()[0]
        self.assertEqual(self.before, tree_hash(self.project, skip=(path, report_beside(path))))
        return load_workbook(path, data_only=True), validated, plan

    def rows(self, workbook):
        return {row[SCORES_ID]: row for row in workbook["Scores"].iter_rows(min_row=2, values_only=True)}

    def totals(self, workbook):
        """({area: (scored, total)}, (overall scored, overall total)) of the Summary sheet."""
        rows = list(workbook["Summary"].iter_rows(min_row=2, values_only=True))
        areas = {row[SUMMARY_AREA]: (row[SUMMARY_SCORED], row[SUMMARY_TOTAL]) for row in rows
                 if row[SUMMARY_AREA] not in (None, OVERALL_LABEL) and row[SUMMARY_SCORED] is not None}
        [overall] = [row for row in rows if row[SUMMARY_AREA] == OVERALL_LABEL]
        return areas, (overall[SUMMARY_SCORED], overall[SUMMARY_TOTAL])


class NoTestsFixtureTest(NoTestsCase):
    def test_no_tests_fixture_test_items_stay_in_totals(self):
        workbook, validated, plan = self.run_pipeline(absence_aware)
        self.assertEqual([[]], [entry["rescore"] for entry in validated])
        rows = self.rows(workbook)
        self.assertEqual(sorted(item.id for item in self.rubric.items if item.applies_to == ALWAYS or item.area in TEST_AREAS),
                         sorted(row_id for row_id, row in rows.items() if row[SCORES_STATUS] != NOT_APPLICABLE))
        for item_id in self.test_ids:  # in the scored rows with a low score and the file:line of the absence, never N/A
            row = rows[item_id]
            self.assertEqual((SCORED, ABSENT_SCORE), (row[SCORES_STATUS], row[SCORES_SCORE]), item_id)
            self.assertEqual("README.md:1", row[SCORES_EVIDENCE], item_id)
        self.assertFalse(any(name.startswith("tests/") or "/test_" in name for part in plan["slices"] for name in part["files"]))
        areas, (overall_scored, overall_total) = self.totals(workbook)
        for area in TEST_AREAS:  # the test areas keep every one of their items in the totals
            expected = len([item for item in self.rubric.items if item.area == area])
            self.assertEqual((expected, expected), areas[area], area)
        self.assertGreaterEqual(overall_total, len(self.test_ids))
        self.assertEqual(overall_total, overall_scored)

    def test_no_tests_fixture_judge_answering_not_applicable_leaves_items_unscored_in_totals(self):
        workbook = self.run_pipeline(wrongly_not_applicable)[0]
        rows = self.rows(workbook)
        for item_id in self.test_ids:  # a wrong N/A cannot take a test item out of the totals: it shows as a gap, not as not applicable
            self.assertEqual((UNSCORED, None), (rows[item_id][SCORES_STATUS], rows[item_id][SCORES_SCORE]), item_id)
        areas, (overall_scored, overall_total) = self.totals(workbook)
        for area in TEST_AREAS:
            expected = len([item for item in self.rubric.items if item.area == area])
            self.assertEqual((0, expected), areas[area], area)
        self.assertEqual(len(self.test_ids), overall_total - overall_scored)


if __name__ == "__main__":
    unittest.main()
