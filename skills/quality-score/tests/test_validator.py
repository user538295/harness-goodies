"""Evidence validation and merge of judged results (contract C5)."""
import json
import os
import tempfile
import unittest

from scoring.errors import JudgmentError
from scoring.judge_prompts import Slice, SlicePlan, plan_slices
from scoring.validator import (EvidenceRef, JudgedScore, JudgmentMerger, SliceResult, UNSCORED_RATIONALE, find_shortfalls,
                               parse_slice_result, validate)

ANCHOR = "Fine."


def judged(item_id="solid-01", score=3, evidence=(("a.py", 1),), not_applicable=False, anchor=ANCHOR, rationale="because"):
    return JudgedScore(item_id, score, not_applicable, anchor, tuple(EvidenceRef(f, n) for f, n in evidence), rationale)


def slice_of(scores, assigned=("a.py",), read=("a.py",), slice_id="slice-1"):
    return SliceResult(slice_id, tuple(scores), tuple(assigned), tuple(read))


def answer(item_id="i1", **overrides):
    score = {"itemId": item_id, "score": 4, "notApplicable": False, "matchedAnchor": ANCHOR,
             "evidence": [{"file": "a.py", "line": 1}], "rationale": "r"}
    score.update(overrides)
    return score


def answer_text(*scores, slice_id="s"):
    return json.dumps({"sliceId": slice_id, "assignedFiles": ["a.py"], "filesRead": ["a.py"], "scores": list(scores)})


class ProjectTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = os.path.join(folder.name, "project")
        os.makedirs(os.path.join(self.root, "src"))
        with open(os.path.join(self.root, "a.py"), "w", encoding="utf-8") as handle:
            handle.write("one\ntwo\nthree\n")
        with open(os.path.join(self.root, "src", "b.py"), "w", encoding="utf-8") as handle:
            handle.write("x = 1")
        with open(os.path.join(folder.name, "outside.py"), "w", encoding="utf-8") as handle:
            handle.write("secret\n")
        self.outside = os.path.join(folder.name, "outside.py")


class ValidateTest(ProjectTestCase):
    def merger(self):
        return JudgmentMerger(self.root, plan_slices(self.root))

    def test_validate_accepts_real_file_and_line(self):
        result = slice_of([judged(evidence=(("a.py", 3), ("src/b.py", 1)))])
        self.assertEqual(validate(self.root, result), [])
        merged = self.merger().merge([result])
        self.assertEqual(merged.scores[0].matchedAnchor, ANCHOR)
        self.assertEqual(merged.scores[0].score, 3)

    def test_validate_rejects_missing_file_out_of_range_line_and_no_evidence(self):
        cases = {
            "missing-file": judged("missing-file", evidence=(("nope.py", 1),)),
            "past-end": judged("past-end", evidence=(("a.py", 4),)),
            "line-zero": judged("line-zero", evidence=(("a.py", 0),)),
            "no-evidence": judged("no-evidence", evidence=()),
            "score-six": judged("score-six", score=6),
            "score-none": judged("score-none", score=None),
            "dotdot": judged("dotdot", evidence=(("../outside.py", 1),)),
            "absolute": judged("absolute", evidence=((self.outside, 1),)),
            "no-anchor": judged("no-anchor", anchor=None),
            "blank-anchor": judged("blank-anchor", anchor="  "),
            "na-with-score": judged("na-with-score", not_applicable=True),
            "nul-path": judged("nul-path", evidence=(("a\0.py", 1),)),
        }
        link = os.path.join(self.root, "link.py")
        os.symlink(self.outside, link)
        cases["link"] = judged("link", evidence=(("link.py", 1),))
        unreadable = os.path.join(self.root, "locked.py")
        with open(unreadable, "w", encoding="utf-8") as handle:
            handle.write("x\n")
        os.chmod(unreadable, 0)
        self.addCleanup(os.chmod, unreadable, 0o600)
        cases["locked"] = judged("locked", evidence=(("locked.py", 1),))
        ok = judged("fine")
        not_applicable = judged("na", score=None, evidence=(), not_applicable=True)
        rejections = validate(self.root, slice_of([*cases.values(), ok, not_applicable]))
        wanted = set(cases) - ({"locked"} if os.geteuid() == 0 else set())
        self.assertEqual({r.itemId for r in rejections}, wanted)
        self.assertTrue(all(r.reason and "\n" not in r.reason for r in rejections))


