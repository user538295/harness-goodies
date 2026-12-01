"""The adapter layer: the `harness-goodies` adapter reads a planning document into a `Reading` (units with ids, titles, done flags and
hours; counts; the hours the document carries) and groups the planning documents of a project into feature sets; the registry
hands out the adapter of a path; `Project.read_text` reads a stored path."""
import os
import unittest

from estimation.adapters import Registry
from estimation.adapters.base import HoursSource
from estimation.adapters.harness_goodies import HarnessGoodiesAdapter
from estimation.environment import run_process
from estimation.errors import EstimateError
from estimation.project import Project
from tests.support import ProjectTestCase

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
