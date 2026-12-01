"""`find-sets`: every planning-doc set of the project (briefs, team plans, plans and task files grouped by folder and stem, by
front-matter links and by a shared first heading, never by links in the text) and whether its task list is all ticked. Inside git
the docs are the tracked and untracked-not-ignored files; outside git a walk that skips hidden and dependency folders. Counts come
from the Python task-section parser."""
import json
import os
import unittest
from types import SimpleNamespace

from estimation.adapters import Registry
from estimation.adapters.base import SetsResult
from estimation.adapters.harness_goodies import HarnessGoodiesAdapter
from estimation.adapters.profile_adapter import ProfileAdapter
from estimation.adapters.profiles import load_profiles
from estimation.doc_sets import doc_sets, listed
from estimation.environment import run_process
from estimation.git_history import GitHistory
from estimation.project import Project
from tests.support import DEFAULT_SCALE, EXIT_BAD_ARGUMENTS, EXIT_OK, SCALE_PATH, ProjectTestCase
from tests.test_profile_adapter import HEADINGS

BRIEF = """# Feature Brief: Export

## Goal
Export invoices.
"""

PLAN = """# Export — Plan

## Goal
Export invoices.
"""


def tasks_file(title, *ticks):
    """A task file titled `title` with one phase holding one `· 1h` task per tick (True = ticked)."""
    lines = ["# %s — Task Breakdown" % title, "", "## Tasks", "", "### Phase 1 · Core"]
    lines += ["- [%s] Task %d · 1h" % ("x" if ticked else " ", number) for number, ticked in enumerate(ticks, 1)]
    return "\n".join(lines) + "\n"


def with_front_matter(text, **links):
    """`text` behind a front matter block holding `links` (a `team_plan` key is written `team-plan`)."""
    block = ["---"] + ["%s: %s" % (key.replace("_", "-"), value) for key, value in links.items()] + ["status: done  # a note", "---"]
    return "\n".join(block) + "\n\n" + text


ALL_TICKED = (True, True, True)
PHASES = 1


ADAPTER = "harness-goodies"


def position_keys(count):
    """The unit keys of `tasks_file`: its tasks carry no ID, so each is keyed by its 1-based position."""
    return [str(number) for number in range(1, count + 1)]


def delivered_plan(task_count):
    return {"phases": PHASES, "tasks": task_count, "completed": task_count, "estimatedHours": float(task_count)}


