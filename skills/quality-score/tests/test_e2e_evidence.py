"""End to end with the optional evidence sources: the real entry script as a child process on a fixture project, a saved clean-code-review
report passed with `--findings`, and an `ocr` stub on PATH reached with `--ocr`. The same pipeline without any source shows both as "not run".
That the real skills produce these inputs is covered by the manual test of the plan."""
import json
import os
import stat
import subprocess
import sys
import unittest

from openpyxl import load_workbook

from scoring.evidence import OCR_COMMAND
from scoring.xlsx_writer import SCORES_HEADER
from tests.support import make_files
from tests.test_cli import ENTRY, report_beside, tree_hash
from tests.test_e2e import SCORE_LINE, PipelineCase, write_canned_results

EVIDENCE_COLUMN = SCORES_HEADER.index("Evidence")
CCR_LABEL, OCR_LABEL = "clean-code-review", "open-code-review"
RAN, NOT_RUN = "ran", "not run"
REPORT_NAME = "clean-code-review.txt"
REPORT = "\n".join(("# Code review", "[solid-05] · Major · Dependency Inversion Principle | app/main.py:1 | Depend on an interface",
                    "all other lines are ignored")) + "\n"
OCR_OUTPUT = {"status": "success", "comments": [{"path": "app/util.py", "content": "Do not eval input.", "start_line": 1, "end_line": 1,
                                                 "category": "security", "severity": "critical"}]}
SOLID_ITEM, OCR_ITEM = "solid-05", "security-01"
STUB_NAME = "ocr"
STUB = """#!/bin/sh
[ "$*" = "{args}" ] || exit 2
{body}
"""
STUB_OUTPUT = "cat <<'EOF'\n%s\nEOF" % json.dumps(OCR_OUTPUT)
STUB_FAILURE = "echo 'no provider configured' >&2\nexit 1"
NOTE_PREFIX = "quality-score: note: "


def run_with_path(arguments, cwd, bin_dir):
    """The entry script with `bin_dir` first on PATH; returns (exit code, stdout, stderr)."""
    env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"])
    done = subprocess.run([sys.executable, ENTRY] + arguments, cwd=cwd, capture_output=True, text=True, check=False, env=env)
    return done.returncode, done.stdout, done.stderr


class EvidenceSourcesTest(PipelineCase):
    def setUp(self):
        super().setUp()
        self.bin = os.path.join(self.root, "bin")
        os.makedirs(self.bin)
        self.report = os.path.join(self.root, REPORT_NAME)
        make_files(self.root, {REPORT_NAME: REPORT})

    def install_ocr_stub(self, body):
        path = os.path.join(self.bin, STUB_NAME)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(STUB.format(args=" ".join(OCR_COMMAND[1:]), body=body))
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def build(self, *options):
        """plan, then build with `options`, from inside the project; returns the Run Info facts, the Scores rows, stdout and stderr."""
        code, out, err = run_with_path(["plan"], self.project, self.bin)
        self.assertEqual((0, ""), (code, err))
        plan = json.loads(out)
        results = write_canned_results(plan, self.answers)
        code, out, err = run_with_path(["build", "--work-dir", plan["workDir"]] + results + list(options), self.project, self.bin)
        self.assertEqual(0, code, err)
        workbook = load_workbook(out.splitlines()[0])
        info = {row[0]: row[1] for row in workbook["Run Info"].iter_rows(min_row=2, values_only=True)}
        scores = {row[0]: row for row in workbook["Scores"].iter_rows(min_row=2, values_only=True)}
        return info, scores, out, err

    def test_with_and_without_sources_run_info_shows_ran_or_not_run(self):
        self.install_ocr_stub(STUB_OUTPUT)
        info, scores, out, err = self.build("--findings", self.report, "--ocr")
        self.assertEqual("", err)
        self.assertEqual((RAN, RAN), (info[CCR_LABEL], info[OCR_LABEL]))
        solid_evidence = scores[SOLID_ITEM][EVIDENCE_COLUMN]
        self.assertIn("app/main.py:1 (clean-code-review solid-05: Dependency Inversion Principle: Depend on an interface)", solid_evidence)
        self.assertIn("app/util.py:1 (open-code-review security: Do not eval input.)", scores[OCR_ITEM][EVIDENCE_COLUMN])
        self.assertEqual(SCORE_LINE, out.splitlines()[1])

        bare_info, bare_scores, bare_out, bare_err = self.build()
        self.assertEqual("", bare_err)
        self.assertEqual((NOT_RUN, NOT_RUN), (bare_info[CCR_LABEL], bare_info[OCR_LABEL]))
        self.assertNotIn(CCR_LABEL, bare_scores[SOLID_ITEM][EVIDENCE_COLUMN])
        self.assertNotIn(OCR_LABEL, bare_scores[OCR_ITEM][EVIDENCE_COLUMN])
        self.assertEqual(SCORE_LINE, bare_out.splitlines()[1])

    def test_failing_ocr_stub_adds_a_note_and_the_run_completes(self):
        self.install_ocr_stub(STUB_FAILURE)
        info, scores, out, err = self.build("--findings", self.report, "--ocr")
        self.assertIn(NOTE_PREFIX + "open-code-review: did not run: exit code 1: no provider configured", err)
        self.assertEqual((RAN, NOT_RUN), (info[CCR_LABEL], info[OCR_LABEL]))
        self.assertNotIn(OCR_LABEL, scores[OCR_ITEM][EVIDENCE_COLUMN])
        self.assertEqual(SCORE_LINE, out.splitlines()[1])

    def test_sources_never_change_the_project_files(self):
        self.install_ocr_stub(STUB_OUTPUT)
        workbook = self.build("--findings", self.report, "--ocr")[2].splitlines()[0]
        self.assertEqual(self.before, tree_hash(self.project, skip=(workbook, report_beside(workbook))))


if __name__ == "__main__":
    unittest.main()
