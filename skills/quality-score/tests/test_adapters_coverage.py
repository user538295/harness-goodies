"""The coverage-report adapter (S7, S8): the value comes from a report that already exists in the project; tests are never run."""
import json
import os
import tempfile
import unittest
from datetime import datetime

from scoring.adapters.base import OK, UNAVAILABLE, measure_items
from scoring.adapters.coverage_report import CoverageReportAdapter
from scoring.aggregate import TYPE_JUDGED_TOOL_UNAVAILABLE, TYPE_MEASURED, build_rows
from scoring.environment import ProcessResult
from scoring import rubric as rubric_module
from scoring.validator import MergeResult
from tests.support import RUBRIC_PATH, make_files

COBERTURA = '<?xml version="1.0" ?>\n<coverage version="7.4" line-rate="0.875" branch-rate="0.5" timestamp="1"><packages/></coverage>\n'
LCOV = "TN:\nSF:a.py\nDA:1,1\nLF:10\nLH:8\nend_of_record\nSF:b.py\nLF:30\nLH:15\nend_of_record\n"
COVERAGE_PY_JSON = json.dumps({"meta": {}, "files": {}, "totals": {"percent_covered": 61.5, "num_statements": 10}})
WRITTEN = datetime(2026, 11, 2, 12, 0)  # local noon, so the date reads the same in every time zone
ISTANBUL_JSON = json.dumps({"total": {"lines": {"total": 10, "covered": 9, "pct": 90}, "statements": {"pct": 10}}})


class NoRun:
    """A `run` that fails the test when anything is spawned."""
    def __init__(self):
        self.calls = []

    def __call__(self, argv, cwd):
        self.calls.append(argv)
        return ProcessResult(0, "", "")


class CoverageReportTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = folder.name
        self.run = NoRun()
        self.adapter = CoverageReportAdapter(lambda name: None, self.run)

    def measure(self, files):
        make_files(self.project, files)
        for name in files:
            os.utime(os.path.join(self.project, *name.split("/")), (WRITTEN.timestamp(), WRITTEN.timestamp()))
        return self.adapter.measure(self.project, "coverage-01")


class ReportValueTest(CoverageReportTestCase):
    def test_coverage_report_value_from_existing_file(self):
        measurement = self.measure({"coverage.xml": COBERTURA})
        self.assertEqual((measurement.status, measurement.value, measurement.evidence), (OK, 87.5, "coverage.xml (written 2026-11-02)"))
        self.assertEqual(measurement.itemId, "coverage-01")

    def test_lcov_value_is_covered_lines_over_found_lines(self):
        measurement = self.measure({"coverage/lcov.info": LCOV})
        self.assertEqual((measurement.value, measurement.evidence), (57.5, "coverage/lcov.info (written 2026-11-02)"))

    def test_coverage_py_json_value(self):
        self.assertEqual(self.measure({"coverage.json": COVERAGE_PY_JSON}).value, 61.5)

    def test_istanbul_summary_value(self):
        self.assertEqual(self.measure({"coverage/coverage-summary.json": ISTANBUL_JSON}).value, 90)

    def test_first_readable_report_wins_when_an_earlier_one_is_broken(self):
        measurement = self.measure({"coverage.xml": "not xml at all", "lcov.info": LCOV})
        self.assertEqual((measurement.status, measurement.value, measurement.evidence), (OK, 57.5, "lcov.info (written 2026-11-02)"))

    def test_adapter_is_always_available_and_needs_no_network_or_version(self):
        self.assertTrue(self.adapter.available())
        self.assertFalse(self.adapter.requires_network())
        self.assertIsNone(self.adapter.version(self.project))
        self.assertEqual(self.run.calls, [])


class NoReportTest(CoverageReportTestCase):
    def test_no_coverage_report_unavailable(self):
        measurement = self.measure({"src/app.py": "x = 1\n"})
        self.assertEqual((measurement.status, measurement.value), (UNAVAILABLE, None))

    def test_unreadable_or_empty_reports_are_unavailable_not_errors(self):
        for name, text in (("coverage.xml", "<coverage/>"), ("lcov.info", "SF:a.py\nLF:0\nLH:0\nend_of_record\n"),
                           ("coverage.json", "{broken"), ("coverage.json", json.dumps({"totals": {"percent_covered": 250}})),
                           ("coverage/coverage-summary.json", json.dumps({"total": {"lines": {"pct": "Unknown"}}})),
                           ("coverage.json", json.dumps([1, 2]))):
            with self.subTest(name=name, text=text):
                self.assertEqual(self.measure({name: text}).status, UNAVAILABLE)
                os.remove(os.path.join(self.project, *name.split("/")))

    def test_report_that_is_a_folder_is_unavailable(self):
        os.makedirs(os.path.join(self.project, "coverage.xml"))
        self.assertEqual(self.adapter.measure(self.project, "coverage-01").status, UNAVAILABLE)


class CoverageRowsTest(CoverageReportTestCase):
    def setUp(self):
        super().setUp()
        self.rubric = rubric_module.load(RUBRIC_PATH)

    def rows(self, files, run=None):
        make_files(self.project, files)
        for name in files:
            os.utime(os.path.join(self.project, *name.split("/")), (WRITTEN.timestamp(), WRITTEN.timestamp()))
        adapter = CoverageReportAdapter(lambda name: None, run or self.run)
        outcome = measure_items(self.rubric, (adapter,), self.project)
        rows = build_rows(self.rubric, MergeResult((), ()), outcome.results, ())
        return outcome, next(row for row in rows if row.itemId == "coverage-01")

    def test_coverage_item_runs_no_tests(self):
        outcome, row = self.rows({"coverage.xml": COBERTURA, "tests/test_app.py": "raise SystemExit(1)\n", "package.json": '{"scripts": {"test": "exit 1"}}'})
        self.assertEqual(self.run.calls, [])
        self.assertEqual((row.type, row.score, row.evidence), (TYPE_MEASURED, 5, "coverage.xml (written 2026-11-02)"))
        self.assertEqual(outcome.toolsRan, ("coverage report",))
        self.assertIn("87.5", row.rationale)

    def test_no_coverage_report_row_typed_judged(self):
        outcome, row = self.rows({"src/app.py": "x = 1\n"})
        self.assertEqual(row.type, TYPE_JUDGED_TOOL_UNAVAILABLE)
        self.assertEqual((outcome.results, outcome.toolsRan), ((), ()))
        self.assertEqual(self.run.calls, [])


class RegistrationTest(unittest.TestCase):
    def test_a_run_measures_coverage_and_history(self):
        from scoring.adapters import measuring_adapters
        from scoring.environment import Environment
        self.assertLessEqual({"coverage", "git-history"}, {adapter.tool_id for adapter in measuring_adapters(Environment())})
