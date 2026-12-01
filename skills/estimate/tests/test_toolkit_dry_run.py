"""The whole flow of a superpowers and a mattpocock feature, scripted end to end in a temporary git repository (no network): the
real commands (`doc-stats`, `save` with `taskHours`, `anchor`, `collect`, `find-sets`, `git-stats`, `calculate`, `report`) run
through the real adapters on the layouts of the shipped fixtures, from the main checkout, with a ledger in a linked worktree for
superpowers. The `init` agent flow is played by the test (the sub-agent's answers are fixed values), the commands are real."""
import json
import os
import unittest

from tests.support import EXIT_OK, FEATURES_PATH, ProjectTestCase, git, listed_with_rows, prompt_row, usage_payload

SP_PLAN = "docs/superpowers/plans/2026-12-01-parser.md"
SP_SPEC = "docs/superpowers/specs/2026-12-01-parser-design.md"
SP_LEDGER = ".superpowers/sdd/2026-12-01-parser/"
SP_UNITS = {"tokenizer": 2.0, "grammar": 3.0}
TICKETS = ".scratch/parser/issues/"
MP_SPEC = ".scratch/parser/spec.md"
MP_TICKETS = tuple(TICKETS + name for name in ("01-tokenizer.md", "02-grammar.md", "03-errors.md", "04-done.md"))
MP_UNITS = {"01: tokenizer": 1.0, "02: grammar": 2.0, "03: error messages": 3.0, "04: command line": 1.0}
DESCRIPTION = "Reads a small expression language into a syntax tree."
EFFORT = "A tokenizer and a recursive-descent parser with tests."
ESTIMATOR = {"harness": "omp", "models": ["main-model"]}
# The foreign layouts, which no command may touch.
FOREIGN_ROOTS = ("docs/superpowers", ".scratch", ".superpowers")


def at(clock):
    return "2026-10-01T%s+00:00" % clock


