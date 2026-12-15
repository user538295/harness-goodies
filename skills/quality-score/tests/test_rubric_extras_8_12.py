"""The rubric content of the extra items 8-12 (BE-20): change-history health, dead code and bloat, data privacy, agent navigability and the
AI slop score. Every one is tagged "extra", has 1/3/5 anchors and a permanent id; the AI slop item is judged and is handed measured signals
(duplication, unresolvable imports, stub markers) as evidence; the privacy items drop out for a project without personal data."""
import json
import os
import re
import tempfile
import unittest

from openpyxl import load_workbook

from scoring import rubric as rubric_module
from scoring.adapters.scans import STUB_MARKERS, UNRESOLVABLE_IMPORTS
from scoring.detector import Layers
from scoring.environment import Environment, ProcessResult
from scoring.errors import RubricError
from scoring.judge_prompts import SIGNALS_HEADER, build_prompt, plan_slices
from scoring.rubric import JUDGED, load
from scoring.signals import gather
from tests.support import RUBRIC_PATH, RubricFileTestCase, make_files, sample_rubric
from tests.test_adapters_analyzers import JSCPD_REPORT, fake_run, finder
from tests.test_cli import CliCase

# Item ids are permanent: extend these lists when adding items, never rename or drop one.
EXTRA_IDS = {
    "change-history": ["git-history-01"],
    "dead-code-and-bloat": ["dead-code-01", "dead-code-02"],
    "data-privacy": ["database-02", "privacy-01", "privacy-02"],
    "agent-navigability": ["agent-nav-01", "agent-nav-02", "agent-nav-03"],
    "ai-slop": ["ai-slop-01"],
}
PRIVACY_IDS = EXTRA_IDS["data-privacy"]
SLOP_ID = "ai-slop-01"
SLOP_SIGNALS = ("duplication", "unresolvable-imports", "stub-markers")
ITEM_ID = re.compile(r"^[a-z]+(-[a-z]+)*-\d\d$")
MIN_ANCHOR_WORDS = 6
ALL_LAYERS = Layers(ui=True, database=True, api=True, tests=True, personal_data=True)
NO_LAYERS = Layers(ui=False, database=False, api=False, tests=False, personal_data=False)
DUPLICATION_PERCENT = "48.3"
SLOP_PROJECT = {"app/main.py": "import phantom_lib\n\n\ndef run():\n    raise NotImplementedError\n", "app/util.py": "X = 1\n"}


def extra_items(rubric, ids):
    by_id = {item.id: item for item in rubric.items}
    return [by_id[item_id] for item_id in ids]


def jscpd_environment_overrides():
    """A machine where only jscpd is installed and git is not a repository."""
    jscpd = fake_run("", writes={"jscpd-report.json": json.dumps(JSCPD_REPORT)})

    def run(argv, cwd):
        return jscpd(argv, cwd) if os.path.basename(argv[0]) == "jscpd" else ProcessResult(128, "", "fatal: not a git repository")
    return {"which": finder("jscpd"), "run": run}