class FindSetsTest(ProjectTestCase):
    def find_sets(self, cwd=None):
        result = self.run_estimate("find-sets", cwd=cwd)
        self.assertEqual(EXIT_OK, result.code, result.err)
        self.assertEqual("", result.err)
        return result.json

    def set_docs(self, payload):
        return [found["docs"] for found in payload["sets"]]

    def test_a_brief_plan_and_tasks_file_of_one_stem_are_one_delivered_set(self):
        self.commit("docs", {"docs/export-brief.md": BRIEF, "docs/export-plan.md": PLAN,
                             "docs/export-tasks.md": tasks_file("Export", *ALL_TICKED)})
        payload = self.find_sets()
        self.assertEqual({"sets": [{"docs": ["docs/export-brief.md", "docs/export-plan.md", "docs/export-tasks.md"],
                                    "planDoc": "docs/export-tasks.md", "plan": delivered_plan(len(ALL_TICKED)),
                                    "delivered": True, "missing": [], "adapter": ADAPTER,
                                    "unitKeys": position_keys(len(ALL_TICKED))}], "missing": []}, payload)

    def test_a_brief_alone_is_not_delivered_and_says_why(self):
        self.commit("brief", {"docs/export-brief.md": BRIEF})
        self.assertEqual([{"docs": ["docs/export-brief.md"], "planDoc": None, "plan": None, "delivered": False,
                           "missing": ["no plan or tasks file with tasks"], "adapter": ADAPTER, "unitKeys": []}],
                         self.find_sets()["sets"])

    def test_a_plan_without_tasks_is_no_plan_doc(self):
        self.commit("plan", {"docs/export-plan.md": PLAN})
        found = self.find_sets()["sets"][0]
        self.assertEqual((None, None, False, ["no plan or tasks file with tasks"]),
                         (found["planDoc"], found["plan"], found["delivered"], found["missing"]))

    def test_a_partly_ticked_flat_task_list_is_not_delivered_and_its_gaps_name_the_file(self):
        self.commit("tasks", {"export_tasks.md": "## Tasks\n- [x] Parse\n- [ ] Print\n"})
        self.assertEqual([{"docs": ["export_tasks.md"], "planDoc": "export_tasks.md",
                           "plan": {"phases": None, "tasks": 2, "completed": 1, "estimatedHours": None}, "delivered": False,
                           "missing": ["export_tasks.md: phases: a flat task list (no ### phase headings)",
                                       "export_tasks.md: estimatedHours: no task line ends with '· <hours>h'"],
                           "adapter": ADAPTER, "unitKeys": ["1", "2"]}],
                         self.find_sets()["sets"])

    def test_the_stem_compares_case_insensitively_and_other_stems_stay_apart(self):
        self.commit("docs", {"docs/Export-Brief.md": BRIEF, "docs/export-tasks.md": tasks_file("Export", *ALL_TICKED),
                             "docs/import-brief.md": "# Feature Brief: Import\n", "other/export-brief.md": BRIEF})
        self.assertEqual([["docs/Export-Brief.md", "docs/export-tasks.md"], ["docs/import-brief.md"],
                          ["other/export-brief.md"]], self.set_docs(self.find_sets()))

    def test_a_front_matter_link_joins_docs_of_different_stems(self):
        self.commit("docs", {"docs/alpha-brief.md": "# Feature Brief: Alpha\n",
                             "docs/beta-tasks.md": with_front_matter(tasks_file("Beta", *ALL_TICKED), brief="alpha-brief.md")})
        found = self.find_sets()["sets"]
        self.assertEqual([["docs/alpha-brief.md", "docs/beta-tasks.md"]], [item["docs"] for item in found])
        self.assertTrue(found[0]["delivered"])

    def test_a_front_matter_path_from_the_project_root_resolves(self):
        self.commit("docs", {"docs/alpha-brief.md": "# Feature Brief: Alpha\n",
                             "docs/beta-tasks.md": with_front_matter(tasks_file("Beta", *ALL_TICKED),
                                                                     brief="docs/alpha-brief.md")})
        self.assertEqual([["docs/alpha-brief.md", "docs/beta-tasks.md"]], self.set_docs(self.find_sets()))

    def test_a_stale_front_matter_path_resolves_by_basename_and_an_unresolvable_one_is_reported(self):
        stale = "Documentation/Backlog/gate-v2-brief.md"
        self.commit("docs", {
            "Documentation/Completed/gate-v2-brief.md": "# Feature Brief: Gate v2\n",
            "Documentation/Completed/eval-gate-tasks.md": with_front_matter(tasks_file("Eval gate", *ALL_TICKED), brief=stale,
                                                                            plan="gone-plan.md")})
        self.assertEqual([{"docs": ["Documentation/Completed/eval-gate-tasks.md", "Documentation/Completed/gate-v2-brief.md"],
                           "planDoc": "Documentation/Completed/eval-gate-tasks.md", "plan": delivered_plan(len(ALL_TICKED)),
                           "delivered": True,
                           "missing": ["Documentation/Completed/eval-gate-tasks.md: front matter plan: gone-plan.md not found"],
                           "adapter": ADAPTER, "unitKeys": position_keys(len(ALL_TICKED))}],
                         self.find_sets()["sets"])

    def test_find_sets_keeps_missing_lines_per_set(self):
        self.commit("docs", {
            "docs/a-tasks.md": with_front_matter(tasks_file("A", *ALL_TICKED), plan="gone-a.md"),
            "docs/b-tasks.md": with_front_matter(tasks_file("B", *ALL_TICKED), plan="gone-b.md")})
        self.assertEqual([["docs/a-tasks.md: front matter plan: gone-a.md not found"],
                          ["docs/b-tasks.md: front matter plan: gone-b.md not found"]],
                         [found["missing"] for found in self.find_sets()["sets"]])

    def test_a_shared_first_heading_joins_differently_named_docs_of_one_folder(self):
        self.commit("docs", {
            "docs/a6-brief.md": "# Feature Brief: A6 — State-Store + Router Cache Hardening\n",
            "docs/state-store-team-plan.md": "# A6 —  state-store + router cache hardening - Team Plan\n",
            "docs/cache-tasks.md": tasks_file("A6 — State-Store + Router Cache Hardening", *ALL_TICKED),
            "other/cache-brief.md": "# Feature Brief: A6 — State-Store + Router Cache Hardening\n"})
        self.assertEqual([["docs/a6-brief.md", "docs/cache-tasks.md", "docs/state-store-team-plan.md"],
                          ["other/cache-brief.md"]], self.set_docs(self.find_sets()))

    def test_links_in_a_references_section_never_join_two_features(self):
        self.commit("docs", {
            "docs/00_foundation_brief.md": "# Feature Brief: Foundation\n\n## References\n- [Search](01_search_brief.md)\n"
                                           "- [Search plan](./01_search-team-plan.md)\n",
            "docs/01_search_brief.md": "# Feature Brief: Search\n",
            "docs/01_search-team-plan.md": "# Search — Team Plan\n"})
        self.assertEqual([["docs/00_foundation_brief.md"], ["docs/01_search-team-plan.md", "docs/01_search_brief.md"]],
                         self.set_docs(self.find_sets()))

    def test_the_tasks_file_is_the_plan_doc_over_a_team_plan_with_tasks(self):
        self.commit("docs", {"docs/export-team-plan.md": tasks_file("Export", True, False),
                             "docs/export-tasks.md": tasks_file("Export", *ALL_TICKED)})
        found = self.find_sets()["sets"][0]
        self.assertEqual(("docs/export-tasks.md", delivered_plan(len(ALL_TICKED)), True),
                         (found["planDoc"], found["plan"], found["delivered"]))

    def test_a_team_plan_with_tasks_is_the_plan_doc_when_the_tasks_file_has_none(self):
        self.commit("docs", {"docs/export-team-plan.md": tasks_file("Export", True, False),
                             "docs/export-tasks.md": "# Export — Tasks\n\nTo do.\n"})
        found = self.find_sets()["sets"][0]
        self.assertEqual(("docs/export-team-plan.md", False), (found["planDoc"], found["delivered"]))

    def test_two_task_files_of_one_set_take_the_first_and_report_both(self):
        self.commit("docs", {"docs/export-tasks.md": tasks_file("Export", *ALL_TICKED),
                             "docs/more-tasks.md": with_front_matter(tasks_file("More", False), tasks="export-tasks.md")})
        found = self.find_sets()["sets"][0]
        self.assertEqual(("docs/export-tasks.md", ["several task lists: docs/export-tasks.md, docs/more-tasks.md"]),
                         (found["planDoc"], found["missing"]))

    def test_an_untracked_doc_is_found_and_a_gitignored_one_skipped(self):
        self.commit("ignore", {".gitignore": "scratch/\n"})
        self.write("docs/export-brief.md", BRIEF)
        self.write("scratch/draft-brief.md", BRIEF)
        self.assertEqual([["docs/export-brief.md"]], self.set_docs(self.find_sets()))

    def test_only_planning_doc_names_count(self):
        self.commit("docs", {"docs/export-design.md": BRIEF, "docs/myplan.md": PLAN, "docs/brief.txt": BRIEF,
                             "docs/Plan.md": PLAN})
        self.assertEqual([["docs/Plan.md"]], self.set_docs(self.find_sets()))

    def test_a_project_without_planning_docs_has_no_sets(self):
        self.assertEqual({"sets": [], "missing": []}, self.find_sets())

    def test_outside_git_a_walk_skips_hidden_and_dependency_folders(self):
        folder = os.path.join(self.base, "plain")
        for relative in ("docs/export-brief.md", ".cache/old-brief.md", "node_modules/lib/lib-brief.md"):
            path = os.path.join(folder, relative)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(BRIEF)
        self.assertEqual([["docs/export-brief.md"]], self.set_docs(self.find_sets(cwd=folder)))

    def test_find_sets_takes_no_arguments(self):
        self.assert_error(self.run_estimate("find-sets", "docs"), EXIT_BAD_ARGUMENTS, "find-sets takes no arguments")


