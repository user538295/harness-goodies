"""End to end: the real entry script as a child process on a fixture project, no path argument, canned judge output. Proves the scripted pipeline
(plan, validate, build) and the workbook it leaves behind; that an agent follows SKILL.md is covered by the manual tests of the plan."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree

from openpyxl import load_workbook

from scoring.judge_prompts import judged_items
from scoring.rubric import load as load_rubric
from scoring.workdir import load as load_plan
from tests.support import SKILL_DIR, make_files
from tests.test_cli import ENTRY, tree_hash

FIXTURE = {"README.md": "# demo\n", "app/__init__.py": "", "app/main.py": "def main():\n    return 1\n", "app/util.py": "X = 1\n",
           "app/store.py": "class Store:\n    pass\n", "web/App.tsx": "export const App = () => null;\n",
           "tests/test_main.py": "import app\n", ".gitignore": "*.pyc\n"}
FIXTURE_TOP = {name.split("/")[0] for name in FIXTURE}
WORKBOOK_PREFIX = "quality-score-demo-"
STDERR_PREFIX = "quality-score: "
SCORE = 4
SUMMARY_SHEET = "Summary"
SHEET_FILE = "xl/worksheets/sheet%d.xml"
NAMESPACE = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
CELL, FORMULA, RESULT = NAMESPACE + "c", NAMESPACE + "f", NAMESPACE + "v"
EMPTY_TEXT_TYPE = "str"
EMPTY_AVERAGE = '""'
SCORE_LINE = "overall score: %.1f" % SCORE


def run_entry(arguments, cwd):
    """Runs the entry script as a user would; returns (exit code, stdout, stderr)."""
    done = subprocess.run([sys.executable, ENTRY] + arguments, cwd=cwd, capture_output=True, text=True, check=False)
    return done.returncode, done.stdout, done.stderr


def write_canned_results(plan, folder):
    """One canned judge answer per slice: every item scored, evidence on the slice's first file, every assigned file read."""
    saved = load_plan(plan["workDir"])
    items = judged_items(load_rubric(saved.rubric_path), saved.profile.layers)
    paths = []
    for part in plan["slices"]:
        scores = [{"itemId": item.id, "score": SCORE, "notApplicable": False, "matchedAnchor": item.anchors.five,
                   "evidence": [{"file": part["files"][0], "line": 1}], "rationale": "canned"} for item in items]
        path = os.path.join(folder, part["id"] + ".result.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"sliceId": part["id"], "scores": scores, "assignedFiles": part["files"], "filesRead": part["files"]}, handle)
        paths.append(path)
    return paths


class PipelineCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = os.path.realpath(folder.name)
        self.project = os.path.join(self.root, "demo")
        self.answers = os.path.join(self.root, "answers")
        os.makedirs(self.answers)
        make_files(self.project, FIXTURE)
        self.before = tree_hash(self.project)
        self.file_count = sum(len(names) for _, _, names in os.walk(self.project))

    def pipeline(self):
        """plan, validate and build from inside the project, no path argument; returns the workbook path and the build output."""
        code, out, err = run_entry(["plan"], self.project)
        self.assertEqual((0, ""), (code, err))
        plan = json.loads(out)
        results = write_canned_results(plan, self.answers)
        code, out, err = run_entry(["validate", "--work-dir", plan["workDir"]] + results, self.project)
        self.assertEqual(0, code, err)
        self.assertEqual([[]], [entry["rescore"] for entry in json.loads(out)])
        code, out, err = run_entry(["build", "--work-dir", plan["workDir"]] + results, self.project)
        self.assertEqual(0, code, err)
        return out.splitlines()[0], out, err, plan


class PipelineTest(PipelineCase):
    def test_pipeline_run_writes_workbook_and_leaves_project_unchanged(self):
        path, out, err, plan = self.pipeline()
        self.assertEqual("", err)
        report = os.path.splitext(path)[0] + ".html"
        self.assertEqual([path, SCORE_LINE, "report: " + report], out.splitlines())
        self.assertEqual(self.project, os.path.dirname(path))
        self.assertTrue(os.path.basename(path).startswith(WORKBOOK_PREFIX))
        self.assertEqual(self.before, tree_hash(self.project, skip=(path, report)))
        self.assertEqual(sorted(FIXTURE_TOP | {os.path.basename(path), os.path.basename(report)}), sorted(os.listdir(self.project)))
        self.assertFalse(os.path.realpath(plan["workDir"]).startswith(self.project + os.sep))
        info = {row[0]: row[1] for row in load_workbook(path, data_only=True)["Run Info"].iter_rows(min_row=2, values_only=True)}
        self.assertEqual(self.file_count, info["Files read"])
        self.assertEqual(sorted(FIXTURE), sorted(name for part in plan["slices"] for name in part["files"]))

    def test_workbook_cached_values_readable_without_recalculation(self):
        path = self.pipeline()[0]
        formulas = load_workbook(path)
        values = load_workbook(path, data_only=True)
        checked = 0
        for position, sheet in enumerate(formulas.worksheets, start=1):
            stored = stored_results(path, position)
            for row in sheet.iter_rows():
                for cell in row:
                    if cell.data_type != "f":
                        continue
                    checked += 1
                    where = "%s!%s %s" % (sheet.title, cell.coordinate, cell.value)
                    self.assertIn(cell.coordinate, stored, where + " has no stored result")
                    cached = values[sheet.title][cell.coordinate].value
                    if cached is None:  # only the designed blank: the average of an area with nothing scored, stored as an explicit empty text
                        self.assertEqual((SUMMARY_SHEET, EMPTY_TEXT_TYPE), (sheet.title, stored[cell.coordinate]), where)
                        self.assertIn(EMPTY_AVERAGE, cell.value, where)
        self.assertGreater(checked, 0)


def stored_results(path, sheet_position):
    """{cell ref: type attribute} of every formula cell of the sheet that holds a `<v>` result element, read from the raw XML."""
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read(SHEET_FILE % sheet_position))
    return {cell.get("r"): cell.get("t") for cell in root.iter(CELL) if cell.find(FORMULA) is not None and cell.find(RESULT) is not None}
