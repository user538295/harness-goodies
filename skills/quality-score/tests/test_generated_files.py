"""Generated files (lockfiles, minified bundles, source maps) are left out of judging, listed in the plan, noted in the build and counted in Run Info."""
import json
import os
import re

from openpyxl import load_workbook

from scoring.adapters import complexity, cycles
from scoring.adapters.duplication import DuplicationAdapter
from scoring.adapters.git_history import GitHistoryAdapter
from scoring.detector import REPORT_MARKER, detect, is_generated, is_own_report
from scoring.environment import Environment, ProcessResult
from scoring.judge_prompts import plan_slices
from tests.support import make_files
from tests.test_adapters_analyzers import JSCPD_REPORT, fake_run, finder
from tests.test_adapters_git import GIT, changes, history
from tests.test_cli import CliCase

GENERATED = {"package-lock.json": "{" + '"x": 1,' * 5000 + "}\n", "yarn.lock": "a@1:\n" * 2000, "dist-bundle/app.min.js": "var a=1;" * 3000,
             "web/site.min.css": "a{}" * 1000, "web/app.js.map": '{"version":3}', "go.sum": "mod v1 h1:abc\n" * 500}
SOURCES = {"app/main.py": "def main():\n    return 1\n", "locks.py": "LOCK = 1\n", "docs/unlock.md": "text\n"}


class GeneratedNameTests(CliCase):
    def test_lockfiles_bundles_and_maps_are_generated_and_sources_are_not(self):
        for name in ("package-lock.json", "PACKAGE-LOCK.JSON", "yarn.lock", "Cargo.lock", "poetry.lock", "pnpm-lock.yaml", "go.sum",
                     "app.min.js", "site.min.css", "app.js.map", "site.css.map", "npm-shrinkwrap.json", "Package.resolved"):
            self.assertTrue(is_generated(name), name)
        for name in ("locks.py", "unlock.md", "lock.py", "minimal.js", "main.map.py", "package.json", "sum.go", "readme.md"):
            self.assertFalse(is_generated(name), name)

    def report_page(self, body="<p>x</p>"):
        return "<!doctype html><html><head>\n<meta charset=\"utf-8\">\n%s\n</head><body>%s</body></html>" % (REPORT_MARKER.decode(), body)

    def test_the_html_report_of_an_earlier_run_is_recognised_and_look_alikes_are_not(self):
        """A run inside the project leaves its report there; the next run must not judge it as the project's own page."""
        page = self.report_page()
        for name in ("quality-score-demo-2026-12-15.html", "quality-score-demo-2026-12-15-140507-2.html", "Quality-Score-Demo-2026-12-15.HTML",
                     "quality-score-demo-2026-12-15-2.html"):
            make_files(self.project, {name: page})
            self.assertTrue(is_own_report(os.path.join(self.project, name)), name)
        for name in ("quality-score.html", "quality-score-.html", "my-quality-score-demo-2026-12-15.html", "quality-score-demo.md",
                     "quality-score-demo-2026-12-15.xlsx", "quality-scores.html", "quality-score-notes.html", "quality-score-demo-2026-12.html"):
            make_files(self.project, {name: page})
            self.assertFalse(is_own_report(os.path.join(self.project, name)), name)

    def test_a_user_file_named_like_a_report_but_without_the_marker_is_not_a_report(self):
        make_files(self.project, {"quality-score-demo-2026-12-15.html": "<html><body><h1>My own page</h1></body></html>"})
        self.assertFalse(is_own_report(os.path.join(self.project, "quality-score-demo-2026-12-15.html")))

    def test_a_missing_file_is_not_a_report(self):
        self.assertFalse(is_own_report(os.path.join(self.project, "quality-score-demo-2026-12-15.html")))

    def test_a_user_file_named_like_a_report_is_planned_and_a_real_report_is_not(self):
        make_files(self.project, {"quality-score-mine-2026-12-15.html": "<html><body>mine</body></html>",
                                  "quality-score-demo-2026-12-15.html": self.report_page(), "app.py": "x = 1\n"})
        plan = plan_slices(self.project)
        self.assertIn("quality-score-mine-2026-12-15.html", plan.assigned_files)
        self.assertNotIn("quality-score-demo-2026-12-15.html", plan.assigned_files)

    def test_a_report_in_the_project_is_in_no_slice_unlisted_and_does_not_make_the_project_a_ui_project(self):
        make_files(self.project, {"quality-score-demo-2026-12-15.html": self.report_page("<p>x</p>" * 3000)})
        plan = plan_slices(self.project)
        self.assertEqual((), plan.generated_files)
        self.assertNotIn("quality-score-demo-2026-12-15.html", plan.assigned_files)
        self.assertFalse(detect(self.project, Environment(run=lambda argv, cwd: ProcessResult(128, "", ""))).layers.ui)


