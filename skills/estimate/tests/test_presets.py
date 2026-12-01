"""The shipped presets `superpowers` and `mattpocock` read copies of the documented upstream formats (writing-plans plans, to-tickets
local tickets, wayfinder tickets) through the engine: sets, units, done rules and related files."""
import os
import re
import shutil
import unittest

from estimation.adapters import build_adapters
from estimation.adapters.globs import Glob
from estimation.adapters.profile_adapter import ProfileAdapter
from estimation.adapters.profiles import load_profiles
from estimation.environment import run_process
from estimation.git_history import GitHistory
from estimation.project import Project
from tests.support import SKILL_DIR, ProjectTestCase

FIXTURES = os.path.join(SKILL_DIR, "tests", "fixtures")
PLAN = "docs/superpowers/plans/2026-12-01-parser.md"
SPEC = "docs/superpowers/specs/2026-12-01-parser-design.md"
TICKETS = ".scratch/parser/issues/"


class PresetTestCase(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.project = Project(self.root, run_process)
        self.history = GitHistory(self.root, run_process)
        self.registry = build_adapters(SKILL_DIR, None)
        self.superpowers = self.preset("superpowers")
        self.mattpocock = self.preset("mattpocock")

    def preset(self, name):
        return next(adapter for adapter in self.registry.profiles if adapter.name == name)

    def install(self, fixture):
        """Copies the fixture tree into the project; returns the project-relative paths of its files."""
        source = os.path.join(FIXTURES, fixture)
        shutil.copytree(source, self.root, dirs_exist_ok=True)
        return sorted(os.path.relpath(os.path.join(folder, name), source).replace(os.sep, "/")
                      for folder, _, names in os.walk(source) for name in names)


class SuperpowersTest(PresetTestCase):
    def setUp(self):
        super().setUp()
        self.paths = self.install("superpowers")

    def reading(self):
        return self.superpowers.read(self.project, self.history, (SPEC, PLAN))

    def test_superpowers_plan_yields_one_unit_per_task_heading(self):
        units = self.reading().units
        self.assertEqual([("1", "Tokenizer", "tokenizer", False), ("2", "Grammar", "grammar", False)],
                         [(unit.id, unit.title, unit.key, unit.done) for unit in units])

    def test_superpowers_fenced_markdown_sample_adds_no_unit(self):
        self.assertNotIn("9", [unit.id for unit in self.reading().units])

    def test_superpowers_spec_and_plan_form_one_set(self):
        result = self.superpowers.sets(self.project, self.paths)
        self.assertEqual(((PLAN, SPEC),), tuple(found.docs for found in result.sets))
        self.assertEqual(((PLAN,),), tuple(found.plan_docs for found in result.sets))
        self.assertEqual((), result.missing)

    def test_superpowers_files_lists_become_related_files(self):
        self.assertEqual(("src/tokens.py", "tests/test_tokens.py", "src/grammar.py", "src/legacy.py", "tests/test_grammar.py"),
                         self.reading().files)

    def test_superpowers_task_with_every_box_ticked_is_done_without_a_ledger(self):
        path = self.path(PLAN)
        with open(path, encoding="utf-8") as handle:
            first, second = handle.read().split("### Task 2: Grammar")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(first.replace("- [ ]", "- [x]") + "### Task 2: Grammar" + second)
        self.assertEqual([True, False], [unit.done for unit in self.reading().units])


class SuperpowersLedgerTest(PresetTestCase):
    def test_the_ledger_marks_a_task_done_and_names_its_commits_through_the_preset(self):
        with open(os.path.join(self.root, ".git", "info", "exclude"), "a", encoding="utf-8") as exclude:
            exclude.write(".superpowers/\n")
        self.install("superpowers")
        base = self.commit("base")
        one = self.commit("task 1", {"src/tokens.py": "x = 1\n"})
        two = self.commit("task 2", {"src/grammar.py": "y = 2\n"})
        with open(os.path.join(FIXTURES, "ledger", "progress.md"), encoding="utf-8") as handle:
            text = handle.read().format(base1=base[:7], head1=one[:7], base2=one[:7], head2=two[:7])
        self.write(".superpowers/sdd/2026-12-01-parser/progress.md", text)
        self.write(".superpowers/sdd/2026-12-01-parser/plan-path", PLAN + "\n")
        reading = self.superpowers.read(self.project, self.history, (SPEC, PLAN))
        self.assertEqual([True, True], [unit.done for unit in reading.units])
        self.assertEqual((one, two), reading.commits)
        self.assertEqual((), reading.missing)


class MattpocockTest(PresetTestCase):
    def setUp(self):
        super().setUp()
        self.paths = self.install("mattpocock")

    def sets(self):
        return {found.docs[0].split("/")[1]: found for found in self.mattpocock.sets(self.project, self.paths).sets}

    def read(self, feature):
        return self.mattpocock.read(self.project, self.history, self.sets()[feature].docs)

    def test_mattpocock_folder_forms_one_set_with_a_unit_per_ticket(self):
        found = self.sets()["parser"]
        self.assertEqual(tuple(TICKETS + name for name in ("01-tokenizer.md", "02-grammar.md", "03-errors.md", "04-done.md"))
                         + (".scratch/parser/spec.md",), found.docs)
        reading = self.read("parser")
        self.assertEqual([("01", "01: Tokenizer"), ("02", "02: Grammar"), ("03", "03: Error messages"), ("04", "04: Command line")],
                         [(unit.id, unit.title) for unit in reading.units])

    def test_mattpocock_spec_less_folder_is_still_a_feature(self):
        found = self.sets()["loose"]
        self.assertEqual((".scratch/loose/issues/01-standalone.md",), found.docs)
        self.assertEqual([False], [unit.done for unit in self.read("loose").units])

    def test_mattpocock_wayfinder_tickets_are_not_units_and_a_spec_beside_them_still_forms_a_feature(self):
        found = self.sets()["map-effort"]
        self.assertEqual((".scratch/map-effort/spec.md",), found.docs)
        self.assertEqual((), self.read("map-effort").units)

    def test_mattpocock_resolved_closed_and_done_tickets_count_as_closed(self):
        done = {unit.id: unit.done for unit in self.read("parser").units}
        self.assertEqual({"01": True, "02": False, "03": True, "04": True}, done)

    def test_mattpocock_wontfix_ticket_is_not_a_unit(self):
        self.assertNotIn("05", [unit.id for unit in self.read("parser").units])


class RegistryTest(PresetTestCase):
    def test_presets_never_claim_each_others_paths(self):
        paths = self.install("superpowers") + self.install("mattpocock")
        assignment = self.registry.assign(paths)
        self.assertEqual((), assignment.missing)
        for adapter, claimed in assignment.served:
            others = [other for other in self.registry.profiles if other is not adapter]
            self.assertFalse([path for path in claimed if any(other.matches(path) for other in others)], adapter.name)

    def test_presets_win_over_the_harness_goodies_name_pattern(self):
        for path, name in (("docs/superpowers/plans/2026-12-01-release-plan.md", "superpowers"),
                           (".scratch/parser/issues/03-write-tasks.md", "mattpocock")):
            self.assertEqual(name, self.registry.adapter_for(path).name, path)
            self.assertNotEqual(self.registry.fallback.name, self.registry.adapter_for(path).name)

    def test_every_preset_loads_and_builds_its_adapter(self):
        loaded = load_profiles(os.path.join(SKILL_DIR, "adapters"), None)
        self.assertEqual((), loaded.warnings)
        self.assertEqual(["mattpocock", "superpowers"], [profile.name for profile in loaded.profiles])
        self.assertEqual(["mattpocock", "superpowers"], [ProfileAdapter(profile).name for profile in loaded.profiles])
        self.assertEqual((), self.registry.warnings)


class IntegrationSnippetTest(unittest.TestCase):
    QUOTED_PATH = re.compile(r"(?<![\w/.-])((?:\.scratch|docs/superpowers)/[^\s`'\"]*\.md|\.superpowers/sdd/[^\s`'\"]*/progress\.md)")
    PLACEHOLDER = re.compile(r"<[^>]+>")

    def test_integration_snippet_paths_match_the_presets(self):
        loaded = load_profiles(os.path.join(SKILL_DIR, "adapters"), None)
        patterns = [Glob(doc.glob) for profile in loaded.profiles for doc in profile.docs]
        patterns += [Glob(profile.done.ledger.glob) for profile in loaded.profiles if profile.done.ledger]
        for name in ("superpowers", "mattpocock"):
            with open(os.path.join(SKILL_DIR, "integrations", name + ".md"), encoding="utf-8") as handle:
                text = handle.read()
            paths = self.QUOTED_PATH.findall(text)
            self.assertTrue(paths, name)
            unmatched = [path for path in paths if not any(
                pattern.fullmatch(self.PLACEHOLDER.sub("x", path)) for pattern in patterns)]
            self.assertEqual([], unmatched, name)


if __name__ == "__main__":
    unittest.main()
