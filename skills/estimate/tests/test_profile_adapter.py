"""The profile engine: a `Profile` read into feature sets (matching, grouping by path or by a header link) and into a `Reading` (task
units with normalized-title keys, done rules `boxes` and `status`, related files). Profiles here are synthetic; the presets have their
own tests."""
import os
import unittest

from estimation.adapters.base import HoursSource
from estimation.adapters.markdown import LINE_SCAN_LIMIT
from estimation.adapters.profile_adapter import TITLE_KEY_LENGTH, ProfileAdapter
from estimation.adapters.profiles import load_profiles
from estimation.environment import run_process
from estimation.project import Project
from tests.support import ProjectTestCase

NO_PRESETS = "/nonexistent-presets"
HEADINGS = {
    "name": "plans",
    "docs": [{"kind": "brief", "glob": "docs/specs/*.md"}, {"kind": "plan", "glob": "docs/plans/*.md"}],
    "group": {"by": "header-link", "pattern": r"^\*\*Spec:\*\*\s*(.+)$"},
    "units": {"kind": "headings", "doc": "plan", "pattern": r"^### Task (\S+?):\s*(.*)$"},
    "done": {"rule": "boxes"},
    "files": {"pattern": r"^- (?:Create|Modify|Test): `([^`:]+)"},
}
FILES = {
    "name": "tickets",
    "docs": [{"kind": "brief", "glob": ".scratch/*/spec.md"}, {"kind": "plan", "glob": ".scratch/*/issues/*.md"}],
    "group": {"by": "path", "pattern": r"^(\.scratch/[^/]+)/"},
    "units": {"kind": "files", "doc": "plan", "exclude_status": ["wontfix"],
              "exclude_pattern": r"^\s*(?:\*\*)?Type:(?:\*\*)?\s*(research|prototype|grilling|task)\b"},
    "done": {"rule": "status", "statuses": ["resolved", "closed", "done"]},
}

PLAN = """# Parser Implementation Plan

**Spec:** docs/specs/parser-design.md

### Task 1: Tokenizer

**Files:**
- Create: `src/tokens.py`
- Test: `tests/test_tokens.py`

- [x] **Step 1: Write the failing test**
- [x] **Step 2: Implement**

### Task 2: Parser

**Files:**
- Modify: `src/tokens.py`

- [x] **Step 1: Write the failing test**
- [ ] **Step 2: Implement**
"""


def ticket(title, status="ready-for-agent", extra=""):
    return "# %s\n\n**Status:** %s\n%s" % (title, status, extra)


def plan_with(*tasks):
    return "# Plan\n\n" + "".join("### Task %d: %s\n\n- [ ] **Step 1**\n\n" % (number, title) for number, title in tasks)


