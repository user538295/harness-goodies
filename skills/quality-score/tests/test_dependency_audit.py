"""The dependency-audit adapter (C3, S36, S37): offline by default, online lookups only behind `--online`, online checks listed in
Run Info, a failed lookup falls back to judged with a note."""
import json
import os
import socket
import tempfile
import unittest
from dataclasses import replace
from unittest import mock

from openpyxl import load_workbook

from scoring import rubric as rubric_module
from scoring.adapters.base import measure_items
from scoring.adapters.dependency_audit import DependencyAuditAdapter
from scoring.aggregate import TYPE_MEASURED
from scoring.arguments import ArgumentError, parse
from scoring.environment import ProcessResult, run_process
from scoring.xlsx_writer import JUDGED_TOOL_UNAVAILABLE_LABEL
from tests import test_cli
from tests.support import RUBRIC_PATH, make_files

ITEM = "dependencies-01"
SECURITY_ITEM = "security-02"
NPM = "npm"
PIP_AUDIT = "pip-audit"
NPM_VERSION = "11.0.0"
PIP_AUDIT_VERSION = "2.7.3"
OUTDATED = {"left-pad": {"wanted": "1.0.0", "latest": "1.3.0", "dependent": "demo"},
            "lodash": {"current": "4.0.0", "wanted": "4.0.0", "latest": "4.17.21", "dependent": "demo"}}
VULNERABLE = {"dependencies": [{"name": "flask", "version": "0.5", "vulns": [{"id": "PYSEC-1"}, {"id": "PYSEC-2"}]},
                               {"name": "click", "version": "8.0", "vulns": []}]}
NPM_FAILURE = {"error": {"code": "ECONNREFUSED", "summary": "FetchError: request failed"}}


def finder(*present):
    return lambda name: "/bin/" + name if name in present else None


class Tools:
    """A stub `run`: answers version probes and lookups with canned results and records every call."""

    def __init__(self, npm=None, pip_audit=None):
        self.answers = {NPM: npm, PIP_AUDIT: pip_audit}
        self.calls = []

    def __call__(self, argv, cwd):
        self.calls.append(argv)
        name = os.path.basename(argv[0])
        if "--version" in argv:
            return ProcessResult(0, {NPM: NPM_VERSION, PIP_AUDIT: "pip-audit " + PIP_AUDIT_VERSION}[name] + "\n", "")
        answer = self.answers[name]
        return answer if isinstance(answer, ProcessResult) else ProcessResult(1, json.dumps(answer), "")

    def lookups(self):
        return [argv for argv in self.calls if "--version" not in argv]


class AuditCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = folder.name
        self.full_rubric = rubric_module.load(RUBRIC_PATH)
        self.rubric = replace(self.full_rubric, items=tuple(item for item in self.full_rubric.items if item.id == ITEM))

    def adapter(self, tools, present=(NPM,), online=True):
        return DependencyAuditAdapter(finder(*present), tools, online=online)

    def measure(self, tools, present=(NPM,), online=True, files=None):
        make_files(self.project, {"package.json": "{}"} if files is None else files)
        return measure_items(self.rubric, (self.adapter(tools, present, online),), self.project, network_allowed=online)


class OfflineDefaultTest(AuditCase):
    def test_default_run_requires_no_network(self):
        tools = Tools(npm=OUTDATED)
        self.assertFalse(DependencyAuditAdapter(finder(NPM), tools).requires_network())
        self.assertTrue(self.adapter(tools).requires_network())
        outcome = self.measure(tools, online=False)
        self.assertEqual((outcome.results, outcome.onlineChecks, outcome.notes), ((), (), ()))
        self.assertEqual(tools.calls, [])

    def test_default_offline_measurement_is_unavailable_without_note(self):
        make_files(self.project, {"package.json": "{}"})
        measurement = self.adapter(Tools(npm=OUTDATED), online=False).measure(self.project, ITEM)
        self.assertEqual(("unavailable", None), (measurement.status, measurement.value))
        self.assertIsNone(measurement.note)


