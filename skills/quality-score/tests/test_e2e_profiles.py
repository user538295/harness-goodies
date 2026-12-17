"""End to end on two project shapes: a library (no UI, database, API or personal data) and a monorepo (several languages and every layer in
one tree). The real entry script runs as a child process from inside the project with no path argument and canned judge output; the
workbook it leaves behind is checked as a user would read it. That an agent follows SKILL.md is covered by the manual tests of the plan."""
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook

from scoring.judge_prompts import judged_items
from scoring.rubric import load as load_rubric
from scoring.workdir import load as load_plan
from tests.support import RUBRIC_PATH, make_files
from tests.test_cli import ENTRY, build_outputs, tree_hash

LIBRARY = {"README.md": "# mylib\n", "pyproject.toml": "[project]\nname = 'mylib'\n", "mylib/__init__.py": "",
           "mylib/core.py": "def add(a, b):\n    return a + b\n", "mylib/text.py": "def shout(s):\n    return s.upper()\n",
           "tests/test_core.py": "from mylib.core import add\n", "docs/guide.md": "Use add().\n"}
MONOREPO = {"README.md": "# shop\n", "services/api/main.go": "package main\n", "services/api/routes/orders.go": "package routes\n",
            "services/api/routes/health.go": "package routes\n", "services/api/customers.go": "package main\n",
            "web/src/App.tsx": "export const App = () => null;\n", "web/src/index.ts": "export {};\n",
            "db/migrations/001_init.sql": "create table t (id int);\n", "tools/report.py": "def report():\n    return 1\n",
            "tools/tests/test_report.py": "import report\n", "libs/core/Core.java": "class Core {}\n"}
MONOREPO_LANGUAGES = "Go, Java, Python, SQL, TypeScript"
MONOREPO_LAYERS = ("ui", "database", "api", "tests", "personal_data")
LIBRARY_LAYERS = "tests"
TEST_AREAS = ("test-coverage", "test-quality")
ALWAYS = "always"
NOT_APPLICABLE = "not applicable"
SCORE = 4
SCORED_TEXT = re.compile(r"^scored (\d+) of (\d+)$")
SCORES_ID, SCORES_AREA, SCORES_STATUS = 0, 1, 4
SUMMARY_AREA, SUMMARY_AVERAGE, SUMMARY_SCORED, SUMMARY_TOTAL = 0, 1, 2, 3
OVERALL_LABEL = "Overall"


_git_only_folder = []


def git_only_path():
    """A PATH folder holding only `git`: the tests that score canned judge answers assume no measuring tool (lizard, jscpd, madge) is
    installed, and a machine that has one would measure items the canned answers score by hand."""
    if not _git_only_folder:
        folder = tempfile.mkdtemp(prefix="quality-score-path-")
        atexit.register(shutil.rmtree, folder, ignore_errors=True)
        os.symlink(shutil.which("git"), os.path.join(folder, "git"))
        _git_only_folder.append(folder)
    return _git_only_folder[0]


def run_entry(arguments, cwd):
    """Runs the entry script as a user would, on a PATH with git and no measuring tool; returns (exit code, stdout, stderr)."""
    done = subprocess.run([sys.executable, ENTRY] + arguments, cwd=cwd, capture_output=True, text=True, check=False,
                          env={**os.environ, "PATH": git_only_path()})
    return done.returncode, done.stdout, done.stderr


def write_canned_results(plan, folder):
    """One canned judge answer per slice: every item the slice's prompt asks for is scored, evidence on its first file, every file read."""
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


def applicable(item):
    return item.applies_to == ALWAYS or item.area in TEST_AREAS


