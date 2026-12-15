"""Row building and aggregation of scores (contract C6)."""
import unittest

from scoring.aggregate import (MeasuredResult, NOT_APPLICABLE_RATIONALE, build_rows, item_facts, scored_text, summarize)
from scoring.detector import Layers
from scoring.rubric import Anchors, Area, Rubric, RubricItem, load, not_applicable_ids
from scoring.validator import EvidenceRef, JudgedScore, MergeResult, UNSCORED_RATIONALE
from tests.support import RUBRIC_PATH

ANCHORS = Anchors("Bad.", "Fine.", "Best.")


def item(item_id, area, kind="judged", applies_to="always"):
    return RubricItem(item_id, area, kind, False, applies_to, ANCHORS, None)


def judged(item_id, score, anchor="Fine."):
    return JudgedScore(item_id, score, False, anchor if score else None, (EvidenceRef("a.py", 1),) if score else (), "why")


def rubric(*items):
    areas = tuple(dict.fromkeys(i.area for i in items))
    return Rubric("1", tuple(Area(a, a) for a in areas), tuple(items))


def rows_of(rb, scores=(), measured=(), not_applicable=()):
    return build_rows(rb, MergeResult(tuple(scores), ()), measured, not_applicable)


class AggregateTest(unittest.TestCase):
    def test_area_average_ignores_unscored_rows(self):
        rb = rubric(item("a-1", "a"), item("a-2", "a"), item("a-3", "a"), item("a-4", "a"))
        rows = rows_of(rb, [judged("a-1", 5), judged("a-2", 3)], not_applicable={"a-3"})
        statuses = {row.itemId: row.status for row in rows}
        self.assertEqual({"a-1": "scored", "a-2": "scored", "a-3": "notApplicable", "a-4": "unscored"}, statuses)
        unscored = next(row for row in rows if row.itemId == "a-4")
        self.assertIsNone(unscored.score)
        self.assertEqual(UNSCORED_RATIONALE, unscored.rationale)
        area = summarize(rb, rows).areas[0]
        self.assertEqual(4.0, area.average)
        self.assertEqual((2, 3), (area.scored, area.total))

    def test_item_facts_count_scored_not_applicable_and_unscored_rows(self):
        """The overall score leaves not-applicable and unscored items out, so a reader needs their number to judge how much it rests on."""
        rb = rubric(item("a-1", "a"), item("a-2", "a"), item("a-3", "a"), item("a-4", "a"))
        rows = rows_of(rb, [judged("a-1", 5), judged("a-2", 3)], not_applicable={"a-3"})
        self.assertEqual((("Items scored", 2), ("Items not applicable", 1), ("Items unscored", 1)), item_facts(rows))

    def test_overall_is_mean_of_area_averages(self):
        rb = rubric(item("a-1", "a"), item("a-2", "a"), item("a-3", "a"), item("a-4", "a"), item("b-1", "b"), item("c-1", "c"))
        scores = [judged("a-1", 5), judged("a-2", 5), judged("a-3", 5), judged("a-4", 5), judged("b-1", 1)]
        summary = summarize(rb, rows_of(rb, scores))
        self.assertEqual(3.0, summary.overall)  # (5 + 1) / 2; area c has no scored row and is left out
        self.assertIsNone(summary.areas[2].average)
        self.assertIsNone(summarize(rb, rows_of(rb)).overall)

    def test_unscored_measured_item_is_typed_judged_tool_unavailable(self):
        rb = rubric(item("a-1", "a", "measured"))
        row = rows_of(rb)[0]
        self.assertEqual(("unscored", "judgedToolUnavailable", None), (row.status, row.type, row.score))
        self.assertEqual(UNSCORED_RATIONALE, row.rationale)

    def test_scored_of_total_counts_unscored_as_not_scored(self):
        rb = rubric(item("a-1", "a"), item("a-2", "a", "measured"), item("b-1", "b"), item("b-2", "b"))
        measured = [MeasuredResult("a-2", 4, "coverage 80", "80 percent")]
        rows = rows_of(rb, [judged("a-1", 2)], measured, not_applicable={"b-1"})
        summary = summarize(rb, rows)
        self.assertEqual((2, 3), (summary.scoredItems, summary.totalItems))
        self.assertEqual("scored 2 of 3", scored_text(summary))
        self.assertEqual("measured", rows[1].type)
        self.assertEqual(NOT_APPLICABLE_RATIONALE, rows[2].rationale)

    def test_measured_item_without_tool_result_uses_judged_score(self):
        rb = rubric(item("m-1", "m", "measured"))
        row = rows_of(rb, [judged("m-1", 3)])[0]
        self.assertEqual(("judgedToolUnavailable", 3, "a.py:1"), (row.type, row.score, row.evidence))

    def test_library_profile_marks_ui_database_api_items_not_applicable(self):
        shipped = load(RUBRIC_PATH)
        library = Layers(ui=False, database=False, api=False, tests=True, personal_data=False)
        skipped = set(not_applicable_ids(shipped, library))
        expected = {i.id for i in shipped.items if i.applies_to != "always" and i.area not in ("test-coverage", "test-quality")}
        self.assertEqual(expected, skipped)
        self.assertTrue({"ui-01", "database-01", "api-01", "database-02"} <= skipped)
        full = Layers(ui=True, database=True, api=True, tests=True, personal_data=True)
        self.assertEqual((), not_applicable_ids(shipped, full))
        only_api = Layers(ui=False, database=False, api=True, tests=False, personal_data=False)
        self.assertNotIn("api-01", not_applicable_ids(shipped, only_api))

    def test_all_not_applicable_area_is_left_out_of_overall(self):
        rb = rubric(item("a-1", "a"), item("u-1", "u", applies_to="ui"), item("u-2", "u", applies_to="ui"))
        rows = rows_of(rb, [judged("a-1", 4)], not_applicable={"u-1", "u-2"})
        summary = summarize(rb, rows)
        self.assertEqual((None, 0, 0), (summary.areas[1].average, summary.areas[1].scored, summary.areas[1].total))
        self.assertEqual(4.0, summary.overall)
        self.assertEqual((1, 1), (summary.scoredItems, summary.totalItems))
        everything = summarize(rb, rows_of(rb, not_applicable={"a-1", "u-1", "u-2"}))
        self.assertEqual((None, 0, 0), (everything.overall, everything.scoredItems, everything.totalItems))

    def test_a_judge_cannot_drop_an_item_that_applies_to_every_project(self):
        """notApplicable is a correction of the layer detection (a UI item on a project the detector took for one with a UI), not a way out of
        a hard item; an item every project is scored on that no judge scored is unscored, which Run Info and a note then show."""
        rb = rubric(item("a-1", "a"), item("u-1", "a", applies_to="ui"))
        elsewhere = JudgedScore("a-1", None, True, None, (), "the files are in another slice")
        no_ui = JudgedScore("u-1", None, True, None, (), "no user interface")
        rows = {row.itemId: row for row in rows_of(rb, [elsewhere, no_ui])}
        self.assertEqual(("unscored", UNSCORED_RATIONALE), (rows["a-1"].status, rows["a-1"].rationale))
        self.assertEqual("notApplicable", rows["u-1"].status)

    def test_test_items_are_never_not_applicable(self):
        rb = rubric(item("coverage-01", "test-coverage", "measured"), item("test-quality-01", "test-quality"), item("a-1", "a"))
        notes = JudgedScore("test-quality-01", None, True, None, (), "no tests")
        rows = rows_of(rb, [notes, judged("a-1", 3)], not_applicable={"coverage-01", "test-quality-01"})
        self.assertEqual({"coverage-01": "unscored", "test-quality-01": "unscored", "a-1": "scored"}, {r.itemId: r.status for r in rows})
        no_tests = Layers(ui=False, database=False, api=False, tests=False, personal_data=False)
        self.assertEqual((), not_applicable_ids(rb, no_tests))
        low = rows_of(rb, [judged("test-quality-01", 1)], not_applicable={"test-quality-01"})
        self.assertEqual(("scored", 1), (low[1].status, low[1].score))


if __name__ == "__main__":
    unittest.main()