class PlanTests(CliCase):
    def setUp(self):
        super().setUp()
        make_files(self.project, {**GENERATED, **SOURCES})

    def test_generated_files_are_in_no_slice_and_are_listed_apart(self):
        plan = plan_slices(self.project)
        self.assertEqual(sorted(("app/main.py", "locks.py", "docs/unlock.md", "tests/test_main.py", "app/util.py")), sorted(plan.assigned_files))
        self.assertEqual(sorted(GENERATED), sorted(plan.generated_files))
        self.assertEqual((), plan.skipped_files)

    def test_one_huge_lockfile_does_not_make_a_slice(self):
        make_files(self.project, {"package-lock.json": "x" * 4 * 500_000})
        self.assertEqual(1, len(plan_slices(self.project).slices))

    def test_size_facts_count_only_what_the_judges_read(self):
        without = detect(self.project, Environment(run=lambda argv, cwd: ProcessResult(128, "", ""))).size
        make_files(self.project, {"extra-lock/yarn.lock": "x" * 4000})
        with_more = detect(self.project, Environment(run=lambda argv, cwd: ProcessResult(128, "", ""))).size
        self.assertEqual(without, with_more)
        self.assertEqual(len(plan_slices(self.project).assigned_files), without.files)

    def test_plan_names_the_generated_files(self):
        plan = self.plan()
        self.assertEqual(sorted(GENERATED), plan["generatedFiles"])
        self.assertEqual([], plan["skippedFiles"])

    def test_build_notes_the_generated_files_and_run_info_counts_them(self):
        plan = self.plan()
        paths = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + paths)
        self.assertEqual(0, code)
        self.assertIn("quality-score: note: %d generated file(s) were left out of judging" % len(GENERATED), err)
        self.assertIn("package-lock.json", err)
        info = {row[0]: row[1] for row in load_workbook(out.splitlines()[0])["Run Info"].iter_rows(min_row=2, values_only=True)}
        self.assertEqual(len(GENERATED), info["Generated files left out"])
        self.assertEqual("none", info["Skipped folders"])

    def test_a_long_generated_list_is_cut_in_the_note_but_counted_whole(self):
        make_files(self.project, {"lockdir/%02d.min.js" % number: "x" for number in range(40)})
        plan = self.plan()
        paths = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + paths)
        self.assertEqual(0, code)
        note = next(line for line in err.splitlines() if "generated file(s)" in line)
        self.assertIn("%d generated file(s)" % (len(GENERATED) + 40), note)
        self.assertIn("more", note)
        self.assertLess(len(note), 1500)

    def test_no_generated_files_leaves_no_note(self):
        for name in GENERATED:
            os.remove(os.path.join(self.project, *name.split("/")))
        plan = self.plan()
        paths = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + paths)
        self.assertEqual((0, ""), (code, err))


class SkippedFolderTests(CliCase):
    def setUp(self):
        super().setUp()
        make_files(self.project, {"node_modules/lib/index.js": "x = 1\n", "src/build/make.py": "x = 1\n", "web/dist/app.js": "x = 1\n",
                                  "node_modules/lib/node_modules/inner.js": "x = 1\n", ".git/config": "x\n"})

    def test_plan_lists_the_folders_this_project_skipped_outermost_only(self):
        plan = plan_slices(self.project)
        self.assertEqual((".git", "node_modules", "src/build", "web/dist"), plan.skipped_folders)
        self.assertEqual([".git", "node_modules", "src/build", "web/dist"], self.plan()["skippedFolders"])

    def test_run_info_names_the_skipped_folders_of_the_run_and_cuts_a_long_list(self):
        plan = self.plan()
        paths = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + paths)
        self.assertEqual(0, code)
        info = {row[0]: row[1] for row in load_workbook(out.splitlines()[0])["Run Info"].iter_rows(min_row=2, values_only=True)}
        self.assertEqual(".git, node_modules, src/build, web/dist", info["Skipped folders"])
        make_files(self.project, {"pkg%02d/node_modules/x.js" % number: "x\n" for number in range(30)})
        plan = self.plan()
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + self.write_results(plan, self.cwd))
        info = {row[0]: row[1] for row in load_workbook(out.splitlines()[0])["Run Info"].iter_rows(min_row=2, values_only=True)}
        self.assertTrue(info["Skipped folders"].endswith(" and 14 more"), info["Skipped folders"])


class JscpdIgnoresGeneratedTests(CliCase):
    def test_generated_files_are_not_measured_for_duplication(self):
        calls = []
        DuplicationAdapter(finder("jscpd"), fake_run("", writes={"jscpd-report.json": json.dumps(JSCPD_REPORT)}, calls=calls)).measure("/p", "i")
        analysis = next(argv for argv in calls if "--ignore" in argv)
        ignored = analysis[analysis.index("--ignore") + 1].split(",")
        for pattern in ("**/package-lock.json", "**/*.lock", "**/*.min.js", "**/*.js.map", "**/go.sum"):
            self.assertIn(pattern, ignored)


class MeasuringToolsSkipGeneratedTests(CliCase):
    def test_lizard_is_told_to_skip_generated_files(self):
        arguments = " ".join(complexity.ARGUMENTS)
        for pattern in ("*.min.js", "*.js.map", "*/package-lock.json", "*/go.sum"):
            self.assertIn("-x %s" % pattern, arguments)

    def test_madge_exclude_pattern_matches_generated_files_and_only_them(self):
        pattern = re.compile(cycles.EXCLUDE_PATTERN)
        for path in ("dist/app.min.js", "src/vendor/app.min.js", "node_modules/a/index.js", "web/app.js.map", "package-lock.json", "a/yarn.lock"):
            self.assertTrue(pattern.search(path), path)
        for path in ("src/app.js", "src/minjs.js", "src/lock.js", "src/a.min.js.ts", "package.json"):
            self.assertFalse(pattern.search(path), path)

    def test_lockfile_churn_does_not_count_as_a_change_hotspot(self):
        """Every commit rewrites the lockfile: it must not turn into the most-changed file of the history."""
        files = {"a.py": 3, **{"f%d.py" % number: 1 for number in range(9)}}
        commits = [[*commit, "package-lock.json", "web/app.min.js"] for commit in changes(files)]
        run = lambda argv, cwd: ProcessResult(0, history(*commits), "")
        measurement = GitHistoryAdapter(lambda name: GIT if name == "git" else None, run).measure("/p", "git-history-01")
        self.assertEqual("most changed: a.py (3 changes)", measurement.evidence)
        self.assertAlmostEqual(100 * 3 / 12, measurement.value, places=1)