class EngineTestCase(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.project = Project(self.root, run_process)

    @staticmethod
    def adapter(raw):
        loaded = load_profiles(NO_PRESETS, [raw])
        assert not loaded.warnings, loaded.warnings
        return ProfileAdapter(loaded.profiles[0])

    def outside(self, text):
        """A file outside the project holding `text`; returns its path."""
        path = os.path.join(self.base, "outside.md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def read(self, adapter, **documents):
        """Writes `documents` ({project-relative path: text}) and reads them as one set."""
        paths = []
        for relative, text in documents.items():
            self.write(relative, text)
            paths.append(relative)
        return adapter.read(self.project, None, tuple(paths))


class HeadingUnitsTest(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.adapter_ = self.adapter(HEADINGS)

    def units(self, text):
        self.write("docs/plans/p.md", text)
        return self.adapter_.read(self.project, None, ("docs/plans/p.md",)).units

    def test_headings_units_done_only_when_all_boxes_ticked(self):
        units = self.units(PLAN)
        self.assertEqual([("1", "Tokenizer", True), ("2", "Parser", False)], [(unit.id, unit.title, unit.done) for unit in units])

    def test_heading_without_boxes_is_not_done(self):
        self.assertEqual([False], [unit.done for unit in self.units("### Task 1: Bare\n\nNo steps yet.\n")])

    def test_fenced_boxes_and_headings_are_ignored(self):
        text = ("### Task 1: Real\n\n- [x] **Step 1**\n\n````markdown\n### Task 9: Sample\n\n- [ ] **Step 1: not real**\n```text\n"
                "nested\n```\n````\n\n### Task 2: Other\n\n- [ ] **Step 1**\n")
        units = self.units(text)
        self.assertEqual([("1", True), ("2", False)], [(unit.id, unit.done) for unit in units])

    def test_boxes_after_a_heading_of_the_same_or_higher_level_belong_to_no_unit(self):
        text = "### Task 1: One\n\n- [x] a\n\n#### Detail\n\n- [x] b\n\n## Notes\n\n- [ ] later\n\n### Other heading\n\n- [ ] more\n"
        self.assertEqual([True], [unit.done for unit in self.units(text)])

    def test_a_heading_that_does_not_match_the_pattern_is_not_a_unit(self):
        self.assertEqual([], list(self.units("## Overview\n\n- [x] a\n\n### Not a task\n\n- [x] b\n")))

    def test_a_units_pattern_without_groups_takes_id_and_title_from_the_heading_text(self):
        raw = dict(HEADINGS, units={"kind": "headings", "doc": "plan", "pattern": r"^### Step .*$"})
        self.write("docs/plans/p.md", "### Step one\n- [x] a\n\n### Step two\n- [ ] b\n")
        units = self.adapter(raw).read(self.project, None, ("docs/plans/p.md",)).units
        self.assertEqual([("Step one", "Step one", True), ("Step two", "Step two", False)],
                         [(unit.id, unit.title, unit.done) for unit in units])

    def test_unit_key_is_the_normalized_title_and_survives_an_inserted_task(self):
        before = self.units(plan_with((1, "Add   Parser"), (2, "Wire the CLI")))
        after = self.units(plan_with((1, "Brand new"), (2, "Add Parser"), (3, "Wire the CLI")))
        self.assertEqual(["add parser", "wire the cli"], [unit.key for unit in before])
        self.assertEqual(["brand new", "add parser", "wire the cli"], [unit.key for unit in after])

    def test_a_long_title_is_cut_to_the_key_length(self):
        (unit,) = self.units("### Task 1: %s\n- [ ] a\n" % ("X" * (TITLE_KEY_LENGTH * 2)))
        self.assertEqual("x" * TITLE_KEY_LENGTH, unit.key)

    def test_duplicate_titles_get_numbered_keys(self):
        units = self.units(plan_with((1, "Same"), (2, "same"), (3, "Same")))
        self.assertEqual(["same", "same-2", "same-3"], [unit.key for unit in units])

    def test_inserting_a_duplicate_title_never_takes_the_key_of_another_unit(self):
        before = self.units(plan_with((1, "Build"), (2, "Build-2")))
        after = self.units(plan_with((1, "Build"), (2, "Build"), (3, "Build-2")))
        self.assertEqual(["build", "build-2"], [unit.key for unit in before])
        self.assertEqual(["build", "build-3", "build-2"], [unit.key for unit in after])

    def test_a_unit_heading_nested_in_another_unit_is_its_own_unit_and_counts_for_the_outer_one(self):
        raw = dict(HEADINGS, units={"kind": "headings", "doc": "plan", "pattern": r"^#{3,4} Task (\S+): (.*)$"})
        self.write("docs/plans/p.md", "### Task 1: Outer\n\n- [x] a\n\n#### Task 1a: Inner\n\n- [ ] b\n\n### Task 2: Next\n\n- [x] c\n")
        units = self.adapter(raw).read(self.project, None, ("docs/plans/p.md",)).units
        self.assertEqual([("1", False), ("1a", False), ("2", True)], [(unit.id, unit.done) for unit in units])

    def test_a_marker_glued_to_a_word_is_not_a_checkbox(self):
        self.assertEqual([False], [unit.done for unit in self.units("### Task 1: A\n\n- [x]ylophone\n")])

    def test_an_indented_heading_ends_the_block(self):
        text = "### Task 1: A\n\n- [x] a\n\n   ## Notes\n\n- [ ] later\n"
        self.assertEqual([True], [unit.done for unit in self.units(text)])

    def test_ordered_list_checkboxes_count_like_bullets(self):
        self.assertEqual([False], [unit.done for unit in self.units("### Task 1: A\n\n- [x] a\n1. [ ] b\n2) [x] c\n")])

    def test_an_empty_heading_ends_the_block(self):
        text = "### Task 1: A\n\n- [x] a\n\n###\n\n- [ ] later\n"
        self.assertEqual([True], [unit.done for unit in self.units(text)])

    def test_line_scan_limit_cuts_long_lines(self):
        prefix = "### Task 1: "
        (unit,) = self.units("%s%s\n- [ ] a\n" % (prefix, "x" * (LINE_SCAN_LIMIT * 2)))
        self.assertEqual(LINE_SCAN_LIMIT - len(prefix), len(unit.title))

    def test_an_unclosed_fence_that_hides_later_tasks_is_a_missing_line(self):
        self.write("docs/plans/p.md", "# P\n\n### Task 1: A\n\n- [x] a\n\n```text\nsample\n\n### Task 2: B\n\n- [ ] b\n")
        reading = self.adapter_.read(self.project, None, ("docs/plans/p.md",))
        self.assertEqual(["1"], [unit.id for unit in reading.units])
        self.assertEqual(("docs/plans/p.md: an unclosed code fence from line 7 hides the rest of the document",), reading.missing)

    def test_a_plan_that_is_read_completely_is_complete(self):
        self.write("docs/plans/p.md", PLAN)
        self.assertTrue(self.adapter_.read(self.project, None, ("docs/plans/p.md",)).complete)

    def test_a_plan_that_cannot_be_read_makes_the_reading_incomplete(self):
        self.write("docs/plans/p.md", PLAN)
        reading = self.adapter_.read(self.project, None, ("docs/plans/p.md", "docs/plans/gone.md"))
        self.assertFalse(reading.complete)
        self.assertEqual(1, len(reading.missing))

    def test_the_same_task_id_in_two_plans_keeps_two_units(self):
        self.write("docs/plans/a.md", plan_with((1, "Alpha")))
        self.write("docs/plans/b.md", plan_with((1, "Beta")))
        reading = self.adapter_.read(self.project, None, ("docs/plans/a.md", "docs/plans/b.md"))
        self.assertEqual([("1", "alpha"), ("1", "beta")], [(unit.id, unit.key) for unit in reading.units])

    def test_hours_are_none_and_source_is_estimate(self):
        self.write("docs/plans/p.md", PLAN)
        reading = self.adapter_.read(self.project, None, ("docs/plans/p.md",))
        self.assertEqual([None, None], [unit.hours for unit in reading.units])
        self.assertEqual((HoursSource.ESTIMATE, None, None, 1, "plans"),
                         (reading.hours_source, reading.doc_hours, reading.phases, reading.completed, reading.adapter))
        self.assertEqual(((), ()), (reading.commits, reading.candidates))

    def test_related_files_come_from_the_files_pattern_of_the_plan_without_duplicates_or_unsafe_paths(self):
        text = ("### Task 1: A\n\n- Create: `src/a.py`\n- Test: `tests/test_a.py`\n- Modify: `src/a.py`\n- Modify: `../outside.py`\n"
                "- Modify: `/etc/passwd`\n\n```\n- Create: `sample.py`\n```\n")
        self.write("docs/plans/p.md", text)
        reading = self.adapter_.read(self.project, None, ("docs/plans/p.md",))
        self.assertEqual(("src/a.py", "tests/test_a.py"), reading.files)

    def test_a_related_file_that_resolves_outside_the_project_through_a_link_is_not_related(self):
        elsewhere = os.path.join(self.base, "elsewhere")
        os.makedirs(elsewhere)
        os.symlink(elsewhere, self.path("link"))
        self.write("docs/plans/p.md", "### Task 1: A\n\n- Modify: `link/x.py`\n- Modify: `src/ok.py`\n")
        self.assertEqual(("src/ok.py",), self.adapter_.read(self.project, None, ("docs/plans/p.md",)).files)

    def test_a_files_pattern_that_matches_without_capturing_names_no_file(self):
        adapter = self.adapter(dict(HEADINGS, files={"pattern": r"^- (?:Create: `([^`:]+)`|Skip)"}))
        self.write("docs/plans/p.md", "### Task 1: A\n\n- Skip\n- Create: `src/a.py`\n")
        self.assertEqual(("src/a.py",), adapter.read(self.project, None, ("docs/plans/p.md",)).files)

    def test_a_related_file_with_a_nul_character_names_no_file_and_does_not_stop_the_reading(self):
        self.write("docs/plans/p.md", "### Task 1: A\n\n- Modify: `a\x00b.py`\n- Modify: `src/ok.py`\n")
        reading = self.adapter_.read(self.project, None, ("docs/plans/p.md",))
        self.assertEqual((("src/ok.py",), 1), (reading.files, len(reading.units)))

    def test_a_related_file_path_with_a_parent_component_names_no_file(self):
        self.write("docs/plans/p.md", "### Task 1: A\n\n- Modify: `a/../b.py`\n- Modify: `src/ok.py`\n")
        self.assertEqual(("src/ok.py",), self.adapter_.read(self.project, None, ("docs/plans/p.md",)).files)


class FileUnitsTest(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.adapter_ = self.adapter(FILES)

    def test_files_units_id_from_number_prefix(self):
        reading = self.read(self.adapter_, **{".scratch/f/issues/03-write-parser.md": ticket("Write the parser")})
        (unit,) = reading.units
        self.assertEqual(("03", "write the parser", "Write the parser"), (unit.id, unit.key, unit.title))

    def test_ticket_without_number_prefix_uses_the_file_stem(self):
        reading = self.read(self.adapter_, **{".scratch/f/issues/parser-work.md": "No heading here.\n"})
        (unit,) = reading.units
        self.assertEqual(("parser-work", "parser-work"), (unit.id, unit.title))

    def test_status_resolved_closed_or_done_counts_as_done_bold_or_plain(self):
        reading = self.read(self.adapter_, **{
            ".scratch/f/issues/01-a.md": "# A\n\n**Status:** resolved\n",
            ".scratch/f/issues/02-b.md": "# B\n\nStatus: closed\n",
            ".scratch/f/issues/03-c.md": "# C\n\n**Status**: done\n",
            ".scratch/f/issues/04-d.md": "# D\n\n**Status:** ready-for-agent\n",
            ".scratch/f/issues/05-e.md": "# E\n\nno status line\n"})
        self.assertEqual([True, True, True, False, False], [unit.done for unit in reading.units])

    def test_ticked_boxes_close_a_ticket_whatever_its_status(self):
        reading = self.read(self.adapter_, **{
            ".scratch/f/issues/01-a.md": ticket("A", extra="\n- [x] one\n- [x] two\n"),
            ".scratch/f/issues/02-b.md": ticket("B", extra="\n- [x] one\n- [ ] two\n")})
        self.assertEqual([True, False], [unit.done for unit in reading.units])

    def test_wontfix_ticket_is_not_a_unit(self):
        reading = self.read(self.adapter_, **{".scratch/f/issues/01-a.md": ticket("A"),
                                              ".scratch/f/issues/02-b.md": ticket("B", "wontfix")})
        self.assertEqual((["A"], (".scratch/f/issues/01-a.md",)), ([unit.title for unit in reading.units], reading.plan_docs))

    def test_duplicate_ticket_titles_get_numbered_keys(self):
        reading = self.read(self.adapter_, **{".scratch/f/issues/01-a.md": ticket("Same"), ".scratch/f/issues/02-b.md": ticket("Same")})
        self.assertEqual(["same", "same-2"], [unit.key for unit in reading.units])

    def test_tickets_are_ordered_by_their_number_not_as_text(self):
        reading = self.read(self.adapter_, **{".scratch/f/issues/10-b.md": ticket("Ten"), ".scratch/f/issues/9-a.md": ticket("Nine"),
                                              ".scratch/f/issues/100-c.md": ticket("Hundred"), ".scratch/f/issues/notes.md": ticket("Loose")})
        self.assertEqual(["Nine", "Ten", "Hundred", "Loose"], [unit.title for unit in reading.units])
        self.assertEqual(".scratch/f/issues/9-a.md", reading.plan_docs[0])

    def test_a_ticket_that_cannot_be_read_makes_the_reading_incomplete_and_an_excluded_one_does_not(self):
        self.write(".scratch/f/issues/01-a.md", ticket("A"))
        self.write(".scratch/f/issues/02-w.md", ticket("W", "wontfix"))
        self.assertTrue(self.adapter_.read(self.project, None, (".scratch/f/issues/01-a.md", ".scratch/f/issues/02-w.md")).complete)
        self.assertFalse(self.adapter_.read(self.project, None, (".scratch/f/issues/01-a.md", ".scratch/f/issues/03-gone.md")).complete)

    def test_a_brief_among_the_documents_is_never_a_unit_or_a_plan_doc(self):
        reading = self.read(self.adapter_, **{".scratch/f/spec.md": "# Spec\n- [ ] not a unit\n", ".scratch/f/issues/01-a.md": ticket("A")})
        self.assertEqual((["A"], (".scratch/f/issues/01-a.md",)), ([unit.title for unit in reading.units], reading.plan_docs))
        self.assertEqual((".scratch/f/issues/01-a.md", ".scratch/f/spec.md"), reading.docs)

    def test_unreadable_document_is_a_missing_line_not_an_exception(self):
        self.write(".scratch/f/issues/01-a.md", ticket("A"))
        reading = self.adapter_.read(self.project, None, (".scratch/f/issues/01-a.md", ".scratch/f/issues/02-gone.md"))
        self.assertEqual(["A"], [unit.title for unit in reading.units])
        self.assertEqual(1, len(reading.missing))
        self.assertIn("cannot read .scratch/f/issues/02-gone.md", reading.missing[0])

    def test_a_document_that_resolves_outside_the_project_is_not_read(self):
        outside = self.outside(ticket("Outside"))
        os.makedirs(self.path(".scratch/f/issues"))
        os.symlink(outside, self.path(".scratch/f/issues/01-link.md"))
        reading = self.adapter_.read(self.project, None, (".scratch/f/issues/01-link.md",))
        self.assertEqual(([], 1), (list(reading.units), len(reading.missing)))
        self.assertIn("outside the project", reading.missing[0])

    def test_a_brief_that_cannot_be_read_is_reported_by_read(self):
        self.write(".scratch/f/issues/01-a.md", ticket("A"))
        reading = self.adapter_.read(self.project, None, (".scratch/f/issues/01-a.md", ".scratch/f/spec.md"))
        self.assertEqual((["A"], 1), ([unit.title for unit in reading.units], len(reading.missing)))
        self.assertIn("cannot read .scratch/f/spec.md", reading.missing[0])

    def test_an_absolute_document_path_is_never_read(self):
        reading = self.adapter_.read(self.project, None, (self.outside(ticket("Outside")),))
        self.assertEqual(([], 1), (list(reading.units), len(reading.missing)))
        self.assertIn("resolves outside the project root", reading.missing[0])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs named pipes")
    def test_a_pipe_is_reported_not_read(self):
        os.makedirs(self.path(".scratch/f/issues"))
        os.mkfifo(self.path(".scratch/f/issues/01-pipe.md"))
        reading = self.adapter_.read(self.project, None, (".scratch/f/issues/01-pipe.md",))
        self.assertEqual(([], (".scratch/f/issues/01-pipe.md: not a regular file",)), (list(reading.units), reading.missing))

    def test_a_status_is_compared_in_full_so_multiword_statuses_work_and_prefixes_do_not_match(self):
        adapter = self.adapter(dict(FILES, done={"rule": "status", "statuses": ["ready for review", "done"]}))
        reading = self.read(adapter, **{".scratch/f/issues/01-a.md": "# A\n\nStatus: **Ready  for Review**\n",
                                        ".scratch/f/issues/02-b.md": "# B\n\nStatus: done pending review\n",
                                        ".scratch/f/issues/03-c.md": "# C\n\nStatus: done\n"})
        self.assertEqual([True, False, True], [unit.done for unit in reading.units])

    def test_a_status_with_trailing_whitespace_is_still_a_status(self):
        reading = self.read(self.adapter_, **{".scratch/f/issues/01-a.md": "# A\n\nStatus: **Done**\t\n",
                                              ".scratch/f/issues/02-b.md": "# B\n\n**Status:** **wontfix**\t\n"})
        self.assertEqual([("A", True)], [(unit.title, unit.done) for unit in reading.units])

    def test_an_indented_level_one_heading_is_the_title(self):
        (unit,) = self.read(self.adapter_, **{".scratch/f/issues/01-a.md": "  # Write the parser\n\n**Status:** ready-for-agent\n"}).units
        self.assertEqual("Write the parser", unit.title)


class MatchingTest(unittest.TestCase):
    def setUp(self):
        self.adapter = EngineTestCase.adapter(FILES)

    def test_glob_does_not_match_other_or_nested_folders(self):
        matched = [path for path in (".scratch/f/spec.md", ".scratch/f/issues/01-a.md", ".scratch/f/issues/sub/01-a.md",
                                     ".scratch/f/notes.md", ".scratch/f/other/spec.md", "docs/spec.md", ".scratch/spec.md")
                   if self.adapter.matches(path)]
        self.assertEqual([".scratch/f/spec.md", ".scratch/f/issues/01-a.md"], matched)

    def test_roots_are_the_folders_before_the_first_wildcard(self):
        self.assertEqual((".scratch",), self.adapter.roots())
        self.assertEqual(("docs/specs", "docs/plans"), EngineTestCase.adapter(HEADINGS).roots())

    def test_roots_of_a_glob_without_a_wildcard_is_its_folder(self):
        raw = dict(HEADINGS, docs=[{"kind": "brief", "glob": "docs/spec.md"}, {"kind": "plan", "glob": "docs/plans/**/*.md"}])
        self.assertEqual(("docs", "docs/plans"), EngineTestCase.adapter(raw).roots())


class PathGroupingTest(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.adapter_ = self.adapter(FILES)

    def sets(self, **documents):
        for relative, text in documents.items():
            self.write(relative, text)
        return self.adapter_.sets(self.project, list(documents))

    def test_path_grouping_joins_spec_and_tickets(self):
        result = self.sets(**{".scratch/f/spec.md": "# Spec\n", ".scratch/f/issues/01-a.md": ticket("A"),
                              ".scratch/f/issues/02-b.md": ticket("B"), ".scratch/g/spec.md": "# Other\n"})
        self.assertEqual([((".scratch/f/issues/01-a.md", ".scratch/f/issues/02-b.md", ".scratch/f/spec.md"),
                           (".scratch/f/issues/01-a.md", ".scratch/f/issues/02-b.md")),
                          ((".scratch/g/spec.md",), ())],
                         [(found.docs, found.plan_docs) for found in result.sets])
        self.assertEqual((), result.missing)

    def test_group_without_a_spec_is_a_set_keyed_by_its_folder(self):
        result = self.sets(**{".scratch/f/issues/01-a.md": ticket("A"), ".scratch/g/issues/01-b.md": ticket("B")})
        self.assertEqual([(".scratch/f/issues/01-a.md",), (".scratch/g/issues/01-b.md",)], [found.docs for found in result.sets])

    def test_tickets_matching_the_exclude_pattern_are_not_units_and_an_empty_group_is_dropped(self):
        result = self.sets(**{".scratch/w/issues/01-r.md": "# R\n\nType: research\n", ".scratch/w/issues/02-p.md": "# P\n\n**Type:** prototype\n",
                              ".scratch/m/issues/01-a.md": ticket("A"), ".scratch/m/issues/02-w.md": "# W\n\n**Type:** grilling\n"})
        self.assertEqual([(".scratch/m/issues/01-a.md",)], [found.docs for found in result.sets])
        self.assertEqual((), result.missing)

    def test_a_spec_beside_excluded_tickets_still_forms_a_set(self):
        result = self.sets(**{".scratch/m/spec.md": "# Spec\n", ".scratch/m/issues/01-a.md": ticket("A"),
                              ".scratch/m/issues/02-w.md": "# W\n\nType: research\n", ".scratch/m/issues/03-x.md": ticket("X", "wontfix")})
        (found,) = result.sets
        self.assertEqual(((".scratch/m/issues/01-a.md", ".scratch/m/spec.md"), (".scratch/m/issues/01-a.md",)),
                         (found.docs, found.plan_docs))

    def test_a_spec_beside_nothing_but_excluded_tickets_forms_a_set_of_the_spec(self):
        result = self.sets(**{".scratch/m/spec.md": "# Spec\n", ".scratch/m/issues/01-w.md": "# W\n\nType: task\n"})
        self.assertEqual([((".scratch/m/spec.md",), ())], [(found.docs, found.plan_docs) for found in result.sets])

    def test_glob_does_not_match_other_or_nested_folders_when_grouping(self):
        result = self.sets(**{".scratch/f/issues/sub/01-a.md": ticket("A"), ".scratch/f/notes.md": "x", "docs/spec.md": "x"})
        self.assertEqual(([], ()), (list(result.sets), result.missing))

    def test_an_unreadable_ticket_is_reported_in_its_set(self):
        self.write(".scratch/f/issues/01-a.md", ticket("A"))
        result = self.adapter_.sets(self.project, [".scratch/f/issues/01-a.md", ".scratch/f/issues/02-gone.md"])
        (found,) = result.sets
        self.assertEqual((".scratch/f/issues/01-a.md",), found.docs)
        self.assertEqual(1, len(found.missing))
        self.assertIn("cannot read .scratch/f/issues/02-gone.md", found.missing[0])

    def test_a_set_with_an_unreadable_ticket_is_incomplete_and_the_plan_docs_follow_the_ticket_numbers(self):
        self.write(".scratch/f/issues/9-a.md", ticket("A"))
        self.write(".scratch/f/issues/10-b.md", ticket("B"))
        whole = self.adapter_.sets(self.project, [".scratch/f/issues/10-b.md", ".scratch/f/issues/9-a.md"])
        self.assertEqual(((".scratch/f/issues/9-a.md", ".scratch/f/issues/10-b.md"), True),
                         (whole.sets[0].plan_docs, whole.sets[0].complete))
        broken = self.adapter_.sets(self.project, [".scratch/f/issues/9-a.md", ".scratch/f/issues/11-gone.md"])
        self.assertFalse(broken.sets[0].complete)

    def test_a_path_the_group_pattern_does_not_capture_is_reported_and_belongs_to_no_set(self):
        raw = dict(FILES, group={"by": "path", "pattern": r"^(\.scratch/[^/]+)/issues/0"})
        self.write(".scratch/f/issues/01-a.md", ticket("A"))
        self.write(".scratch/f/spec.md", "# Spec\n")
        result = self.adapter(raw).sets(self.project, [".scratch/f/issues/01-a.md", ".scratch/f/spec.md"])
        self.assertEqual([(".scratch/f/issues/01-a.md",)], [found.docs for found in result.sets])
        self.assertEqual(1, len(result.missing))
        self.assertIn(".scratch/f/spec.md", result.missing[0])

    def test_a_plan_without_units_and_without_a_brief_is_not_a_set_when_grouping_by_path(self):
        raw = dict(HEADINGS, group={"by": "path", "pattern": r"^docs/(?:plans|specs)/([^/]+)\.md$"})
        documents = {"docs/plans/empty.md": "# Nothing\n", "docs/plans/full.md": plan_with((1, "A")), "docs/specs/spec-only.md": "# S\n",
                     "docs/plans/with-spec.md": "# Nothing\n", "docs/specs/with-spec.md": "# S\n"}
        for relative, text in documents.items():
            self.write(relative, text)
        result = self.adapter(raw).sets(self.project, list(documents))
        self.assertEqual([("docs/plans/full.md",), ("docs/specs/spec-only.md",), ("docs/plans/with-spec.md", "docs/specs/with-spec.md")],
                         [found.docs for found in result.sets])

    def test_a_brief_that_cannot_be_read_is_left_out_of_its_set_and_reported(self):
        self.write(".scratch/f/issues/01-a.md", ticket("A"))
        os.symlink(self.outside("# Outside\n"), self.path(".scratch/f/spec.md"))
        result = self.adapter_.sets(self.project, [".scratch/f/spec.md", ".scratch/f/issues/01-a.md"])
        (found,) = result.sets
        self.assertEqual((".scratch/f/issues/01-a.md",), found.docs)
        self.assertEqual((".scratch/f/spec.md: resolves outside the project root",), found.missing)


class HeaderLinkGroupingTest(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.adapter_ = self.adapter(HEADINGS)

    def sets(self, adapter=None, **documents):
        for relative, text in documents.items():
            self.write(relative, text)
        return (adapter or self.adapter_).sets(self.project, list(documents))

    def test_header_link_joins_plan_to_spec(self):
        result = self.sets(**{"docs/specs/a.md": "# Spec\n", "docs/plans/p.md": "# P\n\n**Spec:** docs/specs/a.md\n\n### Task 1: A\n"})
        self.assertEqual([(("docs/plans/p.md", "docs/specs/a.md"), ("docs/plans/p.md",), ())],
                         [(found.docs, found.plan_docs, found.missing) for found in result.sets])
        self.assertEqual((), result.missing)

    def test_header_link_accepts_a_markdown_link(self):
        result = self.sets(**{"docs/specs/a.md": "# Spec\n", "docs/plans/p.md": "**Spec:** [the spec](../specs/a.md)\n"})
        self.assertEqual([("docs/plans/p.md", "docs/specs/a.md")], [found.docs for found in result.sets])

    def test_header_link_accepts_a_code_quoted_path(self):
        result = self.sets(**{"docs/specs/a.md": "# Spec\n", "docs/plans/p.md": "**Spec:** `docs/specs/a.md`\n"})
        self.assertEqual([("docs/plans/p.md", "docs/specs/a.md")], [found.docs for found in result.sets])

    def test_header_link_placeholder_or_none_is_skipped(self):
        for value in ("none", "N/A", "TBD", "[path to spec]", "<spec path>", "see the conversation", "-"):
            with self.subTest(value=value):
                result = self.sets(**{"docs/specs/a.md": "# Spec\n", "docs/plans/p.md": "**Spec:** %s\n" % value})
                self.assertEqual([(("docs/plans/p.md",), ("docs/plans/p.md",), ())],
                                 [(found.docs, found.plan_docs, found.missing) for found in result.sets])
                self.assertEqual((), result.missing)

    def test_a_plan_without_a_header_line_is_a_set_of_its_own(self):
        result = self.sets(**{"docs/plans/p.md": "# P\n\n### Task 1: A\n"})
        self.assertEqual([(("docs/plans/p.md",), ("docs/plans/p.md",))], [(found.docs, found.plan_docs) for found in result.sets])

    def test_a_header_line_inside_a_fence_is_not_read(self):
        text = "```\n**Spec:** docs/specs/a.md\n```\n"
        result = self.sets(**{"docs/specs/a.md": "# Spec\n", "docs/plans/p.md": text})
        self.assertEqual([("docs/plans/p.md",)], [found.docs for found in result.sets])

    def test_header_link_resolves_relative_to_the_document_first(self):
        raw = dict(HEADINGS, docs=[{"kind": "brief", "glob": "**/s.md"}, {"kind": "plan", "glob": "**/p.md"}])
        result = self.sets(self.adapter(raw), **{"s.md": "# Root spec\n", "docs/s.md": "# Docs spec\n", "docs/p.md": "**Spec:** s.md\n",
                                                  "top/p.md": "**Spec:** docs/s.md\n", "root-only/p.md": "**Spec:** s.md\n"})
        self.assertEqual([("docs/p.md", "docs/s.md"), ("docs/s.md", "top/p.md"), ("root-only/p.md", "s.md")],
                         sorted(found.docs for found in result.sets))

    def test_header_link_to_missing_spec_is_reported(self):
        result = self.sets(**{"docs/plans/p.md": "**Spec:** docs/specs/gone.md\n"})
        (found,) = result.sets
        self.assertEqual(("docs/plans/p.md",), found.docs)
        self.assertEqual(1, len(found.missing))
        self.assertIn("docs/specs/gone.md", found.missing[0])
        self.assertIn("not found", found.missing[0])
        self.assertEqual((), result.missing)

    def test_header_link_target_outside_the_project_is_refused_with_a_missing_line(self):
        outside = self.outside("# Outside\n")
        for value in ("../../../outside.md", outside):
            with self.subTest(value=value):
                result = self.sets(**{"docs/plans/p.md": "**Spec:** %s\n" % value})
                (found,) = result.sets
                self.assertEqual(("docs/plans/p.md",), found.docs)
                self.assertEqual(1, len(found.missing))
                self.assertIn("outside the project", found.missing[0])

    def test_two_plans_citing_one_spec_give_two_sets_each_with_the_spec(self):
        result = self.sets(**{"docs/specs/a.md": "# Spec\n", "docs/plans/p.md": "**Spec:** docs/specs/a.md\n",
                              "docs/plans/q.md": "**Spec:** [a](../specs/a.md)\n"})
        self.assertEqual([(("docs/plans/p.md", "docs/specs/a.md"), ("docs/plans/p.md",)),
                          (("docs/plans/q.md", "docs/specs/a.md"), ("docs/plans/q.md",))],
                         [(found.docs, found.plan_docs) for found in result.sets])

    def test_a_brief_cited_by_two_plans_is_not_a_plan_doc(self):
        self.write("docs/specs/a.md", "# Spec\n\n### Task 1: In the spec\n")
        self.write("docs/plans/p.md", "**Spec:** docs/specs/a.md\n\n### Task 1: P\n")
        self.write("docs/plans/q.md", "**Spec:** docs/specs/a.md\n\n### Task 1: Q\n")
        paths = ["docs/specs/a.md", "docs/plans/p.md", "docs/plans/q.md"]
        for found in self.adapter_.sets(self.project, paths).sets:
            reading = self.adapter_.read(self.project, None, found.docs)
            self.assertEqual((found.plan_docs, 1), (reading.plan_docs, len(reading.units)))

    def test_a_spec_that_no_plan_cites_is_not_a_set(self):
        result = self.sets(**{"docs/specs/a.md": "# Spec\n"})
        self.assertEqual(([], ()), (list(result.sets), result.missing))

    def test_an_unreadable_plan_is_reported_in_its_own_set(self):
        result = self.adapter_.sets(self.project, ["docs/plans/gone.md"])
        (found,) = result.sets
        self.assertEqual(("docs/plans/gone.md",), found.docs)
        self.assertIn("cannot read docs/plans/gone.md", found.missing[0])

    def test_a_plan_that_resolves_outside_the_project_is_no_set_and_is_reported(self):
        os.makedirs(self.path("docs/plans"))
        os.symlink(self.outside("### Task 1: Outside\n- [ ] a\n"), self.path("docs/plans/p.md"))
        result = self.adapter_.sets(self.project, ["docs/plans/p.md"])
        self.assertEqual(([], ("docs/plans/p.md: resolves outside the project root",)), (list(result.sets), result.missing))

    def test_a_citation_through_a_link_that_leaves_the_project_is_refused(self):
        os.makedirs(self.path("docs/plans"))
        os.symlink(self.base, self.path("docs/plans/link"))
        self.write("docs/specs/a.md", "# Spec\n")
        self.write("docs/plans/p.md", "**Spec:** link/../specs/a.md\n")
        (found,) = self.adapter_.sets(self.project, ["docs/specs/a.md", "docs/plans/p.md"]).sets
        self.assertEqual(("docs/plans/p.md",), found.docs)
        self.assertEqual(1, len(found.missing))

    def test_a_citation_through_a_link_that_leaves_the_project_never_attaches_a_brief_of_the_same_name(self):
        raw = dict(HEADINGS, docs=[{"kind": "brief", "glob": "docs/s.md"}, {"kind": "plan", "glob": "docs/p.md"}])
        self.write("docs/s.md", "# Spec\n")
        os.symlink(self.base, self.path("docs/linked"))
        self.write("docs/p.md", "**Spec:** linked/s.md\n")
        (found,) = self.adapter(raw).sets(self.project, ["docs/s.md", "docs/p.md"]).sets
        self.assertEqual(("docs/p.md",), found.docs)
        self.assertEqual(("docs/p.md: cited document linked/s.md lies outside the project",), found.missing)

    def test_a_citation_names_the_brief_it_resolves_to_when_a_link_folds_the_path(self):
        raw = dict(HEADINGS, docs=[{"kind": "brief", "glob": "**/a.md"}, {"kind": "plan", "glob": "**/p.md"}])
        self.write("docs/plans/specs/a.md", "# Lexical\n")
        self.write("docs/other/specs/a.md", "# Real\n")
        os.makedirs(self.path("docs/other/deep"))
        os.symlink(self.path("docs/other/deep"), self.path("docs/plans/link"))
        self.write("docs/plans/p.md", "**Spec:** link/../specs/a.md\n")
        paths = ["docs/plans/specs/a.md", "docs/other/specs/a.md", "docs/plans/p.md"]
        (found,) = self.adapter(raw).sets(self.project, paths).sets
        self.assertEqual(("docs/other/specs/a.md", "docs/plans/p.md"), found.docs)

    def test_a_citation_with_a_parent_component_inside_the_project_is_resolved(self):
        os.makedirs(self.path("docs/plans/drafts"))
        self.write("docs/specs/a.md", "# Spec\n")
        self.write("docs/plans/p.md", "**Spec:** drafts/../../specs/a.md\n")
        (found,) = self.adapter_.sets(self.project, ["docs/specs/a.md", "docs/plans/p.md"]).sets
        self.assertEqual(("docs/plans/p.md", "docs/specs/a.md"), found.docs)

    def test_an_absolute_citation_never_attaches_a_brief_of_the_same_name(self):
        raw = dict(HEADINGS, docs=[{"kind": "brief", "glob": "docs/s.md"}, {"kind": "plan", "glob": "docs/p.md"}])
        result = self.sets(self.adapter(raw), **{"docs/s.md": "# Spec\n", "docs/p.md": "**Spec:** /elsewhere/s.md\n"})
        (found,) = result.sets
        self.assertEqual(("docs/p.md",), found.docs)
        self.assertIn("outside the project", found.missing[0])

    def test_an_absolute_citation_inside_the_project_names_the_brief_by_its_project_relative_path(self):
        for value in ("%s/docs/specs/a.md", "`%s/docs/specs/a.md`", "[spec](%s/docs/specs/a.md)"):
            with self.subTest(value=value):
                result = self.sets(**{"docs/specs/a.md": "# Spec\n", "docs/plans/p.md": "**Spec:** %s\n" % (value % self.root)})
                self.assertEqual([(("docs/plans/p.md", "docs/specs/a.md"), ())], [(found.docs, found.missing) for found in result.sets])

    def test_a_citation_with_an_anchor_a_percent_escape_or_a_trailing_note_still_names_its_brief(self):
        documents = {"docs/specs/a.md": "# Spec\n", "docs/specs/parser design.md": "# Spec\n"}
        cases = {"docs/specs/a.md#goals": "docs/specs/a.md", "[goals](../specs/a.md#goals)": "docs/specs/a.md",
                 "[spec](../specs/parser%20design.md)": "docs/specs/parser design.md", "docs/specs/a.md (approved)": "docs/specs/a.md",
                 "`docs/specs/a.md`, approved": "docs/specs/a.md"}
        for value, brief in cases.items():
            with self.subTest(value=value):
                result = self.sets(**documents, **{"docs/plans/p.md": "**Spec:** %s\n" % value})
                self.assertEqual([(("docs/plans/p.md", brief), ())], [(found.docs, found.missing) for found in result.sets])

    def test_a_citation_that_holds_no_document_path_is_a_missing_line(self):
        for value in ("see docs/specs/a.md", "[top](#top)"):
            with self.subTest(value=value):
                result = self.sets(**{"docs/specs/a.md": "# Spec\n", "docs/plans/p.md": "**Spec:** %s\n" % value})
                (found,) = result.sets
                self.assertEqual(("docs/plans/p.md",), found.docs)
                self.assertEqual(["docs/plans/p.md: no document path in the citation %s" % value], list(found.missing))

    def test_an_unreadable_plan_makes_its_set_incomplete(self):
        self.write("docs/plans/p.md", "### Task 1: A\n")
        (readable,) = self.adapter_.sets(self.project, ["docs/plans/p.md"]).sets
        (broken,) = self.adapter_.sets(self.project, ["docs/plans/gone.md"]).sets
        self.assertEqual((True, False), (readable.complete, broken.complete))

    def test_a_header_pattern_whose_capture_is_absent_cites_nothing(self):
        raw = dict(HEADINGS, group={"by": "header-link", "pattern": r"^\*\*Spec:\*\*(?:\s*(.+))?$"})
        result = self.sets(self.adapter(raw), **{"docs/specs/a.md": "# Spec\n", "docs/plans/p.md": "**Spec:**\n"})
        self.assertEqual([(("docs/plans/p.md",), ())], [(found.docs, found.missing) for found in result.sets])

    def test_an_extensionless_brief_is_resolved_through_a_link_but_not_through_bare_text(self):
        raw = dict(HEADINGS, docs=[{"kind": "brief", "glob": "docs/**/README"}, {"kind": "plan", "glob": "docs/plans/*.md"}])
        linked = self.sets(self.adapter(raw), **{"docs/plans/README": "# Brief\n", "docs/plans/p.md": "**Spec:** [the brief](README)\n"})
        bare = self.sets(self.adapter(raw), **{"docs/plans/README": "# Brief\n", "docs/plans/p.md": "**Spec:** README\n"})
        self.assertEqual(([("docs/plans/README", "docs/plans/p.md")], [("docs/plans/p.md",)]),
                         ([found.docs for found in linked.sets], [found.docs for found in bare.sets]))

    def test_a_brief_that_cannot_be_read_is_left_out_of_the_set_and_reported(self):
        os.makedirs(self.path("docs/specs"))
        os.symlink(self.outside("# Outside\n"), self.path("docs/specs/a.md"))
        self.write("docs/plans/p.md", "**Spec:** docs/specs/a.md\n")
        result = self.adapter_.sets(self.project, ["docs/specs/a.md", "docs/plans/p.md"])
        (found,) = result.sets
        self.assertEqual(("docs/plans/p.md",), found.docs)
        self.assertTrue(any("docs/specs/a.md: resolves outside the project root" == line for line in result.missing))

    def test_an_angle_bracketed_link_may_hold_a_space(self):
        result = self.sets(**{"docs/specs/parser design.md": "# Spec\n", "docs/plans/p.md": "**Spec:** [the spec](<../specs/parser design.md>)\n"})
        self.assertEqual([("docs/plans/p.md", "docs/specs/parser design.md")], [found.docs for found in result.sets])

    def test_an_unreadable_brief_is_not_replaced_by_another_one_of_the_same_name(self):
        raw = dict(HEADINGS, docs=[{"kind": "brief", "glob": "**/s.md"}, {"kind": "plan", "glob": "**/p.md"}])
        os.makedirs(self.path("docs"))
        os.symlink(self.outside("# Outside\n"), self.path("docs/s.md"))
        self.write("s.md", "# Root spec\n")
        self.write("docs/p.md", "**Spec:** s.md\n")
        result = self.adapter(raw).sets(self.project, ["s.md", "docs/s.md", "docs/p.md"])
        (found,) = result.sets
        self.assertEqual(("docs/p.md",), found.docs)
        self.assertEqual(("docs/p.md: cited document s.md lies outside the project",), found.missing)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs named pipes")
    def test_a_cited_brief_that_is_not_a_regular_file_is_left_out_and_reported(self):
        os.makedirs(self.path("docs/specs"))
        os.mkfifo(self.path("docs/specs/a.md"))
        self.write("docs/plans/p.md", "**Spec:** docs/specs/a.md\n")
        result = self.adapter_.sets(self.project, ["docs/specs/a.md", "docs/plans/p.md"])
        (found,) = result.sets
        self.assertEqual((("docs/plans/p.md",), ("docs/plans/p.md: cited document docs/specs/a.md cannot be read",)),
                         (found.docs, found.missing))
        self.assertEqual(("docs/specs/a.md: not a regular file",), result.missing)

    def test_a_link_destination_may_hold_balanced_parentheses(self):
        result = self.sets(**{"docs/specs/spec(v2).md": "# Spec\n", "docs/plans/p.md": "**Spec:** [Spec](../specs/spec(v2).md)\n"})
        self.assertEqual([("docs/plans/p.md", "docs/specs/spec(v2).md")], [found.docs for found in result.sets])


if __name__ == "__main__":
    unittest.main()
