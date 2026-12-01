"""`doc-stats <file.md>` (C3) on the two real task formats: plan-maker's `## Task breakdown` (phases as `### Phase`, one checkbox per
`#### Task`) and create-tasks' `## Task Breakdown` (a `### Dependency graph`, checkbox tasks with `- Layer · 2.0h` sub-bullets).
Phases, tasks and units come from the Python task-section parser (`estimation/task_section.py`)."""
import os
import unittest

from tests.support import EXIT_OK, EXIT_RUNTIME_ERROR, ProjectTestCase

PLAN_MAKER_PLAN = """# Export — Plan

## Task breakdown

### Phase 1 — Walking skeleton
> **Releasable**: after this phase

#### Task 1.1 — Invoice model
- [x] **File**: [src/invoice.py](src/invoice.py)
- **Depends on**: nothing
- **Description**:
  - `Invoice` holds the lines

#### Task 1.2 — PDF renderer
- [ ] **File**: [src/pdf.py](src/pdf.py)
- **Depends on**: Task 1.1

### Final Phase — Verification & Documentation

#### Task 2.1 — Final verification & documentation update
- [ ] **File**: N/A (agent task)
- **Depends on**: all prior tasks
"""

CREATE_TASKS_FILE = """# EXP · Export — Task Breakdown

## References

- **Plan:** [export-team-plan.md](./export-team-plan.md)

## Task Breakdown

### Dependency graph

```mermaid
flowchart LR
  K1([K1 · align])
```

### Phase 0 · Kickoff *(prerequisite)*
- [x] **K1** — Agree the Contracts with the team #team
    - — · 1.0h
    - completes C1
    - Tests

### Phase 1 · Core export *(the walking skeleton)*
- [x] **BE-1** — Store the invoice set #backend-role
    - Entity · 8.0h
    - needs K1 · completes C1
    - Tests
        - #unit_test — `test_store` — keeps the set
- [ ] **T-1** — e2e: export → open #tester-role
    - — · 2.5h
    - needs BE-1 · completes S1
"""

FLAT_DONE = """## Tasks
- [x] Parse the input · 1h
- [x] Print the report · 0.5h
"""

NO_SECTION = """# Brief
## Goal
- [ ] not a task
"""


COUNT_KEYS = ("phases", "tasks", "completed", "estimatedHours", "missing")


def counts_of(stats):
    return {key: stats[key] for key in COUNT_KEYS}


class DocStatsTest(ProjectTestCase):
    def stats(self, relative, text, *options, cwd=None):
        self.write(relative, text)
        result = self.run_estimate("doc-stats", relative if cwd is None else os.path.relpath(self.path(relative), cwd),
                                   *options, cwd=cwd)
        self.assertEqual(EXIT_OK, result.code, result.err)
        return result.json

    def test_a_plan_maker_plan_has_phases_and_tasks_but_no_hours(self):
        stats = self.stats("docs/export-plan.md", PLAN_MAKER_PLAN)
        # 2 phases; checkboxes 1 + 1 + 1 = 3, one ticked; no `· <n>h` line.
        self.assertEqual({"phases": 2, "tasks": 3, "completed": 1, "estimatedHours": None,
                          "missing": ["estimatedHours: no task line ends with '· <hours>h'"]}, counts_of(stats))

    def test_a_create_tasks_file_sums_its_hours_and_skips_the_graph_heading(self):
        stats = self.stats("docs/export-tasks.md", CREATE_TASKS_FILE)
        # Phases 0 and 1 (the graph heading holds no task); 3 tasks, 2 ticked; hours 1.0 + 8.0 + 2.5 = 11.5.
        self.assertEqual({"phases": 2, "tasks": 3, "completed": 2, "estimatedHours": 11.5, "missing": []}, counts_of(stats))

    def test_a_fully_ticked_flat_list_counts_with_null_phases(self):
        stats = self.stats("tasks.md", FLAT_DONE)
        # No ### heading; 2 tasks, both ticked; 1 + 0.5 = 1.5 hours.
        self.assertEqual({"phases": None, "tasks": 2, "completed": 2, "estimatedHours": 1.5,
                          "missing": ["phases: a flat task list (no ### phase headings)"]}, counts_of(stats))

    def test_a_doc_without_a_task_section_reports_why_the_counts_are_missing(self):
        stats = self.stats("brief.md", NO_SECTION)
        self.assertEqual((None, None, None), (stats["phases"], stats["tasks"], stats["completed"]))
        self.assertEqual(["no task section (## Tasks, ## Task breakdown)",
                          "estimatedHours: no task line ends with '· <hours>h'"], stats["missing"])
        self.assertEqual(([], False), (stats["units"], stats["started"]))

    def test_an_empty_task_section_is_reported(self):
        stats = self.stats("tasks.md", "## Tasks\n\nNothing yet.\n")
        self.assertEqual((None, None, None), (stats["phases"], stats["tasks"], stats["completed"]))
        self.assertEqual("task section holds no tasks", stats["missing"][0])

    def test_any_markdown_file_falls_back_to_the_task_section(self):
        stats = self.stats("notes/whatever.md", FLAT_DONE)
        self.assertEqual(("harness-goodies", 2), (stats["adapter"], stats["tasks"]))

    def test_the_new_keys_describe_the_adapter_the_set_the_units_and_the_hours_source(self):
        stats = self.stats("docs/export-plan.md", PLAN_MAKER_PLAN)
        self.assertEqual(("harness-goodies", ["docs/export-plan.md"], "doc"), (stats["adapter"], stats["set"], stats["hoursSource"]))
        self.assertEqual([{"id": "1.1", "key": "1.1", "title": "Invoice model", "done": True, "hours": None},
                          {"id": "1.2", "key": "1.2", "title": "PDF renderer", "done": False, "hours": None},
                          {"id": "2.1", "key": "2.1", "title": "Final verification & documentation update", "done": False,
                           "hours": None}], stats["units"])

    def test_create_tasks_units_in_one_phase_each_get_their_own_hours(self):
        stats = self.stats("docs/export-tasks.md", CREATE_TASKS_FILE)
        self.assertEqual([("1", 1.0), ("BE-1", 8.0), ("T-1", 2.5)], [(unit["id"], unit["hours"]) for unit in stats["units"]])

    def test_doc_stats_started_is_true_when_a_task_is_ticked(self):
        self.assertTrue(self.stats("a-tasks.md", FLAT_DONE)["started"])
        self.assertFalse(self.stats("b-tasks.md", "## Tasks\n- [ ] a\n- [ ] b\n")["started"])

    def test_the_path_is_relative_to_the_working_folder(self):
        os.makedirs(self.path("src"))
        stats = self.stats("docs/export-tasks.md", CREATE_TASKS_FILE, cwd=self.path("src"))
        self.assertEqual(3, stats["tasks"])

    def test_a_missing_doc_is_a_runtime_error(self):
        self.assert_error(self.run_estimate("doc-stats", "nope.md"), EXIT_RUNTIME_ERROR, "nope.md")


