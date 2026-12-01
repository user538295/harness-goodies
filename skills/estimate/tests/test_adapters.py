"""The adapter layer: the `harness-goodies` adapter reads a planning document into a `Reading` (units with ids, titles, done flags and
hours; counts; the hours the document carries) and groups the planning documents of a project into feature sets; the registry
holds the profile adapters before the fallback, hands out the adapter of a path and splits paths between its adapters;
`Project.read_text` reads a stored path."""
import json
import os
import posixpath
import unittest
from dataclasses import dataclass
from types import SimpleNamespace

from estimation.adapters import Registry, build_adapters
from estimation.adapters.reader import AdapterReader
from estimation.adapters.base import HoursSource
from estimation.adapters.harness_goodies import PLANNING_NAME, HarnessGoodiesAdapter
from estimation.adapters.profile_adapter import ProfileAdapter
from estimation.environment import run_process
from estimation.errors import EstimateError
from estimation.git_history import GitHistory
from estimation.project import Project
from tests.support import ProjectTestCase
from tests.test_profile_adapter import FILES, HEADINGS

PLAN_MAKER = """# Export — Plan

## Task breakdown

### Phase 1 — Walking skeleton

#### Task 1.1 — Invoice model
- [x] **File**: [src/invoice.py](src/invoice.py)
- **Estimate** · 3.0h
- **Depends on**: nothing

#### Task 1.2 — PDF renderer
- [ ] **File**: [src/pdf.py](src/pdf.py)
- **Depends on**: Task 1.1
"""

CREATE_TASKS = """# EXP · Export — Task Breakdown

## Task Breakdown

### Phase 1 · Core export
- [x] **BE-1** — Store the invoice set #backend-role
    - Entity · 8.0h
    - needs K1 · completes C1
- [ ] **BE-2** — Render the set #backend-role
    - Presentation · 3.5h
- [ ] Polish the output
"""