class Extras8to12ContentTests(unittest.TestCase):
    def setUp(self):
        self.rubric = load(RUBRIC_PATH)

    def test_extras8to12_every_item_tagged_extra_with_anchors(self):
        every_id = [item.id for item in self.rubric.items]
        self.assertEqual(len(every_id), len(set(every_id)))
        for group, ids in EXTRA_IDS.items():
            for item in extra_items(self.rubric, ids):
                with self.subTest(group=group, item=item.id):
                    self.assertTrue(item.extra)
                    self.assertRegex(item.id, ITEM_ID)
                    sentences = (item.anchors.one, item.anchors.three, item.anchors.five)
                    self.assertEqual(3, len(set(sentences)))
                    for sentence in sentences:
                        self.assertGreaterEqual(len(sentence.split()), MIN_ANCHOR_WORDS)
                        self.assertTrue(sentence.endswith("."))

    def test_extras8to12_only_privacy_items_depend_on_a_layer(self):
        for group, ids in EXTRA_IDS.items():
            for item in extra_items(self.rubric, ids):
                with self.subTest(item=item.id):
                    self.assertEqual("personalData" if group == "data-privacy" else "always", item.applies_to)

    def test_extras8to12_change_history_is_measured_and_the_rest_judged(self):
        for group, ids in EXTRA_IDS.items():
            for item in extra_items(self.rubric, ids):
                with self.subTest(item=item.id):
                    self.assertEqual("measured" if group == "change-history" else JUDGED, item.type)

    def test_ai_slop_item_typed_judged_with_measured_signals(self):
        [item] = extra_items(self.rubric, [SLOP_ID])
        self.assertEqual((JUDGED, None, SLOP_SIGNALS), (item.type, item.measured, item.signals))
        self.assertEqual(set(SLOP_SIGNALS), set(rubric_module.SIGNAL_IDS))
        others = [other for other in self.rubric.items if other.id != SLOP_ID]
        self.assertEqual([], [other.id for other in others if other.signals])

    def test_ai_slop_signals_reach_the_prompt_of_the_slop_item_only(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        make_files(folder.name, SLOP_PROJECT)
        environment = Environment(**jscpd_environment_overrides())
        signals = gather(self.rubric, ALL_LAYERS, folder.name, environment)
        prompt = build_prompt(self.rubric, ALL_LAYERS, plan_slices(folder.name).slices[0], folder.name, signals=signals)
        self.assertEqual(1, prompt.count(SIGNALS_HEADER))
        section = prompt.split("%s (area" % SLOP_ID)[1].split("\n\n")[0]
        self.assertIn(SIGNALS_HEADER, section)
        self.assertIn("duplicated lines: %s%%" % DUPLICATION_PERCENT, section)
        self.assertIn("%s: 1 (app/main.py:1)" % UNRESOLVABLE_IMPORTS, section)
        self.assertIn("%s: 1 (app/main.py:5)" % STUB_MARKERS, section)
        self.assertIn("src/c.py:1-9 duplicates src/d.py:1-9", section)

    def test_signals_unmeasured_duplication_is_said_not_left_out(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        make_files(folder.name, SLOP_PROJECT)
        signals = gather(self.rubric, ALL_LAYERS, folder.name, Environment(which=finder()))
        self.assertEqual(["duplication", "stub-markers", "unresolvable-imports"], sorted(signals))
        self.assertIn("duplicated lines: not measured", " ".join(signals["duplication"]))

    def test_signals_are_only_computed_for_items_that_need_them(self):
        calls = []
        environment = Environment(which=finder("jscpd"), run=fake_run("", calls=calls))
        without_slop = rubric_module.Rubric(self.rubric.version, self.rubric.areas,
                                            tuple(item for item in self.rubric.items if item.id != SLOP_ID))
        self.assertEqual({}, gather(without_slop, ALL_LAYERS, "/nowhere", environment))
        self.assertEqual([], calls)


class SignalsInTheRubricFileTests(RubricFileTestCase):
    def load_with(self, signals):
        document = sample_rubric()
        document["items"][0]["signals"] = signals
        return load(self.write_rubric(document))

    def test_loader_reads_the_signals_of_an_item(self):
        self.assertEqual(("duplication", "stub-markers"), self.load_with(["duplication", "stub-markers"]).items[0].signals)
        self.assertEqual((), load(self.write_rubric(sample_rubric())).items[0].signals)

    def test_loader_rejects_unknown_repeated_or_malformed_signals(self):
        for signals in (["nope"], ["duplication", "duplication"], "duplication", [1], [""]):
            with self.subTest(signals=signals), self.assertRaisesRegex(RubricError, "solid-01.*signals"):
                self.load_with(signals)

    def test_loader_rejects_signals_on_a_measured_item(self):
        document = sample_rubric()
        document["items"][1]["signals"] = ["duplication"]
        with self.assertRaisesRegex(RubricError, "coverage-01.*signals"):
            load(self.write_rubric(document))


class PrivacyAndSignalsPipelineTests(CliCase):
    def build_workbook(self, files, **overrides):
        make_files(self.project, files)
        plan = self.plan_with(overrides)
        results = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + results, **overrides)
        self.assertEqual((0, ""), (code, err))
        return plan, load_workbook(out.splitlines()[0], data_only=True)

    def plan_with(self, overrides):
        code, out, err = self.invoke(["plan"], self.project, **overrides)
        self.assertEqual((0, ""), (code, err))
        return json.loads(out)

    def prompt_of(self, plan):
        with open(plan["slices"][0]["promptFile"], encoding="utf-8") as handle:
            return handle.read()

    def test_privacy_item_not_applicable_without_personal_data(self):
        plan, workbook = self.build_workbook({})
        statuses = {row[0]: row[4] for row in workbook["Scores"].iter_rows(min_row=2, values_only=True)}
        for item_id in PRIVACY_IDS:
            self.assertEqual("not applicable", statuses[item_id], item_id)
        prompt = self.prompt_of(plan)
        for item_id in PRIVACY_IDS:
            self.assertNotIn("%s (area" % item_id, prompt)
        self.assertIn("%s (area" % SLOP_ID, prompt)
        self.assertNotEqual("not applicable", statuses[SLOP_ID])

    def test_privacy_items_are_asked_when_personal_data_is_present(self):
        plan, workbook = self.build_workbook({"app/customers.py": "X = 1\n"})
        statuses = {row[0]: row[4] for row in workbook["Scores"].iter_rows(min_row=2, values_only=True)}
        prompt = self.prompt_of(plan)
        for item_id in PRIVACY_IDS:
            self.assertNotEqual("not applicable", statuses[item_id], item_id)
            self.assertIn("%s (area" % item_id, prompt)

    def test_plan_hands_the_slop_signals_to_the_judge(self):
        make_files(self.project, SLOP_PROJECT)
        prompt = self.prompt_of(self.plan_with(jscpd_environment_overrides()))
        self.assertIn(SIGNALS_HEADER, prompt)
        self.assertIn("%s: 1 (app/main.py:1)" % UNRESOLVABLE_IMPORTS, prompt)
        self.assertIn("%s: 1 (app/main.py:5)" % STUB_MARKERS, prompt)
        self.assertIn("duplicated lines: %s%%" % DUPLICATION_PERCENT, prompt)


if __name__ == "__main__":
    unittest.main()