class ToolkitSetsTest(ProjectTestCase):
    """`find-sets` through the shipped presets: superpowers and mattpocock work next to the project's own documents."""

    def find_sets(self):
        result = self.run_estimate("find-sets")
        self.assertEqual(EXIT_OK, result.code, result.err)
        self.assertEqual("", result.err)
        return result.json

    def installed_everything(self):
        self.install("superpowers")
        self.install("mattpocock")
        self.commit("docs", {"docs/export-tasks.md": tasks_file("Export", True, True)})

    def by_docs(self, payload):
        return {found["docs"][0]: found for found in payload["sets"]}

    def test_find_sets_lists_superpowers_and_mattpocock_and_own_sets_together(self):
        self.installed_everything()
        sets = self.find_sets()["sets"]
        self.assertEqual({"mattpocock": 3, "superpowers": 1, "harness-goodies": 1},
                         {name: [found["adapter"] for found in sets].count(name)
                          for name in ("mattpocock", "superpowers", "harness-goodies")})
        self.assertEqual(5, len(sets))

    def test_each_set_names_its_adapter_delivered_and_unit_keys(self):
        self.installed_everything()
        sets = self.by_docs(self.find_sets())
        parser = sets[".scratch/parser/issues/01-tokenizer.md"]
        self.assertEqual("mattpocock", parser["adapter"])
        self.assertFalse(parser["delivered"])
        self.assertEqual(["01: tokenizer", "02: grammar", "03: error messages", "04: command line"], parser["unitKeys"])
        own = sets["docs/export-tasks.md"]
        self.assertEqual(("harness-goodies", True, ["1", "2"]), (own["adapter"], own["delivered"], own["unitKeys"]))

    def test_profile_set_plan_doc_and_plan_counts(self):
        self.installed_everything()
        parser = self.by_docs(self.find_sets())[".scratch/parser/issues/01-tokenizer.md"]
        self.assertEqual(".scratch/parser/issues/01-tokenizer.md", parser["planDoc"])
        self.assertEqual({"phases": None, "tasks": 4, "completed": 3, "estimatedHours": None}, parser["plan"])
        plan = "docs/superpowers/plans/2026-12-01-parser.md"
        sp = self.by_docs(self.find_sets())[plan]
        self.assertEqual((plan, {"phases": None, "tasks": 2, "completed": 0, "estimatedHours": None}),
                         (sp["planDoc"], sp["plan"]))

    def test_find_sets_keeps_missing_lines_per_set_for_profile_sets(self):
        self.installed_everything()
        plan = "docs/superpowers/plans/2026-12-01-parser.md"
        text = self.raw_text(plan).replace("docs/superpowers/specs/2026-12-01-parser-design.md", "docs/gone.md")
        self.write(plan, text)
        payload = self.find_sets()
        sets = self.by_docs(payload)
        self.assertEqual(1, len(sets[plan]["missing"]), sets[plan]["missing"])
        self.assertIn("gone.md", sets[plan]["missing"][0])
        self.assertEqual([], sets[".scratch/parser/issues/01-tokenizer.md"]["missing"])

    def raw_text(self, relative):
        with open(self.path(relative), encoding="utf-8") as handle:
            return handle.read()

    def test_delivered_when_every_unit_is_done_and_there_is_one(self):
        self.install("mattpocock")
        path = ".scratch/parser/issues/02-grammar.md"
        self.write(path, self.raw_text(path).replace("**Status:** ready-for-agent", "**Status:** resolved"))
        self.commit("docs")
        sets = self.by_docs(self.find_sets())
        self.assertTrue(sets[".scratch/parser/issues/01-tokenizer.md"]["delivered"])
        self.assertFalse(sets[".scratch/loose/issues/01-standalone.md"]["delivered"])
        self.assertFalse(sets[".scratch/map-effort/spec.md"]["delivered"])
        self.assertEqual([], sets[".scratch/map-effort/spec.md"]["unitKeys"])

    def test_gitignored_scratch_is_listed_through_the_mattpocock_preset(self):
        self.install("mattpocock")
        self.commit("base", {".gitignore": ".scratch/\n"})
        self.assertEqual(["mattpocock"] * 3, [found["adapter"] for found in self.find_sets()["sets"]])

    def test_a_profile_set_without_units_counts_zero_tasks_and_is_not_delivered(self):
        self.install("superpowers")
        plan = "docs/superpowers/plans/2026-12-02-empty.md"
        self.commit("docs", {plan: "# Empty\n\n**Spec:** none\n"})
        found = self.by_docs(self.find_sets())[plan]
        self.assertEqual(({"phases": None, "tasks": 0, "completed": 0, "estimatedHours": None}, False),
                         (found["plan"], found["delivered"]))

    def test_a_set_whose_ticket_cannot_be_read_is_never_delivered(self):
        self.install("mattpocock")
        outside = os.path.join(self.base, "outside.md")
        with open(outside, "w", encoding="utf-8") as handle:
            handle.write("# Out\n\n**Status:** resolved\n")
        for name in ("01-tokenizer", "02-grammar", "03-error-messages", "04-command-line"):
            path = ".scratch/parser/issues/%s.md" % name
            if os.path.exists(self.path(path)):
                self.write(path, "# %s\n\n**Status:** resolved\n" % name)
        os.symlink(outside, self.path(".scratch/parser/issues/05-linked.md"))
        self.commit("docs")
        found = self.by_docs(self.find_sets())[".scratch/parser/issues/01-tokenizer.md"]
        self.assertFalse(found["delivered"])
        self.assertTrue(any("05-linked.md" in line for line in found["missing"]), found["missing"])

    def test_a_plan_doc_is_the_lowest_numbered_ticket_not_the_first_in_text_order(self):
        self.commit("docs", {".scratch/n/issues/10-ten.md": "# Ten\n\n**Status:** ready-for-agent\n",
                             ".scratch/n/issues/9-nine.md": "# Nine\n\n**Status:** ready-for-agent\n"})
        self.install("mattpocock")
        found = self.by_docs(self.find_sets())[".scratch/n/issues/10-ten.md"]
        self.assertEqual(".scratch/n/issues/9-nine.md", found["planDoc"])
        self.assertEqual(["nine", "ten"], found["unitKeys"])

    def test_fallback_never_receives_a_path_a_profile_matches(self):
        self.install("mattpocock")
        self.commit("docs", {".scratch/parser/issues/03-write-tasks.md": "## Tasks\n- [x] a\n"})
        sets = self.find_sets()["sets"]
        self.assertEqual({"mattpocock"}, {found["adapter"] for found in sets})
        self.assertTrue(any(".scratch/parser/issues/03-write-tasks.md" in found["docs"] for found in sets))