class AdapterTestCase(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.project = Project(self.root, run_process)
        self.adapter = HarnessGoodiesAdapter()

    def read(self, relative, text):
        self.write(relative, text)
        return self.adapter.read(self.project, None, (relative,))


class ReadingTest(AdapterTestCase):
    def test_units_carry_ids_titles_and_done(self):
        reading = self.read("docs/export-plan.md", PLAN_MAKER)
        self.assertEqual([("1.1", "1.1", "Invoice model", True), ("1.2", "1.2", "PDF renderer", False)],
                         [(unit.id, unit.key, unit.title, unit.done) for unit in reading.units])
        self.assertEqual(("harness-goodies", ("docs/export-plan.md",), ("docs/export-plan.md",), 1, 1),
                         (reading.adapter, reading.docs, reading.plan_docs, reading.phases, reading.completed))

    def test_unit_id_comes_from_the_task_heading(self):
        text = "## Tasks\n\n#### Task BE-7 — Store it\n- [ ] **File**: x\n\n#### Task 9 – Plain title\n- [ ] **File**: y\n"
        units = self.read("a-tasks.md", text).units
        self.assertEqual([("BE-7", "Store it"), ("9", "Plain title")], [(unit.id, unit.title) for unit in units])

    def test_ids_without_a_heading_come_from_the_first_id_token_else_the_position(self):
        units = self.read("a-tasks.md", CREATE_TASKS).units
        self.assertEqual([("BE-1", "Store the invoice set #backend-role"), ("BE-2", "Render the set #backend-role"),
                          ("3", "Polish the output")], [(unit.id, unit.title) for unit in units])

    def test_a_heading_shared_by_two_boxes_gives_unique_keys(self):
        units = self.read("a-tasks.md", "## Tasks\n#### Task 1.1 — Two boxes\n- [ ] a\n- [ ] b\n").units
        self.assertEqual(["1.1", "1.1-2"], [unit.key for unit in units])

    def test_a_task_id_that_collides_with_the_numbered_key_of_a_repeated_one_keeps_its_own_key(self):
        text = "## Tasks\n\n#### Task T-1 — a\n- [ ] a\n#### Task T-1 — b\n- [ ] b\n#### Task T-1-2 — c\n- [ ] c\n"
        reading = self.read("a-tasks.md", text)
        self.assertEqual(["T-1", "T-1-3", "T-1-2"], [unit.key for unit in reading.units])

    def test_unit_hours_come_from_the_estimate_line_else_none(self):
        units = self.read("docs/export-plan.md", PLAN_MAKER).units
        self.assertEqual([3.0, None], [unit.hours for unit in units])

    def test_hours_attach_from_the_plan_maker_and_the_create_tasks_forms(self):
        plan_maker = self.read("docs/export-plan.md", PLAN_MAKER)
        create_tasks = self.read("docs/export-tasks.md", CREATE_TASKS)
        self.assertEqual(([3.0, None], 3.0), ([unit.hours for unit in plan_maker.units], plan_maker.doc_hours))
        self.assertEqual(([8.0, 3.5, None], 11.5), ([unit.hours for unit in create_tasks.units], create_tasks.doc_hours))

    def test_a_task_line_that_carries_its_own_hours_attaches_them(self):
        self.assertEqual([1.0, 0.5], [unit.hours for unit in self.read("a-tasks.md", "## Tasks\n- [x] a · 1h\n- [ ] b · 0.5h\n").units])

    def test_hours_source_is_doc(self):
        self.assertIs(HoursSource.DOC, self.read("a-tasks.md", "## Tasks\n- [ ] a\n").hours_source)

    def test_empty_section_is_reported(self):
        reading = self.read("a-tasks.md", "## Tasks\n\nNothing yet.\n")
        self.assertEqual(((), None, None), (reading.units, reading.completed, reading.phases))
        self.assertEqual("task section holds no tasks", reading.missing[0])

    def test_no_section_has_no_units(self):
        reading = self.read("a-tasks.md", "# Notes\n")
        self.assertIsNone(reading.units)
        self.assertEqual("no task section (## Tasks, ## Task breakdown)", reading.missing[0])


class GroupingTest(AdapterTestCase):
    def test_grouping_lives_in_the_adapter_and_doc_sets_only_aggregates(self):
        self.write("docs/x-brief.md", "# Feature Brief: X\n")
        self.write("docs/x-tasks.md", "## Tasks\n- [ ] a\n")
        self.write("docs/y-plan.md", "# Y\n")
        result = self.adapter.sets(self.project, ["docs/x-brief.md", "docs/x-tasks.md", "docs/y-plan.md", "docs/readme.md"])
        self.assertEqual([(("docs/x-brief.md", "docs/x-tasks.md"), ("docs/x-tasks.md",)), (("docs/y-plan.md",), ())],
                         [(found.docs, found.plan_docs) for found in result.sets])
        self.assertEqual((), result.missing)

    def test_a_planning_document_that_links_out_of_the_project_is_not_a_set(self):
        outside = os.path.join(self.base, "outside-tasks.md")
        with open(outside, "w", encoding="utf-8") as handle:
            handle.write("## Tasks\n- [ ] a\n")
        os.makedirs(self.path("docs"))
        os.symlink(outside, self.path("docs/x-tasks.md"))
        self.write("docs/y-tasks.md", "## Tasks\n- [ ] a\n")
        result = self.adapter.sets(self.project, ["docs/x-tasks.md", "docs/y-tasks.md"])
        self.assertEqual([("docs/y-tasks.md",)], [found.docs for found in result.sets])

    def test_a_set_carries_its_own_missing_lines(self):
        self.write("a-tasks.md", "---\nplan: gone.md\n---\n## Tasks\n- [ ] a\n")
        result = self.adapter.sets(self.project, ["a-tasks.md"])
        self.assertEqual(("a-tasks.md: front matter plan: gone.md not found",), result.sets[0].missing)


class RegistryTest(unittest.TestCase):
    def test_the_fallback_serves_every_path(self):
        fallback = HarnessGoodiesAdapter()
        registry = Registry(fallback)
        self.assertEqual((fallback, fallback), (registry.adapter_for("notes.md"), registry.adapter_for("x/y-tasks.md")))

    def test_a_profile_adapter_that_matches_beats_the_fallback(self):
        class Special:
            name = "special"

            def matches(self, path):
                return path.startswith("special/")

        special = Special()
        registry = Registry(HarnessGoodiesAdapter(), (special,))
        self.assertIs(special, registry.adapter_for("special/a.md"))
        self.assertEqual("harness-goodies", registry.adapter_for("docs/a.md").name)

    def test_assign_does_not_need_hashable_adapters(self):
        @dataclass
        class Special:  # a dataclass with `eq` is unhashable
            name: str
            prefix: str

            def matches(self, path):
                return path.startswith(self.prefix)

        first, second = Special("first", "a/"), Special("second", "a/")
        assignment = Registry(HarnessGoodiesAdapter(), (first, second)).assign(["a/x.md", "b/y.md"])
        self.assertEqual(([(first, ("a/x.md",))], ("b/y.md",)), (list(assignment.served), assignment.rest))

    def test_adapter_for_stops_at_the_first_matching_adapter(self):
        class Matches:
            name = "first"

            def matches(self, path):
                return True

        class MustNotBeAsked:
            name = "second"

            def matches(self, path):
                raise AssertionError("asked after a match")

        first = Matches()
        self.assertIs(first, Registry(HarnessGoodiesAdapter(), (first, MustNotBeAsked())).adapter_for("a.md"))


class BuildAdaptersTest(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.project = Project(self.root, run_process)
        self.skill = os.path.join(self.base, "skill")

    def presets(self, **profiles):
        os.makedirs(os.path.join(self.skill, "adapters"))
        for name, profile in profiles.items():
            with open(os.path.join(self.skill, "adapters", name + ".json"), "w", encoding="utf-8") as handle:
                json.dump(profile, handle)

    def test_registry_orders_presets_by_name_then_user_profiles(self):
        self.presets(zeta=dict(HEADINGS, name="zeta"), alpha=dict(FILES, name="alpha"))
        registry = build_adapters(self.skill, [dict(HEADINGS, name="mine")])
        self.assertEqual(["alpha", "zeta", "mine"], [adapter.name for adapter in registry.profiles])
        self.assertTrue(all(isinstance(adapter, ProfileAdapter) for adapter in registry.profiles))
        self.assertEqual(("harness-goodies", ()), (registry.fallback.name, registry.warnings))

    def test_a_user_profile_with_a_preset_name_replaces_it_in_place(self):
        self.presets(zeta=dict(HEADINGS, name="zeta"), alpha=dict(FILES, name="alpha"))
        registry = build_adapters(self.skill, [dict(HEADINGS, name="alpha")])
        self.assertEqual(["alpha", "zeta"], [adapter.name for adapter in registry.profiles])
        self.assertEqual(("docs/specs", "docs/plans"), registry.profiles[0].roots())

    def test_a_bad_user_profile_warns_and_the_presets_still_work(self):
        self.presets(alpha=dict(FILES, name="alpha"))
        registry = build_adapters(self.skill, [dict(HEADINGS, name="bad", group={"by": "nowhere", "pattern": "(x)"})])
        self.assertEqual(["alpha"], [adapter.name for adapter in registry.profiles])
        self.assertEqual(1, len(registry.warnings))
        self.assertTrue(registry.warnings[0].startswith("adapters[bad]:"))

    def test_no_preset_folder_and_no_user_profiles_leave_only_the_fallback(self):
        registry = build_adapters(self.skill, None)
        self.assertEqual(((), ()), (registry.profiles, registry.warnings))

    def test_registry_falls_back_to_the_harness_goodies_adapter_for_unmatched_paths(self):
        self.presets(alpha=dict(FILES, name="alpha"))
        registry = build_adapters(self.skill, None)
        self.assertIs(registry.fallback, registry.adapter_for("docs/a-tasks.md"))
        self.assertEqual("alpha", registry.adapter_for(".scratch/f/issues/01-a.md").name)

    def test_a_profile_adapter_beats_the_harness_goodies_name_pattern(self):
        registry = build_adapters(self.skill, [HEADINGS, FILES])
        for path, name in (("docs/plans/x-release-plan.md", "plans"), (".scratch/f/issues/03-write-tasks.md", "tickets")):
            self.assertIsNotNone(PLANNING_NAME.search(posixpath.basename(path)))
            self.assertEqual(name, registry.adapter_for(path).name)

    def test_path_matched_by_two_profiles_goes_to_the_first_and_is_reported(self):
        registry = build_adapters(self.skill, [dict(FILES, name="first"), dict(FILES, name="second"), HEADINGS])
        shared, plan, spec, other = ".scratch/f/spec.md", "docs/plans/p.md", "docs/specs/s.md", "docs/readme.md"
        assignment = registry.assign([shared, plan, spec, other])
        self.assertEqual([("first", (shared,)), ("plans", (plan, spec))],
                         [(adapter.name, paths) for adapter, paths in assignment.served])
        self.assertEqual((other,), assignment.rest)
        self.assertEqual(1, len(assignment.missing))
        self.assertIn(shared, assignment.missing[0])
        self.assertIn("first", assignment.missing[0])
        self.assertIn("second", assignment.missing[0])


class CountingHistory(GitHistory):
    """A `GitHistory` that counts how often the project's files are listed."""

    def __init__(self, *arguments):
        super().__init__(*arguments)
        self.listings = 0

    def files(self):
        self.listings += 1
        return super().files()


class ReaderTest(ProjectTestCase):
    """`AdapterReader.read_set`: one set per document, read from the same listing and grouping for the whole run."""

    PLAN = "# P\n\n**Spec:** docs/specs/a.md\n\n### Task 1: %s\n\n- [x] done\n"

    def setUp(self):
        super().setUp()
        self.project = Project(self.root, run_process)
        self.history = CountingHistory(self.root, run_process)
        profiles = [HEADINGS, FILES]
        self.reader = AdapterReader(os.path.join(self.base, "no-presets"), self.project, SimpleNamespace(load=lambda: {"adapters": profiles}),
                                    self.history)

    def test_a_brief_cited_by_two_plans_is_read_alone_with_the_ambiguity_named(self):
        self.write("docs/specs/a.md", "# Spec\n")
        self.write("docs/plans/p.md", self.PLAN % "P")
        self.write("docs/plans/q.md", self.PLAN % "Q")
        name, reading = self.reader.read_set("docs/specs/a.md")
        self.assertEqual(("plans", ("docs/specs/a.md",), None, (), True), (name, reading.docs, reading.units, reading.plan_docs, reading.complete))
        self.assertEqual(("docs/specs/a.md: cited by several plans (docs/plans/p.md, docs/plans/q.md); read on its own",), reading.missing)

    def test_a_brief_cited_by_one_plan_reads_that_plans_set_and_a_plan_reads_its_own(self):
        self.write("docs/specs/a.md", "# Spec\n")
        self.write("docs/plans/p.md", self.PLAN % "P")
        for document in ("docs/specs/a.md", "docs/plans/p.md"):
            reading = self.reader.read_set(document)[1]
            self.assertEqual((("docs/plans/p.md", "docs/specs/a.md"), ["p"]), (reading.docs, [unit.key for unit in reading.units]))

    def test_a_plan_citing_a_shared_brief_reads_its_own_units_only(self):
        self.write("docs/specs/a.md", "# Spec\n")
        self.write("docs/plans/p.md", self.PLAN % "P")
        self.write("docs/plans/q.md", self.PLAN % "Q")
        reading = self.reader.read_set("docs/plans/q.md")[1]
        self.assertEqual((("docs/plans/q.md", "docs/specs/a.md"), ["q"]), (reading.docs, [unit.key for unit in reading.units]))

    def test_profile_reading_skips_a_shared_brief_for_the_plan_after_it(self):
        self.write("docs/specs/a.md", "# Spec\n")
        self.write("docs/plans/p.md", self.PLAN % "P")
        self.write("docs/plans/q.md", self.PLAN % "Q")
        reading = self.reader.profile_reading(["docs/specs/a.md", "docs/plans/q.md"])
        self.assertEqual(("docs/plans/q.md",), reading.plan_docs)
        self.assertEqual("docs/specs/a.md", self.reader.profile_reading(["docs/specs/a.md"]).docs[0])
        self.assertIsNone(self.reader.profile_reading(["notes/x-tasks.md"]))

    def test_the_project_is_listed_and_grouped_once_however_many_sets_are_read(self):
        self.write("docs/plans/p.md", "# P\n\n### Task 1: P\n")
        self.write("docs/plans/q.md", "# Q\n\n### Task 1: Q\n")
        self.commit("plans")
        for document in ("docs/plans/p.md", "docs/plans/q.md", "docs/plans/p.md"):
            self.reader.read_set(document)
        self.assertEqual(1, self.history.listings)

    def test_a_set_is_made_of_the_paths_assigned_to_its_adapter_only(self):
        wide = {"name": "wide", "docs": [{"kind": "brief", "glob": "docs/**/*.md"}, {"kind": "plan", "glob": "docs/**/*.md"}],
                "group": {"by": "path", "pattern": r"^(docs)/"}, "units": {"kind": "files", "doc": "plan"},
                "done": {"rule": "status", "statuses": ["done"]}}
        reader = AdapterReader(os.path.join(self.base, "no-presets"), self.project, SimpleNamespace(load=lambda: {"adapters": [HEADINGS, wide]}),
                               self.history)
        self.write("docs/plans/p.md", self.PLAN % "P")
        self.write("docs/notes/n.md", "# Note\n")
        self.commit("docs")
        name, reading = reader.read_set("docs/notes/n.md")
        self.assertEqual(("wide", ("docs/notes/n.md",)), (name, reading.docs))

    def test_a_listing_that_fails_is_a_missing_line_of_the_reading(self):
        broken = SimpleNamespace(files=lambda: (_ for _ in ()).throw(EstimateError("git ls-files failed: bad")))
        reader = AdapterReader(os.path.join(self.base, "no-presets"), self.project, SimpleNamespace(load=lambda: {"adapters": [HEADINGS]}), broken)
        self.write("docs/plans/p.md", self.PLAN % "P")
        reading = reader.read_set("docs/plans/p.md")[1]
        self.assertEqual(["p"], [unit.key for unit in reading.units])
        self.assertIn("git ls-files failed: bad", reading.missing)

    def test_the_fallback_reads_the_document_alone_and_a_profile_with_no_units_counts_zero_tasks(self):
        self.write("docs/a-tasks.md", "## Tasks\n- [x] a\n")
        self.write("docs/plans/empty.md", "# Nothing\n")
        name, reading = self.reader.read_set("docs/a-tasks.md")
        self.assertEqual(("harness-goodies", ("docs/a-tasks.md",)), (name, reading.docs))
        reading = self.reader.read_set("docs/plans/empty.md")[1]
        self.assertEqual((0, 0), (reading.task_count, reading.completed))


class ProjectReadTextTest(ProjectTestCase):
    def test_project_read_text(self):
        self.write("docs/a.md", "héllo\n")
        project = Project(self.root, run_process)
        self.assertEqual("héllo\n", project.read_text("docs/a.md"))

    def test_an_absolute_stored_path_outside_the_project_is_read_and_a_missing_one_is_an_error(self):
        outside = os.path.join(self.base, "outside.md")
        with open(outside, "w", encoding="utf-8") as handle:
            handle.write("x")
        project = Project(self.root, run_process)
        self.assertEqual("x", project.read_text(outside))
        with self.assertRaisesRegex(EstimateError, "cannot read nope.md"):
            project.read_text("nope.md")


if __name__ == "__main__":
    unittest.main()