class MergeTest(ProjectTestCase):
    def merger(self, *slices):
        plan = SlicePlan(tuple(Slice(i, tuple(f), 1) for i, f in slices))
        return JudgmentMerger(self.root, plan)

    def one_slice_merger(self):
        return self.merger(("slice-1", ["a.py"]), ("slice-2", ["a.py"]))

    def test_merge_unscored_after_rescore(self):
        first = slice_of([judged("bad", evidence=()), judged("good")])
        again = slice_of([judged("bad", evidence=(("nope.py", 9),))])
        merged = self.one_slice_merger().merge([first, again])
        rows = {row.itemId: row for row in merged.scores}
        self.assertEqual(len(merged.scores), 2)
        self.assertIsNone(rows["bad"].score)
        self.assertFalse(rows["bad"].notApplicable)
        self.assertEqual(rows["bad"].rationale, UNSCORED_RATIONALE)
        self.assertEqual(rows["good"].score, 3)

    def test_merge_rescore_omitting_rejected_item_leaves_it_unscored(self):
        first = slice_of([judged("bad", evidence=())])
        merged = self.one_slice_merger().merge([first, slice_of([judged("other")])])
        rows = {row.itemId: row for row in merged.scores}
        self.assertIsNone(rows["bad"].score)
        self.assertEqual(rows["bad"].rationale, UNSCORED_RATIONALE)

    def test_merge_rescore_replaces_invalid_first_answer(self):
        first = slice_of([judged("x", evidence=())])
        again = slice_of([judged("x", score=5)])
        self.assertEqual(self.one_slice_merger().merge([first, again]).scores[0].score, 5)

    def test_merge_combines_slices_without_overwriting(self):
        low = slice_of([judged("x", score=2, anchor="low", evidence=(("a.py", 1),), rationale="r1")], slice_id="slice-1")
        high = slice_of([judged("x", score=5, anchor="high", evidence=(("a.py", 1), ("a.py", 2)), rationale="r2")], slice_id="slice-2")
        merged = self.one_slice_merger().merge([high, low])
        row = merged.scores[0]
        self.assertEqual(len(merged.scores), 1)
        self.assertEqual(row.score, 4)  # mean 3.5 rounds half up
        self.assertEqual(row.matchedAnchor, "high")
        self.assertEqual(row.evidence, (EvidenceRef("a.py", 1), EvidenceRef("a.py", 2)))
        self.assertEqual(row.rationale, "r1 | r2")

    def test_merge_anchor_tie_goes_to_lowest_slice_and_ignores_invalid_slice(self):
        first = slice_of([judged("x", score=2, anchor="first")], slice_id="slice-1")
        second = slice_of([judged("x", score=4, anchor="second")], slice_id="slice-2")
        bad = slice_of([judged("x", score=5, evidence=())], slice_id="slice-3")
        merger = self.merger(("slice-1", ["a.py"]), ("slice-2", ["a.py"]), ("slice-3", ["a.py"]))
        row = merger.merge([second, first, bad]).scores[0]
        self.assertEqual((row.score, row.matchedAnchor), (3, "first"))

    def test_merge_not_applicable_only_when_every_slice_says_so(self):
        na = lambda slice_id: slice_of([judged("x", score=None, evidence=(), not_applicable=True, anchor=None)], slice_id=slice_id)
        merger = self.one_slice_merger()
        both = merger.merge([na("slice-1"), na("slice-2")]).scores[0]
        self.assertTrue(both.notApplicable)
        self.assertIsNone(both.score)
        mixed = merger.merge([na("slice-1"), slice_of([judged("x", score=4)], slice_id="slice-2")]).scores[0]
        self.assertFalse(mixed.notApplicable)
        self.assertEqual(mixed.score, 4)

    def test_merge_reports_slice_shortfall_and_failed_slice(self):
        with open(os.path.join(self.root, "c.py"), "w", encoding="utf-8") as handle:
            handle.write("c = 1\n")
        plan = plan_slices(self.root, token_budget=1)
        self.assertGreaterEqual(len(plan.slices), 3)
        first, second = plan.slices[0], plan.slices[1]
        short = SliceResult(first.id, (judged("one"),), first.files + ("extra.py",), ())  # lies about assigned files
        third = plan.slices[2]
        parsed = parse_slice_result(json.dumps({"sliceId": third.id, "assignedFiles": list(third.files), "filesRead": list(third.files),
                                                "scores": [answer("two", evidence=[{"file": third.files[0], "line": 1}])]}))
        merged = JudgmentMerger(self.root, plan).merge([short, parsed])
        self.assertEqual([(s.sliceId, s.unreadFiles) for s in merged.shortfalls],
                         [(first.id, first.files), (second.id, second.files)])
        self.assertEqual({row.itemId for row in merged.scores}, {"one", "two"})
        with self.assertRaises(JudgmentError):
            parse_slice_result("{not json")  # a slice with bad JSON never yields a result

    def test_shortfalls_count_a_file_read_in_any_result_of_the_slice(self):
        plan = SlicePlan((Slice("slice-1", ("a.py", "b.py", "c.py"), 1), Slice("slice-2", ("d.py",), 1)))
        first = slice_of([], assigned=("a.py", "b.py", "c.py"), read=("a.py",))
        again = slice_of([], assigned=("b.py",), read=("b.py",))
        self.assertEqual([("slice-1", ("b.py", "c.py")), ("slice-2", ("d.py",))],
                         [(s.sliceId, s.unreadFiles) for s in find_shortfalls(plan, [first], self.root)])
        self.assertEqual([("slice-1", ("c.py",)), ("slice-2", ("d.py",))],
                         [(s.sliceId, s.unreadFiles) for s in find_shortfalls(plan, [first, again], self.root)])

    def test_shortfalls_accept_absolute_and_dot_slash_paths_of_the_files_read(self):
        """The prompt says to read `<project root>/<file>`, so an agent may list what it read that way."""
        plan = SlicePlan((Slice("slice-1", ("a.py", "sub/b.py", "c.py"), 1),))
        read = (os.path.join(self.root, "a.py"), "./sub/b.py", "/elsewhere/c.py")
        found = find_shortfalls(plan, [slice_of([], assigned=("a.py",), read=read)], self.root)
        self.assertEqual([("slice-1", ("c.py",))], [(s.sliceId, s.unreadFiles) for s in found])

    def test_validate_against_real_tree_on_disk(self):
        result = parse_slice_result(answer_text(answer("i1", evidence=[{"file": "src/b.py", "line": 1}]),
                                                answer("i2", matchedAnchor=None, evidence=[{"file": "src/b.py", "line": 2}])))
        self.assertEqual([r.itemId for r in validate(self.root, result)], ["i2"])

    def test_parse_rejects_malformed_with_one_line_error(self):
        missing_rationale = answer()
        del missing_rationale["rationale"]
        bad_ids = [answer("a\nb", score="x"), answer("a\nb", notApplicable="yes")]
        texts = ["not json", "[]", json.dumps({"sliceId": "s"}), "[" * 100000 + "]" * 100000,
                 json.dumps({"sliceId": "s", "assignedFiles": [], "filesRead": [], "scores": [{"itemId": "x"}]}),
                 answer_text(missing_rationale), *(answer_text(bad) for bad in bad_ids)]
        for text in texts:
            with self.assertRaises(JudgmentError) as caught:
                parse_slice_result(text)
            self.assertNotIn("\n", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
