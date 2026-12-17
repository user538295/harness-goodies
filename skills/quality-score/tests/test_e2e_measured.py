"""End to end on the measuring step (S5, S6, S7, S8, S28): the real entry script runs as a child process from inside the fixture project with canned
judge output and a PATH the test controls, and the workbook it leaves behind is read as a user would. Three shapes: a project with an existing
coverage report and a measuring tool on PATH (rows measured, tools listed in Run Info), a project with no measuring tool and no report (rows
judged and labelled "tool unavailable"), and a plain folder that is not a git repository (history unavailable, no error). That the tools
behave on a real project is covered by the manual test of the plan."""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile

from openpyxl import load_workbook

from scoring.aggregate import TYPE_MEASURED
from scoring.rubric import MEASURED
from scoring.presentation import JUDGED_TOOL_UNAVAILABLE_LABEL
from tests.support import make_files
from tests.test_cli import ENTRY, build_outputs, tree_hash
from tests.test_e2e_profiles import SCORE, SCORES_ID, SCORES_STATUS, ProfileCase, write_canned_results

COVERAGE_ITEM = "coverage-01"
COMPLEXITY_ITEM = "code-structure-01"
HISTORY_ITEM = "git-history-01"
SCORES_TYPE, SCORES_SCORE, SCORES_EVIDENCE, SCORES_RATIONALE = 2, 5, 7, 8
STATUS_SCORED = "scored"
COVERAGE_REPORT = "coverage.xml"
COVERAGE_LINE_RATE = 0.9  # 90 percent: above the 85 threshold, so band 5
COVERAGE_SCORE = 5
COMPLEXITY_VERSION = "1.26.1"
# lizard --csv rows (no header): NLOC,CCN,token,PARAM,length,location,file,function,long_name,start,end; the average CCN of 10 is band 3 of 5
LIZARD_CSV = ('1,4,50,1,1,"f@2-2@./app/main.py","./app/main.py","f","f( x )",2,2\n'
              '5,16,21,1,5,"two@5-9@./app/util.py","./app/util.py","two","two( x )",5,9\n')
COMPLEXITY_SCORE = 3
# PATH holds only the stub folder, so the stub uses shell builtins alone
LIZARD_STUB = "#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo %s; exit 0; fi\n%s" % (
    COMPLEXITY_VERSION, "".join("echo '%s'\n" % row for row in LIZARD_CSV.splitlines()))
EXECUTED_MARKER = "project-code-was-run.flag"
PROJECT_CODE_THAT_MUST_NOT_RUN = "open(%r, 'w').close()\n\n\ndef test_marker():\n    pass\n" % EXECUTED_MARKER
FIXTURE = {"README.md": "# demo\n", "app/__init__.py": "", "app/main.py": "def main():\n    return 1\n", "app/util.py": "X = 1\n",
           "tests/test_main.py": PROJECT_CODE_THAT_MUST_NOT_RUN, "conftest.py": PROJECT_CODE_THAT_MUST_NOT_RUN}
COVERAGE_XML = '<?xml version="1.0"?>\n<coverage version="7" line-rate="%s" branch-rate="0"></coverage>\n' % COVERAGE_LINE_RATE


def run_entry(arguments, cwd, path_dirs):
    """Runs the entry script as a user would, with PATH limited to `path_dirs`; returns (exit code, stdout, stderr)."""
    environment = dict(os.environ, PATH=os.pathsep.join(path_dirs))
    done = subprocess.run([sys.executable, ENTRY] + arguments, cwd=cwd, env=environment, capture_output=True, text=True, check=False)
    return done.returncode, done.stdout, done.stderr