if __name__ == "__main__":
    unittest.main()


class UnreadablePlanTest(ProjectTestCase):
    def test_a_plan_that_cannot_be_read_is_reported_once_and_the_set_is_not_delivered(self):
        project = Project(self.root, run_process)
        history = SimpleNamespace(files=lambda: ["docs/plans/gone.md"])
        registry = Registry(HarnessGoodiesAdapter(), [ProfileAdapter(load_profiles("/nonexistent-presets", [HEADINGS]).profiles[0])])
        (found,) = doc_sets(project, history, registry)["sets"]
        self.assertEqual((False, 1), (found["delivered"], len(found["missing"])))
        self.assertIn("cannot read docs/plans/gone.md", found["missing"][0])


class ProfileListingTest(ProjectTestCase):
    """What the folders of a profile add to the listing, and what they never add."""

    TICKETS = {"name": "tickets", "docs": [{"kind": "plan", "glob": "**/tickets/*.md"}],
               "group": {"by": "path", "pattern": r"^(.*)/tickets/"}, "units": {"kind": "files", "doc": "plan"},
               "done": {"rule": "status", "statuses": ["done"]}}

    def find_sets(self):
        self.write(SCALE_PATH, json.dumps({"version": 1, "scale": DEFAULT_SCALE, "adapters": [self.TICKETS]}))
        result = self.run_estimate("find-sets")
        self.assertEqual(EXIT_OK, result.code, result.err)
        return result.json

    def test_a_glob_that_starts_with_a_wildcard_still_lists_ignored_folders(self):
        self.commit("base", {".gitignore": "out/\n", "README.md": "x\n"})
        self.write("out/feature/tickets/01-a.md", "# A\n\nStatus: done\n")
        sets = self.find_sets()["sets"]
        self.assertEqual([("tickets", ["out/feature/tickets/01-a.md"], True)], [(found["adapter"], found["docs"], found["delivered"]) for found in sets])

    def test_a_listed_ignored_file_that_no_profile_matches_never_reaches_the_fallback(self):
        self.commit("base", {".gitignore": "out/\n", "README.md": "x\n"})
        self.write("out/feature/tickets/01-a.md", "# A\n\nStatus: done\n")
        self.write("out/feature/notes-plan.md", "## Tasks\n- [ ] a\n")
        self.assertEqual(["tickets"], [found["adapter"] for found in self.find_sets()["sets"]])


