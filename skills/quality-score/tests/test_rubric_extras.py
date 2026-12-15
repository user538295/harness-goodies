"""The rubric content of extras 1-7 (BE-19): security hygiene, dependency health, error handling and resilience, observability,
performance and scalability, documentation and onboarding, and build, CI/CD and reproducibility. Every item is tagged extra, applies to
every project, and the two lookup parts (known-vulnerable and outdated dependencies) are measured so that an offline run falls back
to judged."""
import re
import tempfile
import unittest

from scoring.adapters import measuring_adapters
from scoring.adapters.base import measure_items, score_for
from scoring.adapters.dependency_audit import DependencyAuditAdapter, OutdatedDependencyAdapter
from scoring.aggregate import TYPE_JUDGED_TOOL_UNAVAILABLE, build_rows
from scoring.environment import Environment
from scoring.judge_prompts import build_prompt, judged_items, plan_slices
from scoring.rubric import ALWAYS, JUDGED, MEASURED, load
from scoring.validator import EvidenceRef, JudgedScore, MergeResult
from tests.support import RUBRIC_PATH, make_files
from tests.test_rubric_code_areas import NO_LAYERS

# Item ids are permanent: extend these lists when adding items, never rename or drop one.
EXTRA_IDS = {
    "security": ["security-01", "security-02"],
    "dependencies": ["dependencies-01", "dependencies-02"],
    "error-handling": ["error-handling-01", "error-handling-02"],
    "observability": ["observability-01", "observability-02"],
    "performance": ["performance-01", "performance-02"],
    "documentation": ["documentation-01", "documentation-02"],
    "build": ["build-01", "build-02"],
}
LOOKUP_TOOLS = {"security-02": "dependency-audit", "dependencies-01": "dependency-outdated"}  # vulnerabilities; outdated packages
LOOKUP_ITEMS = tuple(LOOKUP_TOOLS)
MIN_ANCHOR_WORDS = 6
ITEM_ID = re.compile(r"^(?P<topic>[a-z-]+)-\d\d$")


def not_installed(argv, cwd):
    raise AssertionError("an offline run started %s" % argv)


def extra_items(rubric):
    ids = {item_id for ids in EXTRA_IDS.values() for item_id in ids}
    return [item for item in rubric.items if item.id in ids]


