"""Optional evidence sources through `build`: `--findings FILE` reads a clean-code-review report, `--ocr` runs `ocr scan` on the project.
Without the options neither source is touched, so a plain run never starts `ocr`."""
import json
import os
import unittest

from openpyxl import load_workbook

from scoring.arguments import ArgumentError, parse
from scoring.environment import NOT_STARTED_CODE, ProcessResult
from scoring.evidence import OCR_COMMAND
from scoring.xlsx_writer import SCORES_HEADER
from tests.support import make_files
from tests.test_cli import CliCase

EVIDENCE_COLUMN = SCORES_HEADER.index("Evidence")
REPORT = "[solid-05] · Major · Dependency Inversion Principle | app/main.py:1 | Replace the direct dependency with an interface\n"
OCR_OUTPUT = {"status": "success", "comments": [{"path": "app/util.py", "content": "Do not eval input.", "start_line": 1, "end_line": 1,
                                                 "category": "security", "severity": "critical"}]}


class Runner:
    """A process runner that records its calls and answers `ocr` with `ocr_result`; every other command is not installed."""

    def __init__(self, ocr_result=None):
        self.calls = []
        self.ocr_result = ocr_result or ProcessResult(NOT_STARTED_CODE, "", "not found")

    def __call__(self, argv, cwd):
        self.calls.append((list(argv), cwd))
        return self.ocr_result if tuple(argv) == OCR_COMMAND else ProcessResult(NOT_STARTED_CODE, "", "not found")

    def ocr_calls(self):
        return [call for call in self.calls if tuple(call[0]) == OCR_COMMAND]


class OptionsTest(unittest.TestCase):
    def test_build_parses_findings_file_and_ocr_switch(self):
        invocation = parse(["build", "--work-dir", "w", "r.json", "--findings", "report.txt", "--ocr"])
        self.assertEqual(("report.txt", True), (invocation.findings, invocation.ocr))
        self.assertEqual(("r.json",), invocation.results)
        plain = parse(["build", "--work-dir", "w", "r.json"])
        self.assertEqual(("", False), (plain.findings, plain.ocr))

    def test_evidence_options_belong_to_build_and_findings_needs_a_file(self):
        for argv in (["validate", "--work-dir", "w", "r.json", "--ocr"], ["validate", "--work-dir", "w", "r.json", "--findings", "f.txt"],
                     ["build", "--work-dir", "w", "r.json", "--findings"]):
            with self.assertRaises(ArgumentError, msg=argv):
                parse(argv)


class BuildEvidenceTest(CliCase):
    def build(self, runner, *options):
        plan = self.plan()
        results = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"], *results, *options], run=runner)
        return code, out, err

    def sheets(self, out):
        workbook = load_workbook(out.splitlines()[0])
        info = {row[0]: row[1] for row in workbook["Run Info"].iter_rows(min_row=2, values_only=True)}
        scores = {row[0]: row for row in workbook["Scores"].iter_rows(min_row=2, values_only=True)}
        return info, scores

    def test_build_without_options_never_starts_ocr_and_shows_both_not_run(self):
        runner = Runner()
        code, out, err = self.build(runner)
        self.assertEqual((0, ""), (code, err))
        self.assertEqual([], runner.ocr_calls())
        info, scores = self.sheets(out)
        self.assertEqual(("not run", "not run"), (info["clean-code-review"], info["open-code-review"]))

    def test_build_with_both_sources_adds_evidence_and_run_info_ran(self):
        runner = Runner(ProcessResult(0, json.dumps(OCR_OUTPUT), ""))
        findings = os.path.join(self.cwd, "report.txt")
        make_files(self.cwd, {"report.txt": REPORT})
        code, out, err = self.build(runner, "--findings", findings, "--ocr")
        self.assertEqual((0, ""), (code, err))
        self.assertEqual([(list(OCR_COMMAND), self.project)], runner.ocr_calls())
        info, scores = self.sheets(out)
        self.assertEqual(("ran", "ran"), (info["clean-code-review"], info["open-code-review"]))
        self.assertIn("clean-code-review solid-05", scores["solid-05"][EVIDENCE_COLUMN])
        self.assertIn("app/main.py:1", scores["solid-05"][EVIDENCE_COLUMN])
        self.assertIn("open-code-review security", scores["clean-code-01"][EVIDENCE_COLUMN])

    def test_failing_ocr_and_unreadable_findings_add_notes_and_the_run_completes(self):
        runner = Runner(ProcessResult(1, "", "no provider configured\n"))
        code, out, err = self.build(runner, "--findings", os.path.join(self.cwd, "absent.txt"), "--ocr")
        self.assertEqual(0, code)
        self.assertIn("quality-score: note: open-code-review: did not run: exit code 1: no provider configured", err)
        self.assertIn("quality-score: note: clean-code-review: cannot read the findings file", err)
        info, _ = self.sheets(out)
        self.assertEqual(("not run", "not run"), (info["clean-code-review"], info["open-code-review"]))
        self.assertEqual("overall score: 4.0", out.splitlines()[1])

    def test_ocr_switch_with_ocr_not_installed_is_quiet_and_not_run(self):
        runner = Runner()
        code, out, err = self.build(runner, "--ocr")
        self.assertEqual((0, ""), (code, err))
        info, _ = self.sheets(out)
        self.assertEqual("not run", info["open-code-review"])


if __name__ == "__main__":
    unittest.main()
