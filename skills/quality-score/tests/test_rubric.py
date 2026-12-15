import os
import unittest

from scoring.errors import RubricError
from scoring.rubric import APPLICABILITIES, ITEM_TYPES, RUBRIC_VERSION, load
from tests.support import RUBRIC_PATH, RubricFileTestCase, sample_rubric

# Extend GOLDEN_IDS when adding items; never rename or drop one.
GOLDEN_IDS = [
    "solid-01", "clean-code-01", "architecture-01", "database-01", "database-02", "api-01", "ui-01",
    "database-03", "database-04", "api-02", "api-03", "ui-02", "ui-03", "ux-01", "ux-02", "ux-03",
    "solid-02", "solid-03", "solid-04", "solid-05", "clean-code-02", "clean-code-03", "clean-code-04", "clean-code-05",
    "architecture-02", "architecture-03", "architecture-04", "architecture-05", "code-structure-02", "code-structure-03",
    "code-structure-04", "code-structure-05", "readability-02", "readability-03", "readability-04", "readability-05",
    "antipatterns-02", "antipatterns-03", "antipatterns-04", "antipatterns-05",
    "coverage-02", "coverage-03", "coverage-04", "test-quality-02", "test-quality-03", "test-quality-04", "test-quality-05",
    "code-structure-01", "coverage-01", "test-quality-01", "readability-01", "antipatterns-01", "git-history-01",
    "dependencies-01",
    "dead-code-01", "dead-code-02", "privacy-01", "privacy-02", "agent-nav-01", "agent-nav-02", "agent-nav-03", "ai-slop-01",
]


