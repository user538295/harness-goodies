"""The calibration fixtures (BE-22): the catalogue of planted cases under benchmark/ (a file, a judged item and the score band a
reviewer should give it, or not applicable), the tolerance two independent runs must agree within, and the fixtures run through the whole
pipeline with canned judge output. That real judges land in the bands is the manual calibration run of the plan."""
import copy
import json
import os
import shutil
import tempfile
import unittest

from openpyxl import load_workbook

from scoring.calibration import CATALOGUE_FILE, NOT_APPLICABLE, Band, Case, disagreements, in_band, load
from scoring.errors import CalibrationError
from scoring.judge_prompts import judged_items
from scoring.rubric import ALWAYS, JUDGED, SCORE_BANDS, TEST_AREAS, load as load_rubric
from scoring.workdir import load as load_plan
from tests.support import RUBRIC_PATH, SKILL_DIR, make_files
from tests.test_cli import build_outputs, tree_hash
from tests.test_e2e_core_areas import SCORES_ID, SCORES_SCORE, SCORES_STATUS, SCORED
from tests.test_e2e_profiles import run_entry

BENCHMARK = os.path.join(SKILL_DIR, "benchmark")
CATALOGUE_PATH = os.path.join(BENCHMARK, CATALOGUE_FILE)
PROJECTS = ("human-clean", "no-tests", "library")
SLOP_ITEM = "ai-slop-01"
SLOP_MINIMUM = 4
NO_TESTS_MAXIMUM = 2
NOT_APPLICABLE_STATUS = "not applicable"
LINE = 1
SAMPLE_PROJECT = "demo"
SAMPLE_FILE = "app.py"
SAMPLE_CASE = {"id": "demo-1", "project": SAMPLE_PROJECT, "file": SAMPLE_FILE, "item": "solid-01", "band": [4, 5], "why": "clean"}
SAMPLE_NOT_APPLICABLE = {"id": "demo-2", "project": SAMPLE_PROJECT, "file": SAMPLE_FILE, "item": "ui-01", "band": NOT_APPLICABLE, "why": "no screens"}


class CatalogueContentTest(unittest.TestCase):
    def setUp(self):
        self.rubric = load_rubric(RUBRIC_PATH)
        self.catalogue = load(CATALOGUE_PATH, self.rubric)
        self.items = {item.id: item for item in self.rubric.items}

    def test_calibration_catalogue_every_case_has_expected_band(self):
        self.assertTrue(self.catalogue.cases)
        for case in self.catalogue.cases:
            self.assertTrue(os.path.isfile(os.path.join(BENCHMARK, case.project, *case.file.split("/"))), case.id)
            self.assertEqual(JUDGED, self.items[case.item].type, case.id)
            self.assertTrue(case.why.strip(), case.id)
            if case.band == NOT_APPLICABLE:
                self.assertNotEqual(ALWAYS, self.items[case.item].applies_to, case.id)
            else:
                self.assertTrue(1 <= case.band.low <= case.band.high <= SCORE_BANDS, case.id)
        self.assertEqual(len(self.catalogue.cases), len({case.id for case in self.catalogue.cases}))

    def test_catalogue_covers_the_three_planted_project_shapes(self):
        self.assertEqual(set(PROJECTS), {case.project for case in self.catalogue.cases})
        for project in PROJECTS:
            self.assertTrue(os.path.isdir(os.path.join(BENCHMARK, project)), project)

    def test_human_written_clean_code_must_score_the_slop_item_high(self):
        [case] = [case for case in self.catalogue.cases if case.project == "human-clean" and case.item == SLOP_ITEM]
        self.assertGreaterEqual(case.band.low, SLOP_MINIMUM)

    def test_project_without_tests_expects_every_test_item_low_and_scored(self):
        cases = {case.item: case for case in self.catalogue.cases if case.project == "no-tests"}
        for item in self.rubric.items:
            if item.area in TEST_AREAS and item.type == JUDGED:
                self.assertLessEqual(cases[item.id].band.high, NO_TESTS_MAXIMUM, item.id)

    def test_tolerance_is_a_whole_number_below_the_score_range(self):
        self.assertIsInstance(self.catalogue.tolerance, int)
        self.assertTrue(0 <= self.catalogue.tolerance < SCORE_BANDS - 1)


class CatalogueLoaderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        make_files(self.folder, {SAMPLE_PROJECT + "/" + SAMPLE_FILE: "X = 1\n"})
        self.rubric = load_rubric(RUBRIC_PATH)

    def document(self, *cases, **changes):
        return dict({"version": "1", "tolerance": 1, "cases": [copy.deepcopy(case) for case in cases]}, **changes)

    def load(self, document):
        path = os.path.join(self.folder, CATALOGUE_FILE)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)
        return load(path, self.rubric)

    def broken(self, message, document):
        with self.assertRaises(CalibrationError) as caught:
            self.load(document)
        self.assertIn(message, str(caught.exception))

    def test_loader_reads_bands_tolerance_and_not_applicable_cases(self):
        catalogue = self.load(self.document(SAMPLE_CASE, SAMPLE_NOT_APPLICABLE))
        self.assertEqual(1, catalogue.tolerance)
        self.assertEqual([Case("demo-1", SAMPLE_PROJECT, SAMPLE_FILE, "solid-01", Band(4, 5), "clean"),
                          Case("demo-2", SAMPLE_PROJECT, SAMPLE_FILE, "ui-01", NOT_APPLICABLE, "no screens")], list(catalogue.cases))

    def test_loader_rejects_a_band_that_is_not_an_ordered_pair_of_scores(self):
        for band in ([5, 4], [0, 3], [3, 6], [3], [3, 4, 5], ["a", "b"], [3.5, 4], 4, None, "good"):
            self.broken("band", self.document(dict(SAMPLE_CASE, band=band)))

    def test_loader_rejects_an_unknown_or_measured_item(self):
        self.broken("unknown item", self.document(dict(SAMPLE_CASE, item="nope-01")))
        self.broken("not judged", self.document(dict(SAMPLE_CASE, item="coverage-01")))

    def test_loader_rejects_a_file_that_is_not_in_the_project(self):
        self.broken("missing.py", self.document(dict(SAMPLE_CASE, file="missing.py")))
        self.broken("file", self.document(dict(SAMPLE_CASE, project="absent")))

    def test_loader_rejects_a_file_path_that_climbs_out_of_the_project(self):
        make_files(self.folder, {"outside.py": "X = 1\n"})
        self.broken("file", self.document(dict(SAMPLE_CASE, file="../outside.py")))

    def test_loader_rejects_not_applicable_for_an_item_that_always_applies(self):
        self.broken("always applies", self.document(dict(SAMPLE_CASE, band=NOT_APPLICABLE)))

    def test_loader_rejects_duplicate_ids_and_missing_text(self):
        self.broken("duplicate", self.document(SAMPLE_CASE, SAMPLE_CASE))
        for key in ("id", "project", "file", "item", "why"):
            self.broken(key, self.document(dict(SAMPLE_CASE, **{key: " "})))

    def test_loader_rejects_a_bad_tolerance_version_or_shape(self):
        for tolerance in (-1, SCORE_BANDS, 1.5, True, "1", None):
            self.broken("tolerance", self.document(SAMPLE_CASE, tolerance=tolerance))
        self.broken("version", self.document(SAMPLE_CASE, version="2"))
        self.broken("cases", self.document())
        self.broken("case", dict(self.document(), cases=["x"]))

    def test_loader_names_an_unreadable_or_invalid_file(self):
        with self.assertRaises(CalibrationError):
            load(os.path.join(self.folder, "absent.json"), self.rubric)
        path = os.path.join(self.folder, "bad.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("{")
        with self.assertRaises(CalibrationError):
            load(path, self.rubric)


class AgreementTest(unittest.TestCase):
    def test_in_band_accepts_scores_inside_the_band_and_na_only_for_na_cases(self):
        scored = Case("a", "p", "f", "solid-01", Band(2, 3), "why")
        na = Case("b", "p", "f", "ui-01", NOT_APPLICABLE, "why")
        self.assertEqual([False, True, True, False, False], [in_band(scored, score) for score in (1, 2, 3, 4, None)])
        self.assertEqual([True, False], [in_band(na, None), in_band(na, 3)])

    def test_two_runs_agree_when_every_item_differs_by_at_most_the_tolerance(self):
        first = {"a": 3, "b": 5, "c": None}
        self.assertEqual((), disagreements(first, {"a": 4, "b": 4, "c": None}, 1))
        self.assertEqual(("a", "b"), disagreements(first, {"a": 5, "b": 3, "c": None}, 1))
        self.assertEqual((), disagreements(first, {"a": 5, "b": 3, "c": None}, 2))

    def test_not_applicable_agrees_only_with_not_applicable(self):
        self.assertEqual(("a",), disagreements({"a": None}, {"a": 1}, 4))
        self.assertEqual(("a",), disagreements({"a": 1}, {"a": None}, 4))

    def test_an_item_scored_by_only_one_run_is_a_disagreement(self):
        self.assertEqual(("b",), disagreements({"a": 3}, {"a": 3, "b": 3}, 1))


class FixturesThroughPipelineTest(unittest.TestCase):
    """Each fixture project is copied, planned, judged with canned answers inside the catalogued bands, validated and built."""

    def setUp(self):
        self.rubric = load_rubric(RUBRIC_PATH)
        self.catalogue = load(CATALOGUE_PATH, self.rubric)

    def run_fixture(self, project, pick):
        """Runs the pipeline on a copy of `project`; `pick(case)` is the score a canned judge gives a catalogued item (None: N/A).
        Returns ({item id: (status, score)}, plan, layers)."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = os.path.realpath(folder.name)
        copy_path = os.path.join(root, project)
        shutil.copytree(os.path.join(BENCHMARK, project), copy_path)
        before = tree_hash(copy_path)
        answers = os.path.join(root, "answers")
        os.makedirs(answers)
        code, out, err = run_entry(["plan"], copy_path)
        self.assertEqual((0, ""), (code, err))
        plan = json.loads(out)
        results = self.write_results(plan, answers, {case.item: case for case in self.catalogue.cases if case.project == project}, pick)
        code, out, err = run_entry(["validate", "--work-dir", plan["workDir"]] + results, copy_path)
        self.assertEqual(0, code, err)
        self.assertEqual([[]], [entry["rescore"] for entry in json.loads(out)])
        code, out, err = run_entry(["build", "--work-dir", plan["workDir"]] + results, copy_path)
        self.assertEqual(0, code, err)
        path, _, report = build_outputs(out)
        self.assertEqual(before, tree_hash(copy_path, skip=(path, report)))
        workbook = load_workbook(path, data_only=True)
        rows = {row[SCORES_ID]: (row[SCORES_STATUS], row[SCORES_SCORE]) for row in workbook["Scores"].iter_rows(min_row=2, values_only=True)}
        return rows, plan, load_plan(plan["workDir"]).profile.layers

    def write_results(self, plan, folder, cases, pick):
        saved = load_plan(plan["workDir"])
        items = judged_items(load_rubric(saved.rubric_path), saved.profile.layers)
        paths = []
        for part in plan["slices"]:
            scores = []
            for item in items:
                case = cases.get(item.id)
                score = pick(case) if case else SCORE_BANDS - 1
                file = case.file if case and case.file in part["files"] else part["files"][0]
                answer = {"itemId": item.id, "score": score, "notApplicable": False, "matchedAnchor": item.anchors.five, "rationale": "canned",
                          "evidence": [{"file": file, "line": LINE}]}
                scores.append(answer)
            path = os.path.join(folder, part["id"] + ".result.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"sliceId": part["id"], "scores": scores, "assignedFiles": part["files"], "filesRead": part["files"]}, handle)
            paths.append(path)
        return paths

    def test_fixtures_run_through_pipeline_with_canned_judges(self):
        for pick in (lambda case: case.band.low, lambda case: case.band.high):
            for project in PROJECTS:
                rows, _, _ = self.run_fixture(project, pick)
                for case in (case for case in self.catalogue.cases if case.project == project):
                    status, score = rows[case.item]
                    if case.band == NOT_APPLICABLE:
                        self.assertEqual((NOT_APPLICABLE_STATUS, None), (status, score), case.id)
                    else:
                        self.assertEqual(SCORED, status, case.id)
                        self.assertTrue(in_band(case, score), case.id)

    def test_fixture_profiles_match_their_planted_shape(self):
        layers = {project: self.run_fixture(project, lambda case: case.band.low)[2] for project in PROJECTS}
        self.assertTrue(layers["human-clean"].tests)
        self.assertFalse(layers["no-tests"].tests)
        self.assertTrue(layers["library"].tests)
        for profile in layers.values():
            self.assertFalse(profile.ui or profile.database or profile.api or profile.personal_data)

    def test_catalogued_not_applicable_items_are_not_asked_of_the_judges(self):
        _, plan, _ = self.run_fixture("library", lambda case: case.band.low)
        na_items = [case.item for case in self.catalogue.cases if case.band == NOT_APPLICABLE]
        for part in plan["slices"]:
            with open(part["promptFile"], encoding="utf-8") as handle:
                prompt = handle.read()
            self.assertFalse([item for item in na_items if item in prompt])

    def test_every_catalogued_file_is_assigned_to_a_slice(self):
        for project in PROJECTS:
            _, plan, _ = self.run_fixture(project, lambda case: case.band.low)
            assigned = {name for part in plan["slices"] for name in part["files"]}
            for case in (case for case in self.catalogue.cases if case.project == project):
                self.assertIn(case.file, assigned, case.id)


if __name__ == "__main__":
    unittest.main()