class OnlineLookupTest(AuditCase):
    def test_opt_in_records_online_check_in_run_info(self):
        tools = Tools(npm=OUTDATED)
        outcome = self.measure(tools)
        self.assertEqual(outcome.onlineChecks, ("dependency-audit npm " + NPM_VERSION,))
        self.assertEqual(outcome.toolsRan, outcome.onlineChecks)
        [result] = outcome.results
        self.assertEqual((result.itemId, result.score), (ITEM, 3))  # two outdated: threshold bands 0,1,3,10 lower-is-better
        self.assertIn("2", result.rationale)
        self.assertEqual(result.evidence, "package.json")

    def test_every_audit_item_shares_one_lookup(self):
        tools = Tools(npm=OUTDATED)
        make_files(self.project, {"package.json": "{}"})
        outcome = measure_items(self.full_rubric, (self.adapter(tools),), self.project, network_allowed=True)
        self.assertEqual({ITEM, SECURITY_ITEM}, {result.itemId for result in outcome.results})
        self.assertEqual(1, len(tools.lookups()))
        self.assertEqual(("dependency-audit npm " + NPM_VERSION,), outcome.onlineChecks)

    def test_npm_counts_only_entries_whose_latest_differs(self):
        tools = Tools(npm={"a": {"current": "1.0.0", "wanted": "1.0.0", "latest": "1.0.0"}, "b": {"wanted": "2.0.0", "latest": "2.0.0"},
                           "c": {"current": "1.0.0", "wanted": "1.1.0", "latest": "2.0.0"}})
        self.assertEqual([r.score for r in self.measure(tools).results], [4])  # one outdated

    def test_nothing_outdated_is_the_best_score(self):
        outcome = self.measure(Tools(npm=ProcessResult(0, "{}", "")))
        self.assertEqual([r.score for r in outcome.results], [5])

    def test_pip_audit_counts_vulnerable_packages_in_pinned_requirements(self):
        tools = Tools(pip_audit=VULNERABLE)
        outcome = self.measure(tools, present=(PIP_AUDIT,), files={"requirements.txt": "flask==0.5\n"})
        self.assertEqual(outcome.onlineChecks, ("dependency-audit pip-audit " + PIP_AUDIT_VERSION,))
        self.assertEqual([r.score for r in outcome.results], [4])
        self.assertEqual(outcome.results[0].evidence, "requirements.txt")
        self.assertIn("--disable-pip", tools.lookups()[0])  # reads the pinned file, builds nothing, runs no project code

    def test_two_ecosystems_are_summed(self):
        tools = Tools(npm=OUTDATED, pip_audit=VULNERABLE)
        outcome = self.measure(tools, present=(NPM, PIP_AUDIT), files={"package.json": "{}", "requirements.txt": "flask==0.5\n"})
        [result] = outcome.results
        self.assertTrue(result.rationale.endswith(": 3"), result.rationale)  # 2 outdated + 1 vulnerable
        self.assertEqual(outcome.results[0].evidence, "package.json, requirements.txt")
        self.assertEqual(len(outcome.onlineChecks), 1)

    def test_no_manifest_means_judged_without_note(self):
        outcome = self.measure(Tools(npm=OUTDATED), files={"app.py": "x = 1\n"})
        self.assertEqual((outcome.results, outcome.notes), ((), ()))

    def test_lookup_runs_inside_the_project_and_only_the_tool(self):
        tools = Tools(npm=OUTDATED)
        self.measure(tools)
        self.assertTrue(tools.calls)
        self.assertTrue(all(argv[0] == "/bin/" + NPM for argv in tools.calls))


