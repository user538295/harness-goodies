"""Size advisor: advisory warning above the thresholds, silence below, size facts in Run Info, warn-then-complete through the CLI."""
import json
import os
from unittest import mock

from openpyxl import load_workbook

from scoring import run_info
from scoring.detector import Layers, ProjectProfile, Size
from tests.test_cli import CliCase

NO_LAYERS = Layers(False, False, False, False, False)


def profile(files, tokens, lines=10):
    return ProjectProfile("demo", None, (), NO_LAYERS, Size(files, lines, tokens))


class SizeAdvisorTests(CliCase):
    def test_warn_below_threshold_is_silent(self):
        self.assertIsNone(run_info.warn(profile(run_info.LARGE_PROJECT_FILES - 1, run_info.LARGE_PROJECT_TOKENS - 1)))

    def test_warn_above_threshold_is_advisory_and_never_blocks(self):
        for large in (profile(run_info.LARGE_PROJECT_FILES, 0), profile(1, run_info.LARGE_PROJECT_TOKENS)):
            warning = run_info.warn(large)
            self.assertFalse(warning.blocking)
            self.assertIn("%d files" % large.size.files, warning.message)
            self.assertIn("%d tokens" % large.size.estimated_tokens, warning.message)

    def test_size_facts_list_files_lines_and_tokens(self):
        self.assertEqual((("Project files", 3), ("Project lines", 7), ("Estimated tokens", 9)), run_info.size_facts(profile(3, 9, 7)))

    def test_large_fixture_warns_then_completes(self):
        with mock.patch.object(run_info, "LARGE_PROJECT_FILES", 2):
            code, out, err = self.invoke(["plan"], self.project)
            self.assertEqual(0, code)
            self.assertIn("quality-score: note: this project is large (3 files", err)
            plan = json.loads(out)
            results = self.write_results(plan, self.cwd)
            code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + results)
        self.assertEqual((0, ""), (code, err))
        info = {row[0]: row[1] for row in load_workbook(out.splitlines()[0])["Run Info"].iter_rows(min_row=2, values_only=True)}
        self.assertEqual(3, info["Project files"])
        self.assertTrue(os.path.isfile(out.splitlines()[0]))