class MeasuredCase(ProfileCase):
    def make_dir(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return os.path.realpath(folder.name)

    def pipeline(self, files, path_dirs):
        """Writes the fixture, runs plan, validate and build from inside it with PATH `path_dirs`; returns (workbook, stdout of build, stderr)."""
        root = self.make_dir()
        self.project = os.path.join(root, "demo")
        answers = os.path.join(root, "answers")
        os.makedirs(answers)
        make_files(self.project, files)
        self.before = tree_hash(self.project)
        code, out, err = run_entry(["plan"], self.project, path_dirs)
        self.assertEqual(0, code, err)
        plan = json.loads(out)
        results = write_canned_results(plan, answers)
        code, out, err = run_entry(["validate", "--work-dir", plan["workDir"]] + results, self.project, path_dirs)
        self.assertEqual(0, code, err)
        code, out, err = run_entry(["build", "--work-dir", plan["workDir"]] + results, self.project, path_dirs)
        self.assertEqual(0, code, err)
        path, score_line, report = build_outputs(out)
        self.assertEqual(self.before, tree_hash(self.project, skip=(path, report)))
        self.assertFalse(os.path.exists(os.path.join(self.project, EXECUTED_MARKER)))  # no project code or test ran
        return load_workbook(path, data_only=True), score_line, err

    def rows(self, workbook):
        return {row[SCORES_ID]: row for row in workbook["Scores"].iter_rows(min_row=2, values_only=True)}

    def tool_dir(self, **scripts):
        """A folder holding one executable stub per `{tool name: script text}`."""
        folder = self.make_dir()
        for name, text in scripts.items():
            path = os.path.join(folder, name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        return folder

    def measured_ids(self):
        return {item.id for item in self.rubric().items if item.type == MEASURED}


class MeasuredFixtureTest(MeasuredCase):
    def test_fixture_with_coverage_report_rows_measured(self):
        tools = self.tool_dir(lizard=LIZARD_STUB)
        workbook, _, err = self.pipeline({**FIXTURE, COVERAGE_REPORT: COVERAGE_XML}, [tools])
        self.assertEqual("", err)
        rows = self.rows(workbook)
        coverage = rows[COVERAGE_ITEM]  # S7: the value comes from the existing report
        self.assertEqual((TYPE_MEASURED, STATUS_SCORED, COVERAGE_SCORE),
                         (coverage[SCORES_TYPE], coverage[SCORES_STATUS], coverage[SCORES_SCORE]))
        self.assertRegex(coverage[SCORES_EVIDENCE], r"^%s \(written \d{4}-\d{2}-\d{2}\)$" % re.escape(COVERAGE_REPORT))
        self.assertIn("90", coverage[SCORES_RATIONALE])
        complexity = rows[COMPLEXITY_ITEM]  # S5: the tool number goes through the rubric thresholds
        self.assertEqual((TYPE_MEASURED, STATUS_SCORED, COMPLEXITY_SCORE), (complexity[SCORES_TYPE], complexity[SCORES_STATUS], complexity[SCORES_SCORE]))
        self.assertEqual("app/util.py:5 two (CCN 16)", complexity[SCORES_EVIDENCE])
        self.assertEqual({COVERAGE_ITEM, COMPLEXITY_ITEM}, {item_id for item_id, row in rows.items() if row[SCORES_TYPE] == TYPE_MEASURED})
        for item_id in self.measured_ids() - {COVERAGE_ITEM, COMPLEXITY_ITEM}:  # every other measured item still has a judged score
            self.assertEqual((JUDGED_TOOL_UNAVAILABLE_LABEL, SCORE), (rows[item_id][SCORES_TYPE], rows[item_id][SCORES_SCORE]), item_id)
        self.assertEqual(["complexity " + COMPLEXITY_VERSION, "coverage report"], sorted(self.run_info(workbook)["Tools ran"].split(", ")))


class FallbackFixtureTest(MeasuredCase):
    def test_fixture_without_tools_rows_labelled_tool_unavailable(self):
        nothing_installed = self.make_dir()
        workbook, score_line, err = self.pipeline(FIXTURE, [nothing_installed])  # S6, S8: no tool on PATH and no coverage report
        self.assertEqual("", err)
        rows = self.rows(workbook)
        self.assertEqual(self.measured_ids(), {item_id for item_id, row in rows.items() if row[SCORES_TYPE] == JUDGED_TOOL_UNAVAILABLE_LABEL})
        for item_id in self.measured_ids():  # judged with evidence, not left unscored
            row = rows[item_id]
            self.assertEqual((STATUS_SCORED, SCORE), (row[SCORES_STATUS], row[SCORES_SCORE]), item_id)
            self.assertTrue(row[SCORES_EVIDENCE], item_id)
        self.assertNotIn(TYPE_MEASURED, {row[SCORES_TYPE] for row in rows.values()})
        self.assertIsNone(self.run_info(workbook)["Tools ran"])
        self.assertEqual("overall score: %.1f" % SCORE, score_line)


class NonGitFixtureTest(MeasuredCase):
    def test_non_git_fixture_completes(self):
        git_dir = os.path.dirname(subprocess.run(["which", "git"], capture_output=True, text=True, check=True).stdout.strip())
        workbook, score_line, err = self.pipeline(FIXTURE, [git_dir])  # S28: git is installed, the project is not a repository
        self.assertFalse(os.path.exists(os.path.join(self.project, ".git")))
        self.assertEqual("", err)
        history = self.rows(workbook)[HISTORY_ITEM]
        self.assertEqual((JUDGED_TOOL_UNAVAILABLE_LABEL, STATUS_SCORED, SCORE), (history[SCORES_TYPE], history[SCORES_STATUS], history[SCORES_SCORE]))
        self.assertEqual("n/a", self.run_info(workbook)["Commit"])
        self.assertNotIn("git-history", self.run_info(workbook)["Tools ran"] or "")
        self.assertEqual("overall score: %.1f" % SCORE, score_line)
