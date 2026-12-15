"""Row building and aggregation of scores (contract C6)."""
import unittest

from scoring.aggregate import (MeasuredResult, NOT_APPLICABLE_RATIONALE, build_rows, scored_text, summarize)
from scoring.rubric import Anchors, Area, Rubric, RubricItem
from scoring.validator import EvidenceRef, JudgedScore, MergeResult, UNSCORED_RATIONALE

ANCHORS = Anchors("Bad.", "Fine.", "Best.")


def item(item_id, area, kind="judged"):
    return RubricItem(item_id, area, kind, False, "always", ANCHORS, None)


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


if __name__ == "__main__":
    unittest.main()
