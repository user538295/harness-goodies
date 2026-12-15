"""The measuring adapter base (C3): threshold bands, the judged fallback and the measure step."""
import json
import os
import shutil
import stat
import tempfile
import unittest

from scoring.adapters.base import (MeasuringAdapter, Measurement, OK, UNAVAILABLE, measure_items, score_for)
from scoring.aggregate import TYPE_JUDGED_TOOL_UNAVAILABLE, TYPE_MEASURED, build_rows
from scoring.environment import TIMED_OUT_CODE, Environment, ProcessResult
from scoring.rubric import MeasuredSpec
from scoring.validator import MergeResult
from tests.support import sample_rubric
from scoring import rubric as rubric_module

TOOL = "fake-cov"
VERSION_TEXT = "fake-cov 1.2.3\n"
HIGHER = MeasuredSpec("coverage", (40, 60, 75, 85), True)
LOWER = MeasuredSpec("complexity", (5, 8, 12, 20), False)


class FakeAdapter(MeasuringAdapter):
    tool_id = "coverage"
    executable = TOOL
    version_args = ("--version",)

    def __init__(self, which, run, value=90.0, network=False):
        super().__init__(which, run)
        self.value = value
        self.network = network

    def requires_network(self):
        return self.network

    def measure(self, project_path, item_id):
        if not self.available():
            return self.unavailable(item_id)
        return self.ok(item_id, self.value, project_path, "a.py:1")


def finder(*present):
    return lambda name: "/bin/" + name if name in present else None


def version_run(calls=None):
    def run(argv, cwd):
        if calls is not None:
            calls.append(argv)
        return ProcessResult(0, VERSION_TEXT, "")
    return run


def load_sample(folder):
    path = os.path.join(folder, "rubric.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(sample_rubric(), handle)
    return rubric_module.load(path)


class ThresholdTest(unittest.TestCase):
    def test_thresholds_map_to_score_bands(self):
        self.assertEqual([score_for(HIGHER, v) for v in (0, 40, 41, 60, 75, 85, 85.1, 100)], [1, 1, 2, 2, 3, 4, 5, 5])
        self.assertEqual([score_for(LOWER, v) for v in (0, 5, 5.1, 8, 12, 20, 21)], [5, 5, 4, 4, 3, 2, 1])


class MeasureStepTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.rubric = load_sample(self.folder)

    def step(self, adapter, network_allowed=False):
        return measure_items(self.rubric, (adapter,), self.folder, network_allowed)

    def test_unavailable_tool_falls_back_to_judged_with_label(self):
        outcome = self.step(FakeAdapter(finder(), version_run()))
        self.assertEqual(outcome.results, ())
        self.assertEqual(outcome.toolsRan, ())
        rows = build_rows(self.rubric, MergeResult((), ()), outcome.results, ())
        row = next(r for r in rows if r.itemId == "coverage-01")
        self.assertEqual(row.type, TYPE_JUDGED_TOOL_UNAVAILABLE)

    def test_available_tool_scores_item_as_measured_and_lists_tool(self):
        outcome = self.step(FakeAdapter(finder(TOOL), version_run(), value=90.0))
        rows = build_rows(self.rubric, MergeResult((), ()), outcome.results, ())
        row = next(r for r in rows if r.itemId == "coverage-01")
        self.assertEqual((row.type, row.score, row.evidence), (TYPE_MEASURED, 5, "a.py:1"))
        self.assertIn("90", row.rationale)
        self.assertEqual(outcome.toolsRan, ("coverage 1.2.3",))
        self.assertEqual(outcome.onlineChecks, ())

    def test_network_adapter_runs_only_on_opt_in(self):
        adapter = FakeAdapter(finder(TOOL), version_run(), network=True)
        self.assertEqual(self.step(adapter).results, ())
        outcome = self.step(adapter, network_allowed=True)
        self.assertEqual(len(outcome.results), 1)
        self.assertEqual(outcome.onlineChecks, ("coverage 1.2.3",))

    def test_fake_tool_on_path_scores_item_as_measured(self):
        bin_dir = os.path.join(self.folder, "bin")
        os.mkdir(bin_dir)
        path = os.path.join(bin_dir, TOOL)
        with open(path, "w") as handle:
            handle.write("#!/bin/sh\necho 'fake-cov 9.9'\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        environment = Environment(which=lambda name: shutil.which(name, path=bin_dir))
        outcome = self.step(FakeAdapter(environment.which, environment.run, value=30.0))
        self.assertEqual([r.score for r in outcome.results], [1])
        self.assertEqual(outcome.toolsRan, ("coverage 9.9",))

    def test_no_project_code_executed(self):
        calls = []
        self.step(FakeAdapter(finder(TOOL), version_run(calls)))
        self.assertTrue(calls)
        self.assertTrue(all(argv[0] == "/bin/" + TOOL for argv in calls))

    def test_a_tool_that_timed_out_is_noted_instead_of_silently_judged(self):
        class Slow(FakeAdapter):
            def measure(self, project_path, item_id):
                self._run(["/bin/" + TOOL, "--analyze"], project_path)
                return self.unavailable(item_id)

        def run(argv, cwd):
            return ProcessResult(TIMED_OUT_CODE, "", "timed out after 1200 seconds")

        outcome = self.step(Slow(finder(TOOL), run))
        self.assertEqual(outcome.results, ())
        self.assertEqual(1, len(outcome.notes))
        self.assertIn("%s timed out" % TOOL, outcome.notes[0])
        self.assertIn("judged", outcome.notes[0])

    def test_unavailable_measurement_is_never_scored(self):
        adapter = FakeAdapter(finder(TOOL), version_run())
        adapter.measure = lambda project, item_id: Measurement(item_id, UNAVAILABLE, None, "coverage")
        self.assertEqual(self.step(adapter).results, ())
        self.assertEqual(OK, "ok")