class ToolkitDryRun(ProjectTestCase):
    """A repository with both layouts committed (the ledger and `.scratch` stay git-ignored, as in real projects)."""

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.root, ".git", "info", "exclude"), "a", encoding="utf-8") as exclude:
            exclude.write(".superpowers/\n.scratch/\n")
        self.install("superpowers")
        self.install("mattpocock")
        self.base_commit = self.commit("superpowers docs", when=at("08:30:00"))
        self.one = self.commit("task 1", {"src/tokens.py": "x = 1\n"}, when=at("09:00:00"))
        self.two = self.commit("task 2", {"src/grammar.py": "y = 2\nz = 3\n"}, when=at("09:30:00"))
        self.baseline = self.foreign_bytes()
        self.session_log = self.fake_session_log()
        for harness in ("claude", "codex", "cursor", "omp", "opencode"):
            self.session_log.reply(harness + " list --json", [])
        self.session_log.reply("claude usage --latest --json", None, code=1, stderr="session-log: no session of this project\n")

    # ---- driving the commands

    def run_json(self, *argv, cwd=None):
        """Runs one command and checks that it left every foreign document as the test last wrote it."""
        result = self.run_estimate(*argv, cwd=cwd)
        self.assertEqual(EXIT_OK, result.code, "%s: %s" % (argv, result.err))
        self.assertEqual(self.baseline, self.foreign_bytes(), "%s wrote a foreign document" % argv[0])
        return result.json

    def save(self, entry):
        return self.run_json("save", json.dumps(entry))

    def collect(self, doc):
        return self.run_json("collect", doc, "--harness", "claude", "--session-log", self.session_log.path)

    def find_set(self, doc):
        return next(found for found in self.run_json("find-sets")["sets"] if doc in found["docs"])

    def anchor(self, hours):
        return self.run_json("anchor", str(hours))["sp"]

    def worktree_ledger(self, *numbers):
        """A worktree of the project (made once) holding the SDD ledger of the plan with the given tasks complete."""
        folder = os.path.join(self.base, "wt-sdd")
        if not os.path.isdir(folder):
            git(self.root, "worktree", "add", "-q", folder, "-b", "sdd")
        ranges = {1: (self.base_commit, self.one), 2: (self.one, self.two)}
        lines = ["# SDD ledger — plan: " + SP_PLAN] + [
            "Task %d: complete (commits %s..%s, tests: ok)" % (number, ranges[number][0][:7], ranges[number][1][:7]) for number in numbers]
        target = os.path.join(folder, *SP_LEDGER.split("/"))
        os.makedirs(target, exist_ok=True)
        with open(os.path.join(target, "progress.md"), "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        with open(os.path.join(target, "plan-path"), "w", encoding="utf-8") as handle:
            handle.write(SP_PLAN + "\n")
        self.baseline = self.foreign_bytes()

    def close_tickets(self, *tickets, status="resolved"):
        for ticket in tickets:
            with open(self.path(ticket), encoding="utf-8") as handle:
                text = handle.read()
            with open(self.path(ticket), "w", encoding="utf-8") as handle:
                handle.write(text.replace("ready-for-agent", status))
        self.baseline = self.foreign_bytes()

    def foreign_bytes(self):
        """Every byte of every foreign document, for the byte-compare after a command."""
        found = {}
        for relative in FOREIGN_ROOTS:
            for folder, _, names in os.walk(self.path(relative)):
                for name in names:
                    path = os.path.join(folder, name)
                    with open(path, "rb") as handle:
                        found[os.path.relpath(path, self.root)] = handle.read()
        worktree = os.path.join(self.base, "wt-sdd", *SP_LEDGER.split("/"))
        for name in os.listdir(worktree) if os.path.isdir(worktree) else ():
            with open(os.path.join(worktree, name), "rb") as handle:
                found["worktree/" + name] = handle.read()
        return found

    def drive(self, plan_doc, docs, units, finish, label, started=False):
        """What `/estimate <doc>` and the post-delivery re-size run for one foreign feature, in order; returns the saved feature."""
        stats = self.run_json("doc-stats", plan_doc)
        self.assertEqual("estimate", stats["hoursSource"])
        self.assertEqual(started, stats["started"])
        self.assertEqual(sorted(units), sorted(unit["key"] for unit in stats["units"]))
        saved = self.save({"name": "Parser", "description": DESCRIPTION, "effort": EFFORT,
                           "plan": {"taskHours": units}, "sources": {"docs": docs}})
        hours = sum(units.values())
        self.assertEqual(hours, saved["plan"]["estimatedHours"])
        size = self.anchor(saved["plan"]["estimatedHours"])
        self.save({"name": "Parser", "effort": EFFORT, "storyPoints": size, "estimatedAt": "2026-09-01", "estimatedBy": ESTIMATOR})
        waiting = self.collect(plan_doc)
        self.assertEqual(label, waiting["feature"]["sources"]["adapter"])
        self.assertEqual(("in-progress" if started else "estimated", False), (waiting["feature"]["status"], waiting["needsResize"]))
        finish()
        delivered = self.collect(plan_doc)
        self.assertEqual(("delivered", True), (delivered["feature"]["status"], delivered["needsResize"]))
        self.assertEqual(hours, delivered["feature"]["plan"]["estimatedHours"])
        found = self.find_set(plan_doc)
        self.assertEqual((label, True), (found["adapter"], found["delivered"]))
        self.assertEqual(sorted(units), sorted(found["unitKeys"]))
        resized = self.save({"name": "Parser", "plan": {"deliveredHours": hours + 1}})
        self.assertEqual(hours, resized["plan"]["estimatedHours"])
        updated = self.anchor(resized["plan"]["deliveredHours"])
        done = self.save({"name": "Parser", "effort": EFFORT, "updatedStoryPoints": updated, "updatedBy": ESTIMATOR})
        self.assertEqual((size, updated, False), (done["storyPoints"], done["updatedStoryPoints"],
                                                  self.collect(plan_doc)["needsResize"]))
        return done


class FlowTest(ToolkitDryRun):
    def test_superpowers_layout_with_a_worktree_ledger_runs_doc_stats_save_anchor_collect_find_sets_report(self):
        def finish():
            self.worktree_ledger(1)
            started = self.collect(SP_PLAN)["feature"]
            self.assertEqual("in-progress", started["status"])
            self.assertEqual(5.0, started["plan"]["estimatedHours"])
            self.worktree_ledger(1, 2)

        done = self.drive(SP_PLAN, [SP_SPEC, SP_PLAN], SP_UNITS, finish, "superpowers")
        self.assertEqual({SP_SPEC, SP_PLAN}, set(done["sources"]["docs"]))
        self.assertEqual({self.base_commit, self.one, self.two}, set(done["sources"]["commits"]))
        self.assertEqual(6.0, done["plan"]["deliveredHours"])
        report = self.run_json("report")
        self.assertEqual(1, report["features"])

    def test_mattpocock_scratch_feature_runs_the_same_commands(self):
        def finish():
            self.close_tickets(MP_TICKETS[1], MP_TICKETS[2])

        done = self.drive(MP_TICKETS[0], [MP_SPEC, *MP_TICKETS], MP_UNITS, finish, "mattpocock", started=True)  # tickets 01 and 04 are closed
        self.assertEqual(sorted((MP_SPEC, *MP_TICKETS)), sorted(done["sources"]["docs"]))
        self.assertEqual(1, self.run_json("report")["features"])

    def test_skipping_the_hours_then_a_commit_beyond_the_documents_starts_the_feature_and_leaves_the_hours_unknown(self):
        self.save({"name": "Parser", "description": DESCRIPTION, "effort": EFFORT, "storyPoints": 3,
                   "estimatedAt": "2026-09-01", "estimatedBy": ESTIMATOR, "sources": {"docs": [SP_SPEC, SP_PLAN]}})
        waiting = self.collect(SP_PLAN)["feature"]
        self.assertEqual(("estimated", None), (waiting["status"], waiting["plan"]["estimatedHours"]))
        with open(self.path(SP_PLAN), "a", encoding="utf-8") as handle:
            handle.write("\nA note added while coding.\n")
        self.commit("plan note with code", {"src/tokens.py": "x = 2\n"}, when=at("10:00:00"))
        self.baseline = self.foreign_bytes()
        collected = self.collect(SP_PLAN)
        self.assertEqual(("in-progress", None, 3), (collected["feature"]["status"], collected["feature"]["plan"]["estimatedHours"],
                                                    collected["feature"]["storyPoints"]))
        self.assertTrue([line for line in collected["missing"] if "has no hours" in line])


class InitFlowTest(ToolkitDryRun):
    def hindsight_save(self, found, hours):
        """Step 2's save of a foreign set: no size, `plan.estimatedHours` is computed from `taskHours`."""
        return self.save({"name": "Parser", "description": DESCRIPTION, "effort": EFFORT,
                          "plan": {"taskHours": hours, "hoursBasis": "hindsight"}, "sources": {"docs": found["docs"]}})

    def test_init_flow_find_sets_git_stats_save_covers_a_delivered_foreign_feature_and_flags_the_undelivered_ones(self):
        self.worktree_ledger(1, 2)
        sets = self.run_json("find-sets")["sets"]
        delivered = [found for found in sets if found["delivered"]]
        flagged = [found for found in sets if not found["delivered"]]
        self.assertEqual(["superpowers"], [found["adapter"] for found in delivered])
        self.assertEqual({"mattpocock"}, {found["adapter"] for found in flagged})
        found = delivered[0]
        stats = self.run_json("git-stats", json.dumps({"features": [
            {"name": "Parser", "id": None, "docs": found["docs"], "taskIds": ["1", "2"]}]}))["features"][0]
        self.assertEqual([self.base_commit, self.one, self.two], stats["commits"])
        self.assertEqual([], stats["candidates"])
        plan = {key: value for key, value in found["plan"].items() if key != "estimatedHours"}
        saved = self.save({"name": "Parser", "description": DESCRIPTION, "effort": EFFORT, "status": "delivered",
                           "updatedStoryPoints": 2, "updatedBy": ESTIMATOR,
                           "plan": {**plan, "taskHours": SP_UNITS, "hoursBasis": "hindsight"},
                           "git": {"commits": stats["count"], "linesAdded": stats["linesAdded"],
                                   "linesRemoved": stats["linesRemoved"]},
                           "sources": {"commits": stats["commits"], "docs": found["docs"]}})
        self.assertEqual(("delivered", "hindsight", 5.0), (saved["status"], saved["plan"]["hoursBasis"],
                                                           saved["plan"]["estimatedHours"]))
        self.assertEqual("superpowers", self.collect(SP_PLAN)["feature"]["sources"]["adapter"])
        self.assertEqual(1, len(self.feature_files()))  # the undelivered sets were only flagged, never saved
        self.assertEqual(["Parser"], [item["name"] for item in self.run_json("read")["features"]])

    def test_init_flow_saves_hours_first_so_calculate_and_place_see_them(self):
        found = self.find_set(SP_PLAN)
        saved = self.hindsight_save(found, SP_UNITS)
        self.assertEqual((5.0, "hindsight", None), (saved["plan"]["estimatedHours"], saved["plan"]["hoursBasis"],
                                                    saved["storyPoints"]))
        shown = next(feature for feature in self.run_json("read")["features"] if feature["name"] == "Parser")
        self.assertEqual(5.0, shown["plan"]["estimatedHours"])
        card = {"name": "Parser", "id": None, "description": DESCRIPTION, "effort": EFFORT, "tasks": shown["plan"]["tasks"],
                "estimatedHours": shown["plan"]["estimatedHours"]}
        calculated = self.run_json("calculate", json.dumps({"features": [card]}))
        size = self.anchor(5.0)
        self.assertEqual([("Parser", size)], [(row["name"], row["sp"]) for row in calculated["features"]])
        self.assertEqual(["Parser"], [item["name"] for item in calculated["pool"]])

    def test_resize_flow_saves_delivered_hours_then_anchor_gives_updated_story_points(self):
        self.worktree_ledger(1, 2)
        self.hindsight_save(self.find_set(SP_PLAN), SP_UNITS)
        self.save({"name": "Parser", "effort": EFFORT, "storyPoints": self.anchor(5.0), "estimatedAt": "2026-09-01", "estimatedBy": ESTIMATOR})
        self.assertTrue(self.collect(SP_PLAN)["needsResize"])
        self.save({"name": "Parser", "plan": {"deliveredHours": 40.0}})
        size = self.anchor(40.0)
        saved = self.save({"name": "Parser", "effort": EFFORT, "updatedStoryPoints": size, "updatedBy": ESTIMATOR})
        self.assertEqual((40.0, size), (saved["plan"]["deliveredHours"], saved["updatedStoryPoints"]))
        self.assertGreater(saved["updatedStoryPoints"], saved["storyPoints"])
        self.assertFalse(self.collect(SP_PLAN)["needsResize"])


class EvidenceTest(ToolkitDryRun):
    def seed_delivered(self, estimated_at="2026-09-01", size=1, updated=3):
        self.worktree_ledger(1, 2)
        self.save({"name": "Parser", "description": DESCRIPTION, "effort": EFFORT, "storyPoints": size,
                   "estimatedAt": estimated_at, "estimatedBy": ESTIMATOR, "plan": {"taskHours": SP_UNITS},
                   "sources": {"docs": [SP_SPEC, SP_PLAN]}})
        self.assertEqual("delivered", self.collect(SP_PLAN)["feature"]["status"])
        return self.save({"name": "Parser", "effort": EFFORT, "updatedStoryPoints": updated, "updatedBy": ESTIMATOR})

    def test_sessions_and_usage_are_collected_for_a_foreign_feature(self):
        self.seed_delivered()
        rows = [prompt_row(at("10:00:00"), "implement " + SP_PLAN, seconds=600)]
        self.session_log.reply("omp list --json", [listed_with_rows("omp", "s1", rows, path="/abs/s1.jsonl")])
        self.session_log.reply("omp usage s1 --json", usage_payload("omp", "s1", 0, path="/abs/s1.jsonl", prompts=rows, sub_agents=[]))
        feature = self.run_json("collect", SP_PLAN, "--harness", "omp", "--session-log", self.session_log.path)["feature"]
        self.assertEqual(["s1"], [session["id"] for session in feature["sources"]["sessions"]])
        self.assertEqual(("prompt", 1, 10), (feature["usage"]["matchedBy"], feature["usage"]["sessions"],
                                             feature["usage"]["agentTimeMinutes"]))
        self.assertEqual(feature, next(item for item in self.estimation()["features"] if item["name"] == "Parser"))

    def test_report_includes_a_foreign_feature_and_its_accuracy_row(self):
        self.seed_delivered()
        output = self.run_json("report")
        self.assertEqual((1, 1), (output["features"], output["forecasts"]))
        with open(self.path(output["report"]), encoding="utf-8") as handle:
            page = handle.read()
        data = json.loads(page.split("const D = ", 1)[1].split(";\n", 1)[0])
        self.assertEqual(["Parser"], [row["label"] for row in data["rows"]])
        self.assertEqual([("Parser", 1, 3)], [(row["label"], row["est"], row["sp"]) for row in data["forecast"]["rows"]])

    def test_no_command_writes_a_foreign_document_after_collect_save_git_stats_and_report(self):
        self.worktree_ledger(1, 2)
        steps = (
            lambda: self.run_json("find-sets"),
            lambda: self.run_json("doc-stats", SP_PLAN),
            lambda: self.run_json("doc-stats", MP_TICKETS[0]),
            lambda: self.save({"name": "Parser", "description": DESCRIPTION, "effort": EFFORT, "storyPoints": 1,
                               "estimatedAt": "2026-09-01", "estimatedBy": ESTIMATOR, "plan": {"taskHours": SP_UNITS},
                               "sources": {"docs": [SP_SPEC, SP_PLAN]}}),
            lambda: self.collect(SP_PLAN),
            lambda: self.collect(SP_SPEC),
            lambda: self.save({"name": "Parser", "plan": {"deliveredHours": 6.0}}),
            lambda: self.run_json("git-stats", json.dumps({"features": [
                {"name": "Parser", "id": None, "docs": [SP_SPEC, SP_PLAN], "taskIds": []}]})),
            lambda: self.save({"name": "Parser", "effort": EFFORT, "updatedStoryPoints": 3, "updatedBy": ESTIMATOR}),
            lambda: self.run_json("report"),
        )
        for step in steps:
            step()
        self.assertEqual(1, len(os.listdir(self.path(FEATURES_PATH))))


if __name__ == "__main__":
    unittest.main()
