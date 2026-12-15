"""The rubric content of the six code-quality areas (BE-16): SOLID, Clean Code, architecture design, code structure,
readability and antipatterns and code smells."""
import tempfile
import unittest

from scoring.detector import Layers
from scoring.judge_prompts import build_prompt, judged_items, plan_slices
from scoring.rubric import MEASURED, load
from scoring.adapters.base import score_for
from tests.support import RUBRIC_PATH, make_files

CODE_AREAS = ("solid", "clean-code", "architecture", "code-structure", "readability", "antipatterns")
# Item ids are permanent: extend these lists when adding items, never rename or drop one.
CODE_AREA_IDS = {
    "solid": ["solid-01", "solid-02", "solid-03", "solid-04", "solid-05"],
    "clean-code": ["clean-code-01", "clean-code-02", "clean-code-03", "clean-code-04", "clean-code-05"],
    "architecture": ["architecture-01", "architecture-02", "architecture-03", "architecture-04", "architecture-05"],
    "code-structure": ["code-structure-01", "code-structure-02", "code-structure-03", "code-structure-04", "code-structure-05"],
    "readability": ["readability-01", "readability-02", "readability-03", "readability-04", "readability-05"],
    "antipatterns": ["antipatterns-01", "antipatterns-02", "antipatterns-03", "antipatterns-04", "antipatterns-05"],
}
MEASURED_CODE_ITEMS = {
    "code-structure-01": ("complexity", False),
    "architecture-02": ("dependency-cycles", False),
    "antipatterns-02": ("duplication", False),
}
ALL_LAYERS = Layers(ui=True, database=True, api=True, tests=True, personal_data=True)
NO_LAYERS = Layers(ui=False, database=False, api=False, tests=False, personal_data=False)


def code_area_items(rubric):
    return [item for item in rubric.items if item.area in CODE_AREAS and not item.extra]


class CodeAreasRubricTests(unittest.TestCase):
    def setUp(self):
        self.rubric = load(RUBRIC_PATH)

    def test_code_areas_every_item_has_permanent_id_and_three_anchors(self):
        for area, expected in CODE_AREA_IDS.items():
            with self.subTest(area=area):
                ids = [item.id for item in self.rubric.items if item.area == area and not item.extra]
                self.assertEqual(expected, ids)
        every_id = [item.id for item in self.rubric.items]
        self.assertEqual(len(every_id), len(set(every_id)))
        for item in code_area_items(self.rubric):
            with self.subTest(item=item.id):
                sentences = (item.anchors.one, item.anchors.three, item.anchors.five)
                self.assertTrue(all(text.strip().endswith(".") for text in sentences))
                self.assertEqual(3, len(set(sentences)))
                self.assertEqual("always", item.applies_to)
                self.assertFalse(item.extra)

    def test_code_areas_measured_items_have_thresholds(self):
        measured = {item.id: item for item in code_area_items(self.rubric) if item.type == MEASURED}
        self.assertEqual(set(MEASURED_CODE_ITEMS), set(measured))
        for item_id, (tool_id, higher_is_better) in MEASURED_CODE_ITEMS.items():
            with self.subTest(item=item_id):
                spec = measured[item_id].measured
                self.assertEqual(tool_id, spec.tool_id)
                self.assertEqual(higher_is_better, spec.higher_is_better)
                self.assertEqual(4, len(spec.thresholds))
                self.assertTrue(all(low < high for low, high in zip(spec.thresholds, spec.thresholds[1:])))

    def test_code_areas_measured_thresholds_score_the_anchor_bands(self):
        by_id = {item.id: item.measured for item in self.rubric.items if item.measured}
        cycles, duplication = by_id["architecture-02"], by_id["antipatterns-02"]
        self.assertEqual([5, 4, 3, 3, 2, 1], [score_for(cycles, count) for count in (0, 1, 2, 3, 8, 9)])
        self.assertEqual([5, 4, 3, 2, 1], [score_for(duplication, percent) for percent in (3, 5, 10, 20, 21)])

    def test_code_areas_evidence_rules_point_at_code_area_items(self):
        for source, rules in self.rubric.evidence_rules.items():
            for rule, item_id in rules.items():
                self.assertIn(item_id, [item.id for item in self.rubric.items], "%s %s" % (source, rule))
        clean_code = self.rubric.evidence_rules["cleanCodeReview"]
        expected = {"solid-02": "solid-02", "solid-05": "solid-05", "solid-10": "solid-05", "clarity-17": "clean-code-01",
                    "clarity-14": "clean-code-02", "clarity-08": "clean-code-03", "smells-12": "clean-code-04",
                    "arch-01": "architecture-03", "arch-04": "architecture-04", "ddd-*": "architecture-05",
                    "smells-26": "code-structure-02", "arch-16": "code-structure-03", "solid-09": "code-structure-04",
                    "clarity-07": "readability-02", "clarity-15": "readability-03", "clarity-12": "readability-05",
                    "smells-04": "antipatterns-02", "smells-13": "antipatterns-03", "smells-07": "antipatterns-05"}
        for rule, item_id in expected.items():
            with self.subTest(rule=rule):
                self.assertEqual(item_id, clean_code[rule])


class CodeAreasPromptTests(unittest.TestCase):
    def setUp(self):
        self.rubric = load(RUBRIC_PATH)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        make_files(self.root, {"a.py": "x = 1\n"})
        self.slice = plan_slices(self.root).slices[0]

    def test_code_areas_prompts_build_for_every_item(self):
        area_names = {area.id: area.name for area in self.rubric.areas}
        prompt = build_prompt(self.rubric, ALL_LAYERS, self.slice, self.root)
        for item in code_area_items(self.rubric):
            with self.subTest(item=item.id):
                self.assertIn("%s (area: %s)" % (item.id, area_names[item.area]), prompt)
                for text in (item.anchors.one, item.anchors.three, item.anchors.five):
                    self.assertIn(text, prompt)

    def test_code_areas_prompt_needs_no_layer_and_leaves_measured_items_to_tools(self):
        judged = {item.id for item in judged_items(self.rubric, NO_LAYERS)}
        self.assertTrue({item.id for item in code_area_items(self.rubric)} <= judged)
        measured = list(MEASURED_CODE_ITEMS)
        prompt = build_prompt(self.rubric, NO_LAYERS, self.slice, self.root, measured)
        for item_id in measured:
            self.assertNotIn(item_id + " (area", prompt)
        self.assertIn("solid-01 (area", prompt)


if __name__ == "__main__":
    unittest.main()
