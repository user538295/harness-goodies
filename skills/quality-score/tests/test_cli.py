"""The quality-score entry script and its controller: arguments, openpyxl probe, plan -> build flow, project left untouched."""
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook

from scoring import rubric as rubric_module
from scoring.arguments import CURRENT_FOLDER, ArgumentError, parse
from scoring.cli import run
from scoring.environment import Environment
from tests.support import SKILL_DIR, make_files

ENTRY = os.path.join(SKILL_DIR, "quality_score.py")
FILES = {"app/main.py": "def main():\n    return 1\n", "app/util.py": "X = 1\n", "tests/test_main.py": "import app\n"}
BLOCK_OPENPYXL = "import runpy, sys; sys.modules['openpyxl'] = None; sys.argv = ['quality_score.py', 'detect']; runpy.run_path(%r, run_name='__main__')"


def tree_hash(root, skip=()):
    digest = hashlib.sha256()
    for folder, subfolders, names in os.walk(root):
        subfolders.sort()
        for name in sorted(names):
            path = os.path.join(folder, name)
            if path in skip:
                continue
            with open(path, "rb") as handle:
                digest.update(os.path.relpath(path, root).encode() + handle.read())
    return digest.hexdigest()


class ArgumentsTest(unittest.TestCase):
    def test_args_default_path_is_current_folder(self):
        self.assertEqual(CURRENT_FOLDER, parse(["detect"]).path)
        self.assertEqual(CURRENT_FOLDER, parse(["plan"]).path)
        self.assertEqual("/p", parse(["plan", "/p"]).path)

    def test_bad_arguments_are_rejected(self):
        for argv in ([], ["nope"], ["detect", "a", "b"], ["build", "r.json"], ["build", "--work-dir", "w"], ["validate", "--work-dir", "w", "--rescore", "r"],
                     ["build", "--work-dir"], ["build", "--work-dir", "w", "r", "--x"]):
            with self.assertRaises(ArgumentError, msg=argv):
                parse(argv)

    def test_build_separates_results_from_rescores(self):
        invocation = parse(["build", "--work-dir", "w", "a.json", "b.json", "--rescore", "c.json"])
        self.assertEqual(("a.json", "b.json"), invocation.results)
        self.assertEqual(("c.json",), invocation.rescores)


class CliCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = os.path.realpath(folder.name)
        self.project = os.path.join(self.root, "demo")
        self.cwd = os.path.join(self.root, "elsewhere")
        os.makedirs(self.cwd)
        make_files(self.project, FILES)

    def invoke(self, argv, cwd=None, **overrides):
        out, err = io.StringIO(), io.StringIO()
        environment = Environment(stdout=out, stderr=err, get_cwd=lambda: cwd or self.cwd, **overrides)
        return run(argv, environment, SKILL_DIR), out.getvalue(), err.getvalue()

    def plan(self, argv=None, cwd=None):
        code, out, err = self.invoke(["plan"] if argv is None else argv, cwd or self.project)
        self.assertEqual((0, ""), (code, err))
        return json.loads(out)

    def write_results(self, plan, folder):
        paths = []
        from scoring.rubric import load
        from scoring.judge_prompts import judged_items
        from scoring.workdir import load as load_plan
        saved = load_plan(plan["workDir"])
        items = judged_items(load(saved.rubric_path), saved.profile.layers)
        for part in plan["slices"]:
            scores = [{"itemId": item.id, "score": 4, "notApplicable": False, "matchedAnchor": item.anchors.five,
                       "evidence": [{"file": part["files"][0], "line": 1}], "rationale": "ok"} for item in items]
            path = os.path.join(folder, part["id"] + ".json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"sliceId": part["id"], "scores": scores, "assignedFiles": part["files"], "filesRead": part["files"]}, handle)
            paths.append(path)
        return paths


class FlowTest(CliCase):
    def test_validate_lists_assigned_files_the_judge_did_not_read(self):
        plan = self.plan()
        [path] = self.write_results(plan, self.cwd)
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
        document["filesRead"] = document["filesRead"][:1]
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)
        code, out, err = self.invoke(["validate", "--work-dir", plan["workDir"], path])
        self.assertEqual((0, ""), (code, err))
        [report] = json.loads(out)
        self.assertEqual(plan["slices"][0]["files"][1:], report["unreadFiles"])

    def test_validate_lists_no_unread_files_when_every_assigned_file_was_read(self):
        plan = self.plan()
        paths = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["validate", "--work-dir", plan["workDir"]] + paths)
        self.assertEqual((0, ""), (code, err))
        self.assertEqual([[]], [entry["unreadFiles"] for entry in json.loads(out)])

    def test_validate_lists_a_slice_that_has_no_result_as_wholly_unread(self):
        """A judging agent that failed or never wrote its file leaves no result: it must come back as a slice to send out again."""
        make_files(self.project, {"big/%d.py" % number: "x = 1\n" * 21000 for number in range(2)})  # about 63000 tokens: two slices
        plan = self.plan()
        self.assertEqual(2, len(plan["slices"]))
        first, second = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["validate", "--work-dir", plan["workDir"], first])
        self.assertEqual((0, ""), (code, err))
        report = {entry["sliceId"]: entry for entry in json.loads(out)}
        self.assertEqual([], report[plan["slices"][0]["id"]]["unreadFiles"])
        self.assertEqual((plan["slices"][1]["files"], []), (report[plan["slices"][1]["id"]]["unreadFiles"], report[plan["slices"][1]["id"]]["rescore"]))
        code, out, err = self.invoke(["validate", "--work-dir", plan["workDir"], first, second])
        self.assertEqual([[], []], [entry["unreadFiles"] for entry in json.loads(out)])

    def test_detect_defaults_to_current_folder(self):
        code, out, err = self.invoke(["detect"], self.project)
        self.assertEqual((0, ""), (code, err))
        self.assertEqual("demo", json.loads(out)["name"])

    def test_plan_writes_prompts_outside_the_project(self):
        plan = self.plan(["plan", self.project], self.cwd)
        self.assertFalse(os.path.realpath(plan["workDir"]).startswith(self.project + os.sep))
        self.assertTrue(all(os.path.isfile(part["promptFile"]) for part in plan["slices"]))
        self.assertEqual(sorted(FILES), sorted(f for part in plan["slices"] for f in part["files"]))

    def test_build_notes_the_items_left_unscored_for_want_of_evidence(self):
        plan = self.plan()
        [path] = self.write_results(plan, self.cwd)
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
        document["scores"][0]["evidence"] = []
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"], path])
        self.assertEqual(0, code)
        self.assertIn("quality-score: note: 1 item(s) have no valid evidence and are not in the overall score\n", err)

    def test_validate_lists_items_to_rescore(self):
        plan = self.plan()
        [path] = self.write_results(plan, self.cwd)
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
        document["scores"][0]["evidence"] = []
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)
        code, out, err = self.invoke(["validate", "--work-dir", plan["workDir"], path])
        self.assertEqual(0, code)
        [report] = json.loads(out)
        self.assertEqual([document["scores"][0]["itemId"]], [item["itemId"] for item in report["rescore"]])

    def test_run_writes_workbook_to_current_folder_and_prints_path_and_score(self):
        plan = self.plan()
        results = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + results)
        self.assertEqual((0, ""), (code, err))
        path, score = out.splitlines()
        self.assertEqual(self.cwd, os.path.dirname(path))
        self.assertEqual("overall score: 4.0", score)
        workbook = load_workbook(path)
        info = {row[0]: row[1] for row in workbook["Run Info"].iter_rows(min_row=2, values_only=True)}
        self.assertEqual(len(FILES), info["Files read"])
        self.assertEqual("demo", info["Project"])
        self.assertEqual(0, info["Items unscored"])
        self.assertGreater(info["Items scored"], 0)
        self.assertGreater(info["Items not applicable"], 0)  # the layer-gated items of a project without UI, database or API

    def test_library_fixture_summary_shows_scored_xOf_y(self):
        plan = self.plan()
        results = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + results)
        self.assertEqual((0, ""), (code, err))
        shipped = rubric_module.load(os.path.join(SKILL_DIR, "rubric.json"))
        applicable = [i for i in shipped.items if i.applies_to == "always"]
        summary = load_workbook(out.splitlines()[0], data_only=True)["Summary"]
        texts = [cell.value for row in summary.iter_rows() for cell in row if isinstance(cell.value, str)]
        self.assertIn("scored %d of %d" % (len(applicable), len(applicable)), texts)
        scores = load_workbook(out.splitlines()[0], data_only=True)["Scores"]
        statuses = [row[4] for row in scores.iter_rows(min_row=2, values_only=True)]
        self.assertEqual(len(shipped.items) - len(applicable), statuses.count("not applicable"))

    def build_workbook(self, files):
        make_files(self.project, files)
        plan = self.plan()
        results = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + results)
        self.assertEqual((0, ""), (code, err))
        return load_workbook(out.splitlines()[0], data_only=True)

    def test_monorepo_run_run_info_lists_languages_and_layers(self):
        workbook = self.build_workbook({"services/api/main.go": "package main\n", "services/api/routes/a.go": "package a\n",
                                        "web/App.tsx": "x\n", "db/migrations/001.sql": "select 1;\n"})
        info = {row[0]: row[1] for row in workbook["Run Info"].iter_rows(min_row=2, values_only=True)}
        self.assertEqual("demo", info["Project"])
        for language in ("Go", "Python", "SQL", "TypeScript"):
            self.assertIn(language, info["Languages"])
        for layer in ("ui", "database", "api", "tests"):
            self.assertIn(layer, info["Layers"])

    def test_no_personal_data_marks_privacy_item_not_applicable(self):
        statuses = {row[0]: row[4] for row in self.build_workbook({})["Scores"].iter_rows(min_row=2, values_only=True)}
        self.assertEqual("not applicable", statuses["database-02"])

    def test_personal_data_signals_make_privacy_item_applicable(self):
        statuses = {row[0]: row[4] for row in self.build_workbook({"app/customers.py": "X = 1\n"})["Scores"].iter_rows(min_row=2, values_only=True)}
        self.assertNotEqual("not applicable", statuses["database-02"])

    def test_build_notes_unread_files(self):
        plan = self.plan()
        [path] = self.write_results(plan, self.cwd)
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
        document["filesRead"] = document["filesRead"][:1]
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"], path])
        self.assertEqual(0, code)
        self.assertIn("quality-score: note: slice slice-1: 2 assigned file(s) were not read", err)

    def test_run_leaves_project_unchanged_except_workbook(self):
        for cwd in (self.cwd, os.path.join(self.project, "app")):
            before = tree_hash(self.project)
            plan = self.plan(["plan", self.project], cwd)
            self.assertEqual(before, tree_hash(self.project))
            results = self.write_results(plan, self.cwd)
            code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + results, cwd)
            self.assertEqual((0, ''), (code, err))
            workbook = out.splitlines()[0]
            self.assertEqual(cwd, os.path.dirname(workbook))
            self.assertEqual(before, tree_hash(self.project, skip=(workbook,)))
            if cwd != self.cwd:
                os.remove(workbook)