class Extras1To7ContentTests(unittest.TestCase):
    def setUp(self):
        self.rubric = load(RUBRIC_PATH)
        self.items = extra_items(self.rubric)

    def test_extras1to7_every_item_tagged_extra_with_anchors(self):
        every_id = [item.id for item in self.rubric.items]
        self.assertEqual(len(every_id), len(set(every_id)))
        for topic, expected in EXTRA_IDS.items():
            with self.subTest(topic=topic):
                found = [item.id for item in self.rubric.items if ITEM_ID.match(item.id) and ITEM_ID.match(item.id).group("topic") == topic]
                self.assertEqual(expected, found)
        self.assertEqual(sum(len(ids) for ids in EXTRA_IDS.values()), len(self.items))
        areas = {area.id for area in self.rubric.areas}
        for item in self.items:
            with self.subTest(item=item.id):
                self.assertTrue(item.extra)
                self.assertIn(item.area, areas)
                self.assertEqual(ALWAYS, item.applies_to)
                sentences = (item.anchors.one, item.anchors.three, item.anchors.five)
                self.assertEqual(3, len(set(sentences)))
                for sentence in sentences:
                    self.assertGreaterEqual(len(sentence.split()), MIN_ANCHOR_WORDS)
                    self.assertTrue(sentence.endswith("."))

    def test_extras1to7_only_lookup_items_are_measured_the_rest_are_judged(self):
        for item in self.items:
            with self.subTest(item=item.id):
                self.assertEqual(MEASURED if item.id in LOOKUP_ITEMS else JUDGED, item.type)

    def test_security_and_dependency_items_declare_lookup_needs(self):
        by_id = {item.id: item for item in self.items}
        adapter_tools = {adapter.tool_id: adapter for adapter in measuring_adapters(Environment(), online=True)}
        for item_id in LOOKUP_ITEMS:
            with self.subTest(item=item_id):
                spec = by_id[item_id].measured
                self.assertEqual(LOOKUP_TOOLS[item_id], spec.tool_id)
                self.assertFalse(spec.higher_is_better)
                self.assertEqual(4, len(spec.thresholds))
                self.assertIn(spec.tool_id, adapter_tools)
                self.assertTrue(adapter_tools[spec.tool_id].requires_network())

    def test_lookup_items_fall_back_to_judged_tool_unavailable_offline(self):
        adapters = tuple(adapter(lambda name: "/bin/" + name, not_installed, online=False)
                         for adapter in (DependencyAuditAdapter, OutdatedDependencyAdapter))
        outcome = measure_items(self.rubric, adapters, "/nowhere", network_allowed=False)
        self.assertEqual((), outcome.results)
        scores = tuple(JudgedScore(item_id, 3, False, "Fine", (EvidenceRef("a.py", 1),), "ok") for item_id in LOOKUP_ITEMS)
        judged = MergeResult(scores, ())
        rows = {row.itemId: row for row in build_rows(self.rubric, judged, outcome.results, ())}
        for item_id in LOOKUP_ITEMS:
            self.assertEqual(TYPE_JUDGED_TOOL_UNAVAILABLE, rows[item_id].type)
            self.assertEqual(3, rows[item_id].score)

    def test_security_lookup_thresholds_score_the_anchor_bands(self):
        spec = {item.id: item for item in self.items}["security-02"].measured
        self.assertEqual([5, 4, 3, 2, 2, 1], [score_for(spec, count) for count in (0, 1, 2, 3, 5, 6)])

    def test_extras1to7_evidence_rules_point_at_extra_items(self):
        ids = {item.id for item in self.rubric.items}
        for source, rules in self.rubric.evidence_rules.items():
            for rule, item_id in rules.items():
                self.assertIn(item_id, ids, "%s %s" % (source, rule))
        clean_code = self.rubric.evidence_rules["cleanCodeReview"]
        expected = {"safety-13": "security-01", "safety-14": "security-01", "safety-15": "security-01", "safety-19": "security-01",
                    "safety-23": "security-01", "safety-03": "error-handling-01", "safety-10": "error-handling-01",
                    "safety-08": "error-handling-02", "safety-32": "error-handling-02", "safety-26": "observability-01",
                    "safety-06": "performance-01", "smells-25": "performance-01", "safety-27": "performance-02",
                    "arch-13": "performance-02", "safety-01": "performance-02"}
        for rule, item_id in expected.items():
            with self.subTest(rule=rule):
                self.assertEqual(item_id, clean_code[rule])
        self.assertEqual("security-01", self.rubric.evidence_rules["openCodeReview"]["security"])


class Extras1To7PromptTests(unittest.TestCase):
    def setUp(self):
        self.rubric = load(RUBRIC_PATH)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        make_files(self.root, {"a.py": "x = 1\n"})
        self.slice = plan_slices(self.root).slices[0]

    def test_extras1to7_prompts_build(self):
        area_names = {area.id: area.name for area in self.rubric.areas}
        prompt = build_prompt(self.rubric, NO_LAYERS, self.slice, self.root)
        for item in extra_items(self.rubric):
            with self.subTest(item=item.id):
                self.assertIn("%s (area: %s)" % (item.id, area_names[item.area]), prompt)
                for text in (item.anchors.one, item.anchors.three, item.anchors.five):
                    self.assertIn(text, prompt)

    def test_extras1to7_apply_to_a_project_with_no_ui_database_or_api(self):
        judged = {item.id for item in judged_items(self.rubric, NO_LAYERS)}
        self.assertTrue({item.id for item in extra_items(self.rubric)} <= judged)

    def test_measured_lookup_items_leave_the_prompt_when_a_tool_scored_them(self):
        prompt = build_prompt(self.rubric, NO_LAYERS, self.slice, self.root, LOOKUP_ITEMS)
        for item_id in LOOKUP_ITEMS:
            self.assertNotIn(item_id + " (area", prompt)
        self.assertIn("security-01 (area", prompt)


if __name__ == "__main__":
    unittest.main()
