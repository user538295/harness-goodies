"""The rubric content of the design areas (database, interface and API, UI, UX): permanent ids, 1/3/5 anchors and the layer
each item applies to. A library without a UI, database or API must get none of them scored."""
import os
import re
import tempfile
import unittest

from scoring.detector import detect
from scoring.environment import Environment, ProcessResult
from scoring.judge_prompts import build_prompt, plan_slices
from scoring.rubric import APPLICABILITIES, load, not_applicable_ids
from tests.support import RUBRIC_PATH, make_files

DESIGN_AREAS = ("database", "api", "ui", "ux")
# The layer an item of each design area may apply to. Extend DESIGN_IDS when adding items; never rename or drop one.
AREA_LAYERS = {"database": {"database", "personalData"}, "api": {"api"}, "ui": {"ui"}, "ux": {"ui"}}
DESIGN_IDS = [
    "database-01", "database-02", "database-03", "database-04",
    "api-01", "api-02", "api-03",
    "ui-01", "ui-02", "ui-03",
    "ux-01", "ux-02", "ux-03",
]
ITEM_ID = re.compile(r"^(?P<area>[a-z]+)-\d\d$")
MIN_ANCHOR_WORDS = 6


def failing_git(argv, cwd):
    return ProcessResult(128, "", "fatal: not a git repository")


def design_items(rubric):
    return [item for item in rubric.items if item.area in DESIGN_AREAS]


class DesignAreaContentTests(unittest.TestCase):
    def setUp(self):
        self.rubric = load(RUBRIC_PATH)
        self.items = design_items(self.rubric)

    def test_design_areas_every_item_has_permanent_id_and_three_anchors(self):
        ids = [item.id for item in self.items]
        self.assertEqual(sorted(DESIGN_IDS), sorted(ids))
        self.assertEqual(len(ids), len(set(ids)))
        for item in self.items:
            with self.subTest(item=item.id):
                match = ITEM_ID.match(item.id)
                self.assertIsNotNone(match)
                self.assertEqual(item.area, match.group("area"))
                sentences = (item.anchors.one, item.anchors.three, item.anchors.five)
                self.assertEqual(3, len(set(sentences)))
                for sentence in sentences:
                    self.assertGreaterEqual(len(sentence.split()), MIN_ANCHOR_WORDS)
                    self.assertTrue(sentence.endswith("."))

    def test_design_areas_applicability_declared(self):
        for area in DESIGN_AREAS:
            area_items = [item for item in self.items if item.area == area]
            self.assertGreaterEqual(len(area_items), 2, area)
            self.assertTrue(any(not item.extra for item in area_items), area)
        for item in self.items:
            with self.subTest(item=item.id):
                self.assertIn(item.applies_to, APPLICABILITIES)
                self.assertIn(item.applies_to, AREA_LAYERS[item.area])

    def test_design_items_are_judged_core_items_except_the_privacy_extra(self):
        for item in self.items:
            with self.subTest(item=item.id):
                self.assertEqual("judged", item.type)
                self.assertEqual(item.id == "database-02", item.extra)


class DesignAreasOnProjectsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = os.path.join(folder.name, "tiny-lib")
        os.mkdir(self.root)
        self.rubric = load(RUBRIC_PATH)
        self.design_ids = {item.id for item in design_items(self.rubric)}

    def layers_of(self, files):
        make_files(self.root, files)
        return detect(self.root, Environment(run=failing_git)).layers

    def test_design_areas_not_applicable_for_library_fixture(self):
        layers = self.layers_of({"lib/core.py": "x = 1\n", "tests/test_core.py": "x = 1\n", "README.md": "library\n"})
        self.assertFalse(any([layers.ui, layers.database, layers.api, layers.personal_data]))
        self.assertTrue(self.design_ids <= set(not_applicable_ids(self.rubric, layers)))
        slice_ = plan_slices(self.root).slices[0]
        prompt = build_prompt(self.rubric, layers, slice_, self.root)
        for item_id in self.design_ids:
            self.assertNotIn("%s (area" % item_id, prompt)

    def test_design_items_apply_when_their_layer_is_present(self):
        layers = self.layers_of({"web/index.tsx": "x\n", "db/001_init.sql": "select 1;\n", "src/routes/orders.py": "x\n"})
        self.assertTrue(all([layers.ui, layers.database, layers.api]))
        skipped = set(not_applicable_ids(self.rubric, layers))
        self.assertFalse(self.design_ids & skipped - {"database-02"})
        slice_ = plan_slices(self.root).slices[0]
        prompt = build_prompt(self.rubric, layers, slice_, self.root)
        for item_id in self.design_ids - {"database-02"}:
            self.assertIn("%s (area" % item_id, prompt)


if __name__ == "__main__":
    unittest.main()