class FailedLookupTest(AuditCase):
    def assert_judged_with_note(self, outcome, text):
        self.assertEqual((outcome.results, outcome.onlineChecks, outcome.toolsRan), ((), (), ()))
        [note] = outcome.notes
        self.assertIn(text, note)
        self.assertIn("judged", note)

    def test_error_document_from_the_tool_is_a_failed_lookup(self):
        self.assert_judged_with_note(self.measure(Tools(npm=NPM_FAILURE)), "FetchError: request failed")

    def test_crash_or_garbage_output_is_a_failed_lookup(self):
        self.assert_judged_with_note(self.measure(Tools(npm=ProcessResult(2, "", "boom\n"))), "boom")
        self.assert_judged_with_note(self.measure(Tools(npm=ProcessResult(0, "not json", ""))), NPM)

    def test_failed_lookup_is_noted_once_for_all_audit_items(self):
        make_files(self.project, {"package.json": "{}"})
        tools = Tools(npm=NPM_FAILURE)
        outcome = measure_items(self.full_rubric, (self.adapter(tools),), self.project, network_allowed=True)
        self.assertEqual((), outcome.results)
        self.assertEqual(1, len(outcome.notes))
        self.assertEqual(1, len(tools.lookups()))

    def test_one_failed_ecosystem_makes_the_whole_item_judged(self):
        tools = Tools(npm=OUTDATED, pip_audit=ProcessResult(1, "", "no route to host\n"))
        outcome = self.measure(tools, present=(NPM, PIP_AUDIT), files={"package.json": "{}", "requirements.txt": "flask==0.5\n"})
        self.assert_judged_with_note(outcome, "no route to host")

    def test_missing_lookup_tool_for_a_manifest_is_noted_once_opted_in(self):
        outcome = self.measure(Tools(), present=())
        self.assertEqual((outcome.results, outcome.onlineChecks), ((), ()))
        self.assertEqual(outcome.notes, ())  # an absent tool is the ordinary fallback, not a failed lookup
        outcome = self.measure(Tools(npm=OUTDATED), present=(NPM,), files={"package.json": "{}", "requirements.txt": "flask==0.5\n"})
        self.assert_judged_with_note(outcome, PIP_AUDIT)


class OptInSwitchTest(unittest.TestCase):
    def test_online_switch_belongs_to_build_only(self):
        self.assertFalse(parse(["build", "--work-dir", "w", "r.json"]).online)
        self.assertTrue(parse(["build", "--work-dir", "w", "r.json", "--online"]).online)
        self.assertTrue(parse(["build", "--online", "--work-dir", "w", "r.json"]).online)
        for argv in (["plan", "--online"], ["detect", "--online"], ["validate", "--work-dir", "w", "r.json", "--online"]):
            with self.assertRaises(ArgumentError, msg=argv):
                parse(argv)


class PipelineTest(test_cli.CliCase):
    def setUp(self):
        super().setUp()
        make_files(self.project, {"package.json": "{}"})
        self.tools = Tools(npm=OUTDATED)

    def run_tools(self, argv, cwd):
        """Git probes run for real; every other tool goes to the stub."""
        return run_process(argv, cwd) if os.path.basename(argv[0]) == "git" else self.tools(argv, cwd)

    def build(self, *options):
        plan = self.plan()
        results = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"], *results, *options], self.project,
                                     which=finder(NPM, "git"), run=self.run_tools)
        self.assertEqual(0, code, err)
        workbook = load_workbook(out.splitlines()[0], data_only=True)
        rows = {row[0]: row for row in workbook["Scores"].iter_rows(min_row=2, values_only=True)}
        info = {row[0]: row[1] for row in workbook["Run Info"].iter_rows(min_row=2, values_only=True)}
        return rows[ITEM], info, err

    def test_default_run_makes_no_network_call(self):
        blocked = mock.Mock(side_effect=AssertionError("network call in a default run"))
        with mock.patch.object(socket.socket, "connect", blocked), mock.patch("socket.create_connection", blocked), \
                mock.patch("socket.getaddrinfo", blocked):
            row, info, err = self.build()
        self.assertEqual([], blocked.mock_calls)
        self.assertEqual([], self.tools.lookups())
        self.assertEqual(JUDGED_TOOL_UNAVAILABLE_LABEL, row[2])
        self.assertFalse(info["Online checks"])
        self.assertEqual("", err)

    def test_opt_in_run_scores_item_measured_and_lists_online_check(self):
        row, info, err = self.build("--online")
        self.assertEqual(TYPE_MEASURED, row[2])
        self.assertIn("dependency-audit npm", info["Online checks"])
        self.assertIn("dependency-audit npm", info["Tools ran"])
        self.assertEqual("", err)

    def test_online_lookup_fails_falls_back_with_note(self):
        self.tools.answers[NPM] = NPM_FAILURE
        row, info, err = self.build("--online")
        self.assertEqual(JUDGED_TOOL_UNAVAILABLE_LABEL, row[2])
        self.assertFalse(info["Online checks"])
        self.assertIn("quality-score: note: ", err)
        self.assertIn("FetchError: request failed", err)
