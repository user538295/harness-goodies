"""End to end on a large tree (S4): the real entry script on a generated project at the size threshold. Proves the scripted pipeline prints
the advisory warning, never waits for an answer, and still judges every file and writes the workbook; that an agent prints the warning and goes
on without asking is covered by the manual test of the plan."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook

from scoring import run_info
from tests.support import make_files
from tests.test_cli import ENTRY, report_beside, tree_hash
from tests.test_e2e_profiles import run_entry, write_canned_results

FOLDERS = 20
WARNING_PREFIX = "quality-score: note: this project is large (%d files"
WORKBOOK_PREFIX = "quality-score-demo-"
INPUT_TIMEOUT_SECONDS = 120


def large_tree():
    """One tiny python file per count of the size threshold, spread over folders; `{relative path: text}`."""
    return {"pkg%02d/module%04d.py" % (number % FOLDERS, number): "VALUE = %d\n" % number for number in range(run_info.LARGE_PROJECT_FILES)}


class LargeTreeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = os.path.realpath(folder.name)
        self.answers = os.path.join(self.root, "answers")
        os.makedirs(self.answers)
        self.large = os.path.join(self.root, "demo")
        make_files(self.large, large_tree())
        self.before = tree_hash(self.large)

    def test_large_tree_prints_warning_and_writes_workbook(self):
        count = run_info.LARGE_PROJECT_FILES
        code, out, err = run_entry(["plan"], self.large)
        self.assertEqual(0, code)
        self.assertEqual(1, len(err.splitlines()))
        self.assertTrue(err.startswith(WARNING_PREFIX % count), err)
        plan = json.loads(out)
        self.assertEqual(count, sum(len(part["files"]) for part in plan["slices"]))
        results = write_canned_results(plan, self.answers)
        code, out, err = run_entry(["validate", "--work-dir", plan["workDir"]] + results, self.large)
        self.assertEqual((0, ""), (code, err))
        code, out, err = run_entry(["build", "--work-dir", plan["workDir"]] + results, self.large)
        self.assertEqual((0, ""), (code, err))
        path = out.splitlines()[0]
        self.assertEqual(self.large, os.path.dirname(path))
        self.assertTrue(os.path.basename(path).startswith(WORKBOOK_PREFIX))
        info = {row[0]: row[1] for row in load_workbook(path, data_only=True)["Run Info"].iter_rows(min_row=2, values_only=True)}
        self.assertEqual(count, info["Files read"])
        self.assertEqual(count, info["Project files"])
        self.assertEqual(self.before, tree_hash(self.large, skip=(path, report_beside(path))))

    def test_large_tree_plan_never_waits_for_input(self):
        """stdin is an open pipe nobody writes to or closes: a prompt would hang until the timeout instead of finishing."""
        reader, writer = os.pipe()
        self.addCleanup(os.close, writer)
        with os.fdopen(reader) as silent:
            done = subprocess.run([sys.executable, ENTRY, "plan"], cwd=self.large, stdin=silent, capture_output=True, text=True,
                                  timeout=INPUT_TIMEOUT_SECONDS, check=False)
        self.assertEqual(0, done.returncode)
        self.assertIn(WARNING_PREFIX % run_info.LARGE_PROJECT_FILES, done.stderr)
