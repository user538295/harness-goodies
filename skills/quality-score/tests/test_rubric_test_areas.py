"""The rubric content of the two test areas (BE-18): test coverage (measured from an existing report, judged when there is none) and test
quality (do the tests check behaviour and features). A project without tests still scores them, low, with evidence of the absence."""
import os
import re
import tempfile
import unittest

from scoring.adapters.base import score_for
from scoring.aggregate import (NOT_APPLICABLE, SCORED, TYPE_JUDGED_TOOL_UNAVAILABLE, UNSCORED, build_rows, summarize)
from scoring.detector import detect
from scoring.environment import Environment, ProcessResult
from scoring.judge_prompts import build_prompt, judged_items, plan_slices
from scoring.rubric import MEASURED, TEST_AREAS, load, not_applicable_ids
from scoring.validator import EvidenceRef, JudgedScore, MergeResult
from tests.support import RUBRIC_PATH, make_files

# Item ids are permanent: extend these lists when adding items, never rename or drop one.
TEST_AREA_IDS = {
    "test-coverage": ["coverage-01", "coverage-02", "coverage-03", "coverage-04"],
    "test-quality": ["test-quality-01", "test-quality-02", "test-quality-03", "test-quality-04", "test-quality-05"],
}
ITEM_ID = re.compile(r"^(coverage|test-quality)-\d\d$")
ABSENCE = re.compile(r"\b(no|none|without|missing|never)\b", re.IGNORECASE)
MIN_ANCHOR_WORDS = 6
CLEAN_CODE_TEST_RULES = {
    "tests-01": "coverage-03", "tests-07": "coverage-02", "tests-11": "coverage-02", "tests-02": "test-quality-03",
    "tests-03": "test-quality-02", "tests-05": "test-quality-02", "tests-09": "test-quality-02", "tests-10": "test-quality-02",
    "tests-12": "test-quality-02", "tests-13": "test-quality-02", "tests-04": "test-quality-04", "tests-06": "test-quality-04",
    "tests-08": "test-quality-04", "tests-*": "test-quality-01",
}


def failing_git(argv, cwd):
    return ProcessResult(128, "", "fatal: not a git repository")


def items_of_test_areas(rubric):
    return [item for item in rubric.items if item.area in TEST_AREAS]


class TestAreasContentTests(unittest.TestCase):
    def setUp(self):
        self.rubric = load(RUBRIC_PATH)

    def test_test_areas_every_item_has_permanent_id_and_three_anchors(self):
        for area, expected in TEST_AREA_IDS.items():
            with self.subTest(area=area):
                self.assertEqual(expected, [item.id for item in self.rubric.items if item.area == area])
        every_id = [item.id for item in self.rubric.items]
        self.assertEqual(len(every_id), len(set(every_id)))
        for item in items_of_test_areas(self.rubric):
            with self.subTest(item=item.id):
                self.assertRegex(item.id, ITEM_ID)
                sentences = (item.anchors.one, item.anchors.three, item.anchors.five)
                self.assertEqual(3, len(set(sentences)))
                for sentence in sentences:
                    self.assertGreaterEqual(len(sentence.split()), MIN_ANCHOR_WORDS)
                    self.assertTrue(sentence.endswith("."))
                self.assertEqual("always", item.applies_to)
                self.assertFalse(item.extra)

    def test_test_areas_lowest_anchor_names_the_absence_of_tests(self):
        for item in items_of_test_areas(self.rubric):
            with self.subTest(item=item.id):
                self.assertRegex(item.anchors.one, ABSENCE)

    def test_test_areas_only_line_coverage_is_measured_and_the_rest_is_judged(self):
        measured = [item for item in items_of_test_areas(self.rubric) if item.type == MEASURED]
        self.assertEqual(["coverage-01"], [item.id for item in measured])
        spec = measured[0].measured
        self.assertEqual(("coverage", True, 4), (spec.tool_id, spec.higher_is_better, len(spec.thresholds)))
        self.assertEqual([1, 2, 3, 4, 5], [score_for(spec, percent) for percent in (40, 60, 75, 85, 86)])

    def test_test_areas_evidence_rules_point_each_test_check_at_a_test_item(self):
        clean_code = self.rubric.evidence_rules["cleanCodeReview"]
        for rule, item_id in CLEAN_CODE_TEST_RULES.items():
            with self.subTest(rule=rule):
                self.assertEqual(item_id, clean_code[rule])


class TestAreasProjectsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = os.path.join(folder.name, "no-tests")
        os.mkdir(self.root)
        self.rubric = load(RUBRIC_PATH)
        self.test_ids = {item.id for item in items_of_test_areas(self.rubric)}
        make_files(self.root, {"lib/core.py": "x = 1\n", "README.md": "no tests here\n"})
        self.layers = detect(self.root, Environment(run=failing_git)).layers

    def test_no_tests_project_test_items_never_not_applicable(self):
        self.assertFalse(self.layers.tests)
        self.assertFalse(self.test_ids & set(not_applicable_ids(self.rubric, self.layers)))
        prompt = build_prompt(self.rubric, self.layers, plan_slices(self.root).slices[0], self.root)
        for item_id in self.test_ids:
            self.assertIn("%s (area" % item_id, prompt)
        skipped = not_applicable_ids(self.rubric, self.layers)
        # a judge that wrongly answers N/A cannot take a test item out of the totals
        wrongly_na = MergeResult(tuple(JudgedScore(item_id, None, True, None, (), "no tests") for item_id in sorted(self.test_ids)), ())
        rows = build_rows(self.rubric, wrongly_na, (), skipped)
        by_id = {row.itemId: row for row in rows}
        self.assertTrue(all(by_id[item_id].status == UNSCORED for item_id in self.test_ids))
        summary = summarize(self.rubric, rows)
        for area, expected in TEST_AREA_IDS.items():
            area_summary = next(entry for entry in summary.areas if entry.area == area)
            self.assertEqual(len(expected), area_summary.total, area)
        self.assertNotIn(NOT_APPLICABLE, {by_id[item_id].status for item_id in self.test_ids})

    def test_no_tests_project_low_scores_with_evidence_are_scored_in_totals(self):
        evidence = (EvidenceRef("README.md", 1),)
        low = MergeResult(tuple(JudgedScore(item_id, 1, False, "1", evidence, "The project has no tests.") for item_id in sorted(self.test_ids)), ())
        rows = build_rows(self.rubric, low, (), not_applicable_ids(self.rubric, self.layers))
        by_id = {row.itemId: row for row in rows}
        for item_id in self.test_ids:
            self.assertEqual((SCORED, 1, "README.md:1"), (by_id[item_id].status, by_id[item_id].score, by_id[item_id].evidence), item_id)
        self.assertEqual(TYPE_JUDGED_TOOL_UNAVAILABLE, by_id["coverage-01"].type)  # no report: judged fallback, labelled

    def test_coverage_item_is_judged_without_a_report_and_left_to_the_tool_with_one(self):
        self.assertIn("coverage-01", {item.id for item in judged_items(self.rubric, self.layers)})
        self.assertNotIn("coverage-01", {item.id for item in judged_items(self.rubric, self.layers, ["coverage-01"])})
        prompt = build_prompt(self.rubric, self.layers, plan_slices(self.root).slices[0], self.root, ["coverage-01"])
        self.assertNotIn("coverage-01 (area", prompt)
        self.assertIn("coverage-02 (area", prompt)


if __name__ == "__main__":
    unittest.main()