class LoadTests(RubricFileTestCase):
    def test_load_accepts_valid_file(self):
        document = sample_rubric()
        rubric = load(self.write_rubric(document))
        self.assertEqual(["solid-01", "coverage-01"], [item.id for item in rubric.items])
        self.assertEqual("coverage", rubric.items[1].measured.tool_id)
        self.assertEqual((40, 60, 75, 85), rubric.items[1].measured.thresholds)

    def _load_broken(self, document):
        return load(self.write_rubric(document))

    def test_load_rejects_duplicate_item_id(self):
        document = sample_rubric()
        document["items"][1]["id"] = "solid-01"
        with self.assertRaisesRegex(RubricError, "duplicate item id solid-01"):
            self._load_broken(document)

    def test_load_rejects_missing_anchor(self):
        for key in ("one", "three", "five"):
            with self.subTest(anchor=key):
                document = sample_rubric()
                del document["items"][0]["anchors"][key]
                with self.assertRaisesRegex(RubricError, "solid-01.*anchor"):
                    self._load_broken(document)
        document = sample_rubric()
        document["items"][0]["anchors"]["three"] = "  "
        with self.assertRaisesRegex(RubricError, "anchor"):
            self._load_broken(document)

    def test_load_rejects_measured_item_without_spec(self):
        document = sample_rubric()
        del document["items"][1]["measured"]
        with self.assertRaisesRegex(RubricError, "coverage-01.*measured spec"):
            self._load_broken(document)

    def test_load_rejects_judged_item_with_spec(self):
        document = sample_rubric()
        document["items"][0]["measured"] = document["items"][1]["measured"]
        with self.assertRaisesRegex(RubricError, "judged item solid-01"):
            self._load_broken(document)

    def test_load_rejects_bad_thresholds(self):
        for thresholds in ([1, 2, 3], [4, 3, 2, 1], [1, 1, 2, 3], ["a", 1, 2, 3]):
            with self.subTest(thresholds=thresholds):
                document = sample_rubric()
                document["items"][1]["measured"]["thresholds"] = thresholds
                with self.assertRaisesRegex(RubricError, "thresholds"):
                    self._load_broken(document)

    def test_load_rejects_unknown_area_and_wrong_version(self):
        document = sample_rubric()
        document["items"][0]["area"] = "nope"
        with self.assertRaisesRegex(RubricError, "unknown area nope"):
            self._load_broken(document)
        document = sample_rubric()
        document["items"][0]["area"] = ["solid"]
        with self.assertRaisesRegex(RubricError, "unknown area"):
            self._load_broken(document)
        document = sample_rubric()
        document["version"] = "0"
        with self.assertRaisesRegex(RubricError, "version"):
            load(self.write_rubric(document))

    def test_load_rejects_unknown_type_and_applicability(self):
        for key, value in (("type", "guessed"), ("appliesTo", "mobile")):
            with self.subTest(key=key):
                document = sample_rubric()
                document["items"][0][key] = value
                with self.assertRaisesRegex(RubricError, key):
                    self._load_broken(document)

    def test_load_rejects_duplicate_area_and_non_boolean_extra(self):
        document = sample_rubric()
        document["areas"].append(dict(document["areas"][0]))
        with self.assertRaisesRegex(RubricError, "duplicate area id solid"):
            self._load_broken(document)
        document = sample_rubric()
        document["items"][0]["extra"] = "yes"
        with self.assertRaisesRegex(RubricError, "extra"):
            self._load_broken(document)

    def test_load_rejects_unreadable_file(self):
        with self.assertRaisesRegex(RubricError, "cannot read"):
            load(os.path.join(self.folder, "absent.json"))
        path = os.path.join(self.folder, "bad.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        with self.assertRaisesRegex(RubricError, "not valid JSON"):
            load(path)
        with self.assertRaisesRegex(RubricError, "object"):
            load(self.write_rubric([1]))

    def test_load_rejects_malformed_shapes(self):
        for mutate in (lambda d: d.pop("areas"), lambda d: d.update(items=[]), lambda d: d["items"].append("x"),
                       lambda d: d["areas"].append({"id": "", "name": "x"}), lambda d: d["items"][0].pop("id"),
                       lambda d: d["items"][1]["measured"].update(toolId=""),
                       lambda d: d["items"][1]["measured"].update(higherIsBetter="yes"),
                       lambda d: d["items"][0].update(anchors="text")):
            with self.subTest(mutate=mutate):
                document = sample_rubric()
                mutate(document)
                with self.assertRaises(RubricError):
                    self._load_broken(document)


class EvidenceRulesTests(RubricFileTestCase):
    def test_load_reads_evidence_rules(self):
        document = sample_rubric()
        document["evidenceRules"] = {"cleanCodeReview": {"solid-*": "solid-01"}}
        self.assertEqual({"cleanCodeReview": {"solid-*": "solid-01"}}, load(self.write_rubric(document)).evidence_rules)
        self.assertEqual({}, load(self.write_rubric(sample_rubric())).evidence_rules)

    def test_load_rejects_bad_evidence_rules(self):
        for rules in ({"guess": {"a": "solid-01"}}, {"cleanCodeReview": {"a": "nope-01"}}, {"cleanCodeReview": {"": "solid-01"}},
                      {"cleanCodeReview": {"a": ["solid-01"]}}, {"cleanCodeReview": ["a"]}, ["x"]):
            with self.subTest(rules=rules):
                document = sample_rubric()
                document["evidenceRules"] = rules
                with self.assertRaises(RubricError):
                    load(self.write_rubric(document))


class ThinRubricTests(unittest.TestCase):
    def setUp(self):
        self.rubric = load(RUBRIC_PATH)

    def test_thin_rubric_has_one_item_per_applicability_and_type(self):
        self.assertEqual(set(APPLICABILITIES), {item.applies_to for item in self.rubric.items})
        self.assertEqual(set(ITEM_TYPES), {item.type for item in self.rubric.items})
        measured_tools = {item.measured.tool_id for item in self.rubric.items if item.measured}
        self.assertTrue({"coverage", "complexity", "git-history", "dependency-audit", "dependency-outdated"} <= measured_tools)

    def test_shipped_rubric_loads_and_keeps_item_ids(self):
        self.assertEqual(RUBRIC_VERSION, self.rubric.version)
        ids = [item.id for item in self.rubric.items]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual([], [item_id for item_id in GOLDEN_IDS if item_id not in ids])


if __name__ == "__main__":
    unittest.main()