class ProfileCase(unittest.TestCase):
    def run_pipeline(self, files):
        """Writes the fixture, runs plan, validate and build from inside it with no path argument; returns (workbook, plan, build output)."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = os.path.realpath(folder.name)
        self.project = os.path.join(root, "demo")
        answers = os.path.join(root, "answers")
        os.makedirs(answers)
        make_files(self.project, files)
        self.before = tree_hash(self.project)
        code, out, err = run_entry(["plan"], self.project)
        self.assertEqual((0, ""), (code, err))
        plan = json.loads(out)
        results = write_canned_results(plan, answers)
        code, out, err = run_entry(["validate", "--work-dir", plan["workDir"]] + results, self.project)
        self.assertEqual(0, code, err)
        self.assertEqual([[]], [entry["rescore"] for entry in json.loads(out)])
        code, out, err = run_entry(["build", "--work-dir", plan["workDir"]] + results, self.project)
        self.assertEqual((0, ""), (code, err))
        path, score_line, report = build_outputs(out)
        self.assertEqual(self.before, tree_hash(self.project, skip=(path, report)))
        return load_workbook(path, data_only=True), plan, score_line

    def rubric(self):
        return load_rubric(RUBRIC_PATH)

    def statuses(self, workbook):
        return {row[SCORES_ID]: row[SCORES_STATUS] for row in workbook["Scores"].iter_rows(min_row=2, values_only=True)}

    def run_info(self, workbook):
        return {row[0]: row[1] for row in workbook["Run Info"].iter_rows(min_row=2, values_only=True)}

    def summary(self, workbook):
        """({area: (average or None, scored, total)}, (overall average or None, scored, total), the `scored X of Y` text)."""
        rows = [row for row in workbook["Summary"].iter_rows(min_row=2, values_only=True)]
        areas = {row[SUMMARY_AREA]: (row[SUMMARY_AVERAGE] or None, row[SUMMARY_SCORED], row[SUMMARY_TOTAL])
                 for row in rows if row[SUMMARY_AREA] not in (None, OVERALL_LABEL) and row[SUMMARY_SCORED] is not None}
        [overall] = [row for row in rows if row[SUMMARY_AREA] == OVERALL_LABEL]
        [text] = [row[SUMMARY_AREA] for row in rows if isinstance(row[SUMMARY_AREA], str) and SCORED_TEXT.match(row[SUMMARY_AREA])]
        return areas, (overall[SUMMARY_AVERAGE] or None, overall[SUMMARY_SCORED], overall[SUMMARY_TOTAL]), text


class LibraryTest(ProfileCase):
    def test_library_fixture_not_applicable_rows_and_totals(self):
        workbook, plan, score_line = self.run_pipeline(LIBRARY)
        rubric = self.rubric()
        statuses = self.statuses(workbook)
        self.assertEqual(sorted(item.id for item in rubric.items), sorted(statuses))
        skipped = {item.id for item in rubric.items if not applicable(item)}
        self.assertEqual({"ui", "database", "api", "personalData"}, {item.applies_to for item in rubric.items if item.id in skipped})
        self.assertEqual(skipped, {item_id for item_id, status in statuses.items() if status == NOT_APPLICABLE})
        for item in rubric.items:  # test items are scored even though a library has no UI, database or API
            if item.area in TEST_AREAS:
                self.assertEqual("scored", statuses[item.id])
        for part in plan["slices"]:  # the judges are never asked about an item that does not apply
            with open(part["promptFile"], encoding="utf-8") as handle:
                prompt = handle.read()
            self.assertFalse([item_id for item_id in skipped if item_id in prompt], part["id"])
            self.assertTrue(all(item.id in prompt for item in rubric.items if applicable(item)))
        areas, overall, text = self.summary(workbook)
        emptied = {area.id for area in rubric.areas if all(not applicable(item) for item in rubric.items if item.area == area.id)}
        self.assertTrue(emptied, "the rubric has an area that a library leaves entirely not applicable")
        for area_id in emptied:
            self.assertEqual((None, 0, 0), areas[area_id], area_id)
        average_of_remaining = [value[0] for area_id, value in areas.items() if area_id not in emptied]
        self.assertEqual(len(rubric.areas) - len(emptied), len(average_of_remaining))
        self.assertTrue(all(average == SCORE for average in average_of_remaining))
        count = sum(1 for item in rubric.items if applicable(item))
        self.assertEqual((SCORE, count, count), overall)
        self.assertEqual("scored %d of %d" % (count, count), text)
        self.assertEqual("overall score: %.1f" % SCORE, score_line)

    def test_library_run_info_lists_only_the_layers_it_has(self):
        workbook = self.run_pipeline(LIBRARY)[0]
        info = self.run_info(workbook)
        self.assertEqual(("demo", "Python", LIBRARY_LAYERS), (info["Project"], info["Languages"], info["Layers"]))
        self.assertEqual(len(LIBRARY), info["Files read"])


class MonorepoTest(ProfileCase):
    def test_monorepo_fixture_run_info_lists_languages_and_layers(self):
        workbook, plan, score_line = self.run_pipeline(MONOREPO)
        info = self.run_info(workbook)
        self.assertEqual("demo", info["Project"])
        self.assertEqual(MONOREPO_LANGUAGES, info["Languages"])
        self.assertEqual(", ".join(MONOREPO_LAYERS), info["Layers"])
        self.assertEqual(len(MONOREPO), info["Files read"])
        self.assertEqual(sorted(MONOREPO), sorted(name for part in plan["slices"] for name in part["files"]))
        rubric = self.rubric()
        statuses = self.statuses(workbook)
        self.assertEqual(len(rubric.items), len(statuses))  # one project: one row per item, not one set per sub-project
        self.assertNotIn(NOT_APPLICABLE, statuses.values())  # every layer is present, so every item applies
        _, overall, text = self.summary(workbook)
        self.assertEqual((SCORE, len(rubric.items), len(rubric.items)), overall)
        self.assertEqual("scored %d of %d" % (len(rubric.items), len(rubric.items)), text)
        self.assertEqual("overall score: %.1f" % SCORE, score_line)


if __name__ == "__main__":
    unittest.main()