class ErrorTest(CliCase):
    def test_errors_are_one_line_with_exit_codes(self):
        cases = [(["plan", os.path.join(self.root, "missing")], 1, "is not a folder"), (["bogus"], 2, "usage"),
                 (["build", "--work-dir", self.root, "x.json"], 1, "no usable plan")]
        for argv, expected, text in cases:
            code, out, err = self.invoke(argv)
            self.assertEqual((expected, ""), (code, out), argv)
            self.assertTrue(err.startswith("quality-score: ") and err.count("\n") == 1 and text in err, err)

    def test_bad_result_file_is_a_judgment_error(self):
        plan = self.plan()
        bad = os.path.join(self.cwd, "bad.json")
        with open(bad, "w") as handle:
            handle.write("{")
        code, out, err = self.invoke(["validate", "--work-dir", plan["workDir"], bad])
        self.assertEqual(1, code)
        self.assertIn("not valid JSON", err)
        code, out, err = self.invoke(["validate", "--work-dir", plan["workDir"], os.path.join(self.cwd, "none.json")])
        self.assertEqual(1, code)
        self.assertIn("cannot read result", err)

    def test_missing_openpyxl_stops_with_one_line(self):
        completed = subprocess.run([sys.executable, "-c", BLOCK_OPENPYXL % ENTRY], capture_output=True, text=True, cwd=self.cwd)
        self.assertEqual(1, completed.returncode)
        self.assertEqual("quality-score: openpyxl is required: pip install openpyxl\n", completed.stderr)
        self.assertEqual("", completed.stdout)

    def test_missing_openpyxl_is_caught_through_the_import_hook(self):
        def blocked(name):
            raise ImportError(name)
        code, out, err = self.invoke(["detect"], import_module=blocked)
        self.assertEqual((1, ""), (code, out))
        self.assertIn("openpyxl is required", err)


if __name__ == "__main__":
    unittest.main()
