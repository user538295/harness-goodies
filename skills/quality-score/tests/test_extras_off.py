"""The run option `--no-extras` (S21): the extra items are not judged, not measured, not scored and not counted in "scored X of Y"."""
import os
import unittest

from openpyxl import load_workbook

from scoring import rubric as rubric_module
from scoring.aggregate import build_rows, scored_text, summarize
from scoring.arguments import ArgumentError, parse
from scoring.rubric import Anchors, Area, Rubric, RubricItem
from scoring.validator import MergeResult
from scoring.workdir import load as load_plan
from tests.support import RUBRIC_PATH
from tests.test_aggregate import judged
from tests.test_cli import CliCase

ANCHORS = Anchors("Bad.", "Fine.", "Best.")
ID_COLUMN, EXTRA_COLUMN = 0, 3


def item(item_id, area, extra):
    return RubricItem(item_id, area, "judged", extra, "always", ANCHORS, None)


def sample():
    return Rubric("1", (Area("a", "a"), Area("b", "b")),
                  (item("a-1", "a", False), item("a-2", "a", True), item("b-1", "b", True)),
                  {"cleanCodeReview": {"x-1": "a-1", "x-2": "a-2", "x-*": "b-1"}})


class WithoutExtrasTest(unittest.TestCase):
    def test_without_extras_keeps_core_items_areas_and_their_evidence_rules(self):
        core = sample().without_extras()
        self.assertEqual(("a-1",), tuple(each.id for each in core.items))
        self.assertEqual(("a", "b"), tuple(area.id for area in core.areas))
        self.assertEqual({"cleanCodeReview": {"x-1": "a-1"}}, core.evidence_rules)

    def test_without_extras_on_the_shipped_rubric_leaves_exactly_the_core_items(self):
        shipped = rubric_module.load(RUBRIC_PATH)
        core = shipped.without_extras()
        self.assertEqual([each.id for each in shipped.items if not each.extra], [each.id for each in core.items])
        self.assertTrue(any(each.extra for each in shipped.items))
        known = {each.id for each in core.items}
        self.assertTrue(all(target in known for rules in core.evidence_rules.values() for target in rules.values()))


class ExtrasOffTotalsTest(unittest.TestCase):
    def test_extras_off_excluded_from_totals(self):
        scores = [judged("a-1", 4), judged("a-2", 2), judged("b-1", 5)]
        with_extras = sample()
        on = summarize(with_extras, build_rows(with_extras, MergeResult(tuple(scores), ()), (), ()))
        core = sample().without_extras()
        off = summarize(core, build_rows(core, MergeResult(tuple(scores), ()), (), ()))
        self.assertEqual("scored 3 of 3", scored_text(on))
        self.assertEqual("scored 1 of 1", scored_text(off))
        self.assertEqual(4.0, off.overall)  # the extras' 2 and 5 feed no average
        self.assertEqual((None, 0, 0), (off.areas[1].average, off.areas[1].scored, off.areas[1].total))


class ArgumentsTest(unittest.TestCase):
    def test_plan_takes_no_extras_before_or_after_the_path(self):
        for argv in (["plan", "--no-extras"], ["plan", "--no-extras", "/p"], ["plan", "/p", "--no-extras"]):
            self.assertTrue(parse(argv).no_extras, argv)
        self.assertEqual("/p", parse(["plan", "/p", "--no-extras"]).path)
        self.assertEqual(".", parse(["plan", "--no-extras"]).path)
        self.assertFalse(parse(["plan", "/p"]).no_extras)

    def test_no_extras_belongs_to_plan_only(self):
        for argv in (["detect", "--no-extras"], ["build", "--work-dir", "w", "r.json", "--no-extras"],
                     ["validate", "--work-dir", "w", "r.json", "--no-extras"], ["plan", "--online"], ["plan", "a", "b"]):
            with self.assertRaises(ArgumentError, msg=argv):
                parse(argv)


class ExtrasOffRunTest(CliCase):
    def run_pipeline(self, *options):
        plan = self.plan(["plan", *options])
        results = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"], *results], self.cwd)
        self.assertEqual((0, ""), (code, err))
        workbook = load_workbook(out.splitlines()[0], data_only=True)
        return plan, workbook

    def scored_text(self, workbook):
        return next(cell.value for row in workbook["Summary"].iter_rows() for cell in row
                    if isinstance(cell.value, str) and cell.value.startswith("scored "))

    def test_extras_off_plan_records_the_choice_and_prompts_name_no_extra_item(self):
        shipped = rubric_module.load(RUBRIC_PATH)
        extra_ids = [each.id for each in shipped.items if each.extra]
        plan = self.plan(["plan", "--no-extras"])
        self.assertFalse(load_plan(plan["workDir"]).extras)
        for part in plan["slices"]:
            with open(part["promptFile"], encoding="utf-8") as handle:
                prompt = handle.read()
            self.assertEqual([], [item_id for item_id in extra_ids if "\n%s (area:" % item_id in prompt])
            self.assertIn("\nsolid-01 (area:", prompt)

    def test_extras_off_workbook_totals_exclude_extras(self):
        shipped = rubric_module.load(RUBRIC_PATH)
        everywhere = [each for each in shipped.items if each.applies_to == "always"]
        core_total = len([each for each in everywhere if not each.extra])
        self.assertLess(core_total, len(everywhere))
        _, off = self.run_pipeline("--no-extras")
        self.assertEqual("scored %d of %d" % (core_total, core_total), self.scored_text(off))
        rows = list(off["Scores"].iter_rows(min_row=2, values_only=True))
        self.assertEqual({"no"}, {row[EXTRA_COLUMN] for row in rows})
        self.assertEqual({each.id for each in shipped.items if not each.extra}, {row[ID_COLUMN] for row in rows})
        rubric_sheet_ids = {row[ID_COLUMN] for row in off["Rubric"].iter_rows(min_row=2, values_only=True)}
        self.assertEqual({row[ID_COLUMN] for row in rows}, rubric_sheet_ids)
        _, on = self.run_pipeline()
        self.assertEqual("scored %d of %d" % (len(everywhere), len(everywhere)), self.scored_text(on))

    def test_run_info_says_whether_the_extra_items_were_scored(self):
        """Two workbooks of one project differ by the extras: Run Info must say which one a workbook is."""
        facts = lambda workbook: {row[0]: row[1] for row in workbook["Run Info"].iter_rows(min_row=2, values_only=True)}
        self.assertEqual("switched off", facts(self.run_pipeline("--no-extras")[1])["Extra items"])
        self.assertEqual("scored", facts(self.run_pipeline()[1])["Extra items"])


if __name__ == "__main__":
    unittest.main()
