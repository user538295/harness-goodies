"""End to end on the dependency lookup (S36, S37): the real entry script as a child process on a project with a `package.json`, a stub `npm`
first on PATH, canned judge output. A default run must never reach the lookup; a run with `--online` reaches it and Run Info lists it.
That the live registry answers is covered by the manual test of the plan."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook

from scoring.aggregate import TYPE_MEASURED
from scoring.rubric import MEASURED, load as load_rubric
from scoring.presentation import JUDGED_TOOL_UNAVAILABLE_LABEL
from tests.support import RUBRIC_PATH, make_files
from tests.test_cli import ENTRY, report_beside, tree_hash
from tests.test_e2e_profiles import write_canned_results

TOOL_IDS = ("dependency-audit", "dependency-outdated")  # known vulnerabilities (security-02) and outdated packages (dependencies-01)
STUB_VERSION = "11.0.0"
OUTDATED = {"left-pad": {"wanted": "1.0.0", "latest": "1.3.0"}, "lodash": {"current": "4.0.0", "wanted": "4.0.0", "latest": "4.17.21"}}
AUDIT = {"vulnerabilities": {"a": {}, "b": {}}, "metadata": {"vulnerabilities": {"total": 2}}}
LOOKUP_SCORE = 3  # two outdated or two vulnerable packages fall in the band of 2-3 of both items' thresholds
STUB = """#!/bin/sh
echo "$@" >> "$STUB_LOG"
if [ "$1" = "--version" ]; then echo %s; exit 0; fi
if [ "$1" = "audit" ]; then echo '%s'; else echo '%s'; fi
exit 1
"""
ONLINE_OPTION = "--online"
SCORES_ID, SCORES_TYPE, SCORES_SCORE = 0, 2, 5
NOTE_PREFIX = "quality-score: note: "


def lookup_items():
    """The rubric items measured by the dependency lookups, read from the shipped rubric."""
    return [item.id for item in load_rubric(RUBRIC_PATH).items if item.type == MEASURED and item.measured.tool_id in TOOL_IDS]


class LookupCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = os.path.realpath(folder.name)
        self.project = os.path.join(root, "demo")
        self.answers = os.path.join(root, "answers")
        self.log = os.path.join(root, "npm-calls.log")
        stubs = os.path.join(root, "stubs")
        os.makedirs(self.answers)
        make_files(self.project, {"README.md": "# demo\n", "package.json": "{}", "src/index.js": "module.exports = 1;\n"})
        self.write_stub(stubs, json.dumps(OUTDATED), json.dumps(AUDIT))
        open(self.log, "w").close()
        self.env = dict(os.environ, PATH=stubs + os.pathsep + os.environ["PATH"], STUB_LOG=self.log)
        self.before = tree_hash(self.project)

    def write_stub(self, folder, outdated_answer, audit_answer):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "npm")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(STUB % (STUB_VERSION, audit_answer, outdated_answer))
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def entry(self, arguments):
        done = subprocess.run([sys.executable, ENTRY] + arguments, cwd=self.project, capture_output=True, text=True, check=False, env=self.env)
        return done.returncode, done.stdout, done.stderr

    def pipeline(self, *build_options):
        """plan, validate and build from inside the project; returns (Scores rows by id, Run Info by label, build stderr)."""
        code, out, err = self.entry(["plan"])
        self.assertEqual((0, ""), (code, err))
        plan = json.loads(out)
        results = write_canned_results(plan, self.answers)
        code, out, err = self.entry(["validate", "--work-dir", plan["workDir"]] + results)
        self.assertEqual(0, code, err)
        code, out, err = self.entry(["build", "--work-dir", plan["workDir"]] + results + list(build_options))
        self.assertEqual(0, code, err)
        path = out.splitlines()[0]
        self.assertEqual(self.before, tree_hash(self.project, skip=(path, report_beside(path))))
        workbook = load_workbook(path, data_only=True)
        rows = {row[SCORES_ID]: row for row in workbook["Scores"].iter_rows(min_row=2, values_only=True)}
        info = {row[0]: row[1] for row in workbook["Run Info"].iter_rows(min_row=2, values_only=True)}
        return rows, info, err

    def npm_calls(self):
        with open(self.log, encoding="utf-8") as handle:
            return handle.read().splitlines()


class OfflineDefaultTest(LookupCase):
    def test_default_run_run_info_lists_no_online_checks(self):
        items = lookup_items()
        self.assertTrue(items)
        rows, info, err = self.pipeline()
        self.assertEqual("", err)
        self.assertFalse(info["Online checks"])
        for tool_id in TOOL_IDS:
            self.assertNotIn(tool_id, info["Tools ran"] or "")
        self.assertEqual([], self.npm_calls())  # the package tool was never started, so the package list went nowhere
        for item in items:
            self.assertEqual(JUDGED_TOOL_UNAVAILABLE_LABEL, rows[item][SCORES_TYPE], item)


class OptInLookupTest(LookupCase):
    def test_opt_in_with_stub_run_info_lists_online_check(self):
        items = lookup_items()
        rows, info, err = self.pipeline(ONLINE_OPTION)
        self.assertEqual("", err)
        for tool_id in TOOL_IDS:
            label = "%s npm %s" % (tool_id, STUB_VERSION)
            self.assertIn(label, info["Online checks"])
            self.assertIn(label, info["Tools ran"])
        for item in items:
            self.assertEqual((TYPE_MEASURED, LOOKUP_SCORE), (rows[item][SCORES_TYPE], rows[item][SCORES_SCORE]), item)
        self.assertIn("outdated --json", self.npm_calls())
        self.assertIn("audit --json", self.npm_calls())

    def test_opt_in_lookup_failure_falls_back_to_judged_with_note(self):
        failure = json.dumps({"error": {"summary": "registry unreachable"}})
        self.write_stub(os.path.join(os.path.dirname(self.log), "stubs"), failure, failure)
        rows, info, err = self.pipeline(ONLINE_OPTION)
        self.assertFalse(info["Online checks"])
        for item in lookup_items():
            self.assertEqual(JUDGED_TOOL_UNAVAILABLE_LABEL, rows[item][SCORES_TYPE], item)
        self.assertIn(NOTE_PREFIX, err)
        self.assertIn("registry unreachable", err)


if __name__ == "__main__":
    unittest.main()