class ToolkitDocStatsTest(ProjectTestCase):
    def stats(self, doc):
        result = self.run_estimate("doc-stats", doc)
        self.assertEqual(EXIT_OK, result.code, result.err)
        return result.json

    def test_doc_stats_of_a_ticket_reads_the_whole_set(self):
        self.install("mattpocock")
        stats = self.stats(".scratch/parser/issues/02-grammar.md")
        self.assertEqual("mattpocock", stats["adapter"])
        self.assertEqual(4, stats["tasks"])
        self.assertEqual(3, stats["completed"])
        self.assertTrue(stats["started"])
        self.assertEqual("estimate", stats["hoursSource"])
        self.assertIn(".scratch/parser/spec.md", stats["set"])
        self.assertEqual(len(stats["set"]), len(set(stats["set"])))
        self.assertEqual(["01", "02", "03", "04"], [unit["id"] for unit in stats["units"]])

    def test_doc_stats_of_a_ticket_is_the_same_whichever_document_is_given(self):
        self.install("mattpocock")
        self.assertEqual(self.stats(".scratch/parser/spec.md"), self.stats(".scratch/parser/issues/04-done.md"))

    def test_doc_stats_of_an_own_format_brief_still_reads_only_that_document(self):
        self.write("docs/export-tasks.md", CREATE_TASKS_FILE)
        self.write("docs/export-brief.md", "# Feature Brief: Export\n")
        stats = self.stats("docs/export-tasks.md")
        self.assertEqual((["docs/export-tasks.md"], "harness-goodies", "doc"), (stats["set"], stats["adapter"], stats["hoursSource"]))

    def test_a_plan_without_units_counts_zero_tasks_where_the_own_format_says_null(self):
        self.install("superpowers")
        self.write("docs/superpowers/plans/2026-12-02-empty.md", "# Empty\n")
        stats = self.stats("docs/superpowers/plans/2026-12-02-empty.md")
        self.assertEqual((0, 0, []), (stats["tasks"], stats["completed"], stats["units"]))

    def test_a_brief_that_two_plans_cite_is_read_alone_and_the_ambiguity_is_named(self):
        self.install("superpowers")
        spec = "docs/superpowers/specs/2026-12-01-parser-design.md"
        other = "docs/superpowers/plans/2026-12-02-other.md"
        self.write(other, "# Other\n\n**Spec:** %s\n\n### Task 1: Other\n" % spec)
        stats = self.stats(spec)
        self.assertEqual(([spec], None, None, []), (stats["set"], stats["tasks"], stats["completed"], stats["units"]))
        self.assertEqual(1, len(stats["missing"]), stats["missing"])
        self.assertIn("cited by several plans", stats["missing"][0])
        self.assertEqual([other, spec], self.stats(other)["set"])

    def test_started_flag_follows_done_units(self):
        self.install("superpowers")
        plan = "docs/superpowers/plans/2026-12-01-parser.md"
        self.assertFalse(self.stats(plan)["started"])
        self.install("mattpocock")
        self.assertTrue(self.stats(".scratch/parser/issues/01-tokenizer.md")["started"])


if __name__ == "__main__":
    unittest.main()