class StubAdapter:
    """Exposes only the folders it wants listed and a trivial `sets`."""

    name = "stub"

    def __init__(self, *roots):
        self._roots = roots

    def matches(self, path):
        return any(path.startswith(root + "/") for root in self._roots if root)

    def roots(self):
        return self._roots

    def sets(self, project, paths):
        return SetsResult((), ())


class AdapterRootListingTest(ProjectTestCase):
    def listed(self, *roots):
        project = Project(self.root, run_process)
        history = GitHistory(project.root, run_process)
        paths, missing = listed(project, history, [StubAdapter(*roots)])
        self.assertEqual([], missing)
        return paths

    def test_adapter_root_in_a_gitignored_folder_is_listed(self):
        self.commit("base", {".gitignore": ".scratch/\n", "README.md": "x\n"})
        self.write(".scratch/feat/spec.md", "# Spec\n")
        self.assertNotIn(".scratch/feat/spec.md", GitHistory(self.root, run_process).files())
        self.assertIn(".scratch/feat/spec.md", self.listed(".scratch"))
        self.assertIn("README.md", self.listed(".scratch"))

    def test_adapter_root_in_a_hidden_folder_is_listed_outside_git(self):
        outside = os.path.join(self.base, "plain")
        os.makedirs(outside)
        with open(os.path.join(outside, "a.md"), "w", encoding="utf-8"):
            pass
        os.makedirs(os.path.join(outside, ".scratch", "f"))
        with open(os.path.join(outside, ".scratch", "f", "spec.md"), "w", encoding="utf-8"):
            pass
        project = Project(outside, run_process)
        self.assertFalse(project.in_git)
        paths, _ = listed(project, None, [StubAdapter(".scratch")])
        self.assertEqual([".scratch/f/spec.md", "a.md"], sorted(paths))

    def test_listing_never_leaves_the_project_root(self):
        outside = os.path.join(self.base, "elsewhere")
        os.makedirs(outside)
        with open(os.path.join(outside, "secret.md"), "w", encoding="utf-8"):
            pass
        self.commit("base", {".gitignore": ".scratch/\n", "a.md": "x\n"})
        self.write(".scratch/ok.md", "x\n")
        os.symlink(os.path.join(outside, "secret.md"), self.path(".scratch/link.md"))
        os.symlink(outside, self.path(".scratch/linked-folder"))
        paths = self.listed(".scratch", "../elsewhere", "/etc")
        self.assertEqual([".gitignore", ".scratch/ok.md", "a.md"], sorted(paths))
