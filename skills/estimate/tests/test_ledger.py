"""The superpowers ledger: lines read into unit ids and commit ranges, the ledger of the right plan found in every worktree, `GitHistory`'s
range, held and worktree calls, and the profile adapter's `ledger` done rule. The fixture is the line format of the upstream `task-done`
script (`base..head` excludes the base, which is the commit before the task)."""
import os
import unittest
from types import SimpleNamespace

from estimation.adapters.ledger import LEDGER_HASH, LEDGER_HEADER_PREFIX, LedgerEntry, owned_plan, read_ledger
from estimation.adapters.profile_adapter import ProfileAdapter
from estimation.adapters.profiles import load_profiles
from estimation.environment import run_process
from estimation.errors import EstimateError
from estimation.git_history import GitHistory
from estimation.project import Project
from tests.support import ProjectTestCase, git

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "ledger", "progress.md")
PATTERN = (r"^\s*(?:[-*]\s+)?Task (\S+): complete \(commits ([0-9a-f]{7,64})\.\.([0-9a-f]{7,64})")
PROFILE = {
    "name": "superpowers",
    "docs": [{"kind": "brief", "glob": "docs/superpowers/specs/*.md"}, {"kind": "plan", "glob": "docs/superpowers/plans/*.md"}],
    "group": {"by": "header-link", "pattern": r"^\*\*Spec:\*\*\s*(.+)$"},
    "units": {"kind": "headings", "doc": "plan", "pattern": r"^### Task (\S+?):\s*(.*)$"},
    "done": {"rule": "ledger", "ledger": {"glob": ".superpowers/sdd/*/progress.md", "owner": "plan-path", "pattern": PATTERN}},
}
PLAN_PATH = "docs/superpowers/plans/2026-12-01-parser.md"
WORKSPACE = ".superpowers/sdd/2026-12-01-parser"
PLAN = "# Plan\n\n**Spec:** none\n\n### Task 1: Tokenizer\n\n- [ ] **Step 1**\n\n### Task 2: Parser\n\n- [ ] **Step 1**\n"
A, B = "a" * 40, "b" * 40


def line(unit, base, head, suffix=""):
    return "Task %s: complete (commits %s..%s%s, tests: pytest → ok)" % (unit, base[:7], head[:7], suffix)


class ReadLedgerTest(unittest.TestCase):
    def test_ledger_line_gives_unit_and_range(self):
        self.assertEqual([LedgerEntry("1", "a" * 7, "b" * 7)], read_ledger(line("1", A, B), PATTERN))

    def test_review_clean_and_parked_suffixes_match(self):
        text = "\n".join([line("1", A, B, ", review clean"), line("2", A, B, ", 2 parked")])
        self.assertEqual(["1", "2"], units(read_ledger(text, PATTERN)))

    def test_a_bullet_prefix_on_a_ledger_line_still_matches(self):
        self.assertEqual(["1", "2"], units(read_ledger("- %s\n  * %s" % (line("1", A, B), line("2", A, B)), PATTERN)))

    def test_non_complete_lines_are_ignored(self):
        text = "Task 1: started (commits aaaaaaa..bbbbbbb)\nFinal: fix (commits aaaaaaa..bbbbbbb)\nnotes\n"
        self.assertEqual([], read_ledger(text, PATTERN))

    def test_non_hex_or_overlong_hash_is_rejected(self):
        loose = r"^Task (\S+): complete \(commits (\w+)\.\.(\w+)"
        text = "Task 1: complete (commits zzzzzzz..bbbbbbb\nTask 2: complete (commits %s..bbbbbbb\nTask 3: complete (commits aaaaaaa..bbbbbbb" % ("a" * 65)
        self.assertEqual(["3"], units(read_ledger(text, loose)))
        self.assertIsNone(LEDGER_HASH.match("a" * 65))

    def test_sha256_length_hashes_are_accepted(self):
        long = "c" * 64
        self.assertEqual([LedgerEntry("1", long, long)], read_ledger("Task 1: complete (commits %s..%s)" % (long, long), PATTERN))

    def test_fenced_lines_in_a_ledger_are_ignored(self):
        text = "```\n%s\n```\n%s\n" % (line("1", A, B), line("2", A, B))
        self.assertEqual(["2"], units(read_ledger(text, PATTERN)))

    def test_a_pattern_whose_groups_may_be_absent_skips_the_line_instead_of_raising(self):
        optional = r"^Task (\S+): complete(?: \(commits ([0-9a-f]{7,64}))?(?:\.\.([0-9a-f]{7,64}))?"
        text = "Task 1: complete\nTask 2: complete (commits %s\nTask 3: complete (commits %s..%s)\n" % (A[:7], A[:7], B[:7])
        self.assertEqual([LedgerEntry("3", A[:7], B[:7])], read_ledger(text, optional))

    def test_a_unit_named_twice_keeps_both_ranges_in_file_order(self):
        text = "\n".join([line("1", A, B), line("2", A, B), line("1", B, A)])
        self.assertEqual([("1", A[:7], B[:7]), ("2", A[:7], B[:7]), ("1", B[:7], A[:7])], [tuple(entry) for entry in read_ledger(text, PATTERN)])


def units(entries):
    return [entry.unit for entry in entries]


class OwnerTest(unittest.TestCase):
    PLAN = "docs/plans/p.md"

    def names(self, raw, worktree="/wt", project="/proj"):
        return owned_plan(raw, worktree, project, (self.PLAN,))

    def test_plan_path_marker_and_first_line_match_in_absolute_and_relative_forms(self):
        for raw in ("docs/plans/p.md", "docs/plans/./p.md\n", "/wt/docs/plans/p.md", "/proj/docs/plans/p.md"):
            self.assertEqual(self.PLAN, self.names(raw), raw)
        self.assertIsNone(self.names("docs/plans/q.md"))
        self.assertIsNone(self.names("/elsewhere/docs/plans/p.md"))

    def test_an_absolute_path_outside_both_roots_matches_an_absolute_plan(self):
        self.assertEqual("/elsewhere/p.md", owned_plan("/elsewhere/p.md", "/wt", "/proj", ("/elsewhere/p.md",)))

    def test_the_plan_a_ledger_names_is_the_one_of_several(self):
        self.assertEqual("docs/plans/b.md", owned_plan("docs/plans/b.md", "/wt", "/proj", ("docs/plans/a.md", "docs/plans/b.md")))


class FixtureTest(unittest.TestCase):
    def test_the_fixture_keeps_the_upstream_header_and_line_shape(self):
        with open(FIXTURE, encoding="utf-8") as handle:
            text = handle.read()
        self.assertTrue(text.startswith(LEDGER_HEADER_PREFIX))
        self.assertEqual(["1", "2"], units(read_ledger(text.format(base1=A, head1=B, base2=A, head2=B), PATTERN)))


class LedgerRepoTest(ProjectTestCase):
    def setUp(self):
        super().setUp()
        with open(os.path.join(self.root, ".git", "info", "exclude"), "a", encoding="utf-8") as exclude:
            exclude.write(".superpowers/\n.worktrees/\n")
        self.project = Project(self.root, run_process)
        self.history = GitHistory(self.root, run_process)
        self.adapter = ProfileAdapter(load_profiles("/nonexistent-presets", [PROFILE]).profiles[0])

    def ledger(self, *lines, root=None, owner=PLAN_PATH, workspace=WORKSPACE, header=None):
        base = root or self.root
        folder = os.path.join(base, *workspace.split("/"))
        os.makedirs(folder, exist_ok=True)
        text = (header if header is not None else LEDGER_HEADER_PREFIX + " " + PLAN_PATH) + "\n" + "\n".join(lines) + "\n"
        with open(os.path.join(folder, "progress.md"), "w", encoding="utf-8") as handle:
            handle.write(text)
        if owner is not None:
            with open(os.path.join(folder, "plan-path"), "w", encoding="utf-8") as handle:
                handle.write(owner + "\n")

    def read(self, project=None, ranges=None):
        self.write(PLAN_PATH, PLAN)
        return self.adapter.read(project or self.project, ranges or self.history, (PLAN_PATH,))

    def three_commits(self):
        return self.commit("base"), self.commit("one", {"a.txt": "1\n"}), self.commit("two", {"b.txt": "2\n"})

    def test_range_expands_to_full_hashes_and_excludes_the_base(self):
        base, one, two = self.three_commits()
        self.assertEqual([one, two], self.history.range(base[:7], two[:7]))
        self.assertEqual([two], self.history.range(one, two))

    def test_base_in_the_fixture_is_the_commit_before_the_task(self):
        base, one, two = self.three_commits()
        with open(FIXTURE, encoding="utf-8") as handle:
            text = handle.read().format(base1=base[:7], head1=one[:7], base2=one[:7], head2=two[:7])
        self.assertEqual([("1", base[:7], one[:7]), ("2", one[:7], two[:7])], [tuple(entry) for entry in read_ledger(text, PATTERN)])
        self.assertEqual([one], self.history.range(base[:7], one[:7]))

    def test_range_call_uses_end_of_options(self):
        calls = []

        def spy(arguments, cwd):
            calls.append(arguments)
            return run_process(arguments, cwd)

        base, one, _ = self.three_commits()
        GitHistory(self.root, spy).range(base, one)
        rev_list = next(call for call in calls if "rev-list" in call)
        self.assertEqual(["rev-list", "--reverse", "--end-of-options", "%s..%s" % (base, one)], rev_list[-4:])

    def test_an_unknown_hash_raises_in_the_history(self):
        self.three_commits()
        with self.assertRaises(EstimateError):
            self.history.range("1234567", "7654321")

    def test_unknown_hash_is_reported_not_raised_by_the_adapter(self):
        self.three_commits()
        self.ledger(line("1", "1" * 40, "2" * 40))
        reading = self.read()
        self.assertTrue(reading.units[0].done)
        self.assertEqual((), reading.commits)
        self.assertEqual(1, len([entry for entry in reading.missing if "1111111" in entry or "task 1" in entry.lower()]))

    def test_ledger_complete_marks_unit_done_even_with_unticked_plan(self):
        base, one, two = self.three_commits()
        self.ledger(line("1", base, one))
        reading = self.read()
        self.assertEqual([("1", True), ("2", False)], [(unit.id, unit.done) for unit in reading.units])
        self.assertEqual((one,), reading.commits)
        self.assertEqual(1, reading.completed)

    def test_id_matches_the_ledger_and_key_matches_the_hours(self):
        base, one, _ = self.three_commits()
        self.ledger(line("2", base, one))
        reading = self.read()
        self.assertEqual([("1", "tokenizer", False), ("2", "parser", True)], [(unit.id, unit.key, unit.done) for unit in reading.units])

    def test_commits_after_the_last_head_are_candidates_not_claims(self):
        base, one, two = self.three_commits()
        self.ledger(line("1", base, one))
        reading = self.read()
        self.assertEqual((one,), reading.commits)
        self.assertEqual((two,), reading.candidates)

    def test_in_place_ledger_in_the_main_checkout_is_found(self):
        base, one, _ = self.three_commits()
        self.ledger(line("1", base, one))
        self.assertEqual((one,), self.read().commits)

    def test_ledger_in_another_worktree_is_found_from_the_main_checkout(self):
        base = self.commit("base")
        wt = os.path.join(self.base, "wt")
        git(self.root, "worktree", "add", "-q", wt, "-b", "feature")
        git(wt, "commit", "-q", "--allow-empty", "-m", "task one")
        one = git(wt, "rev-parse", "HEAD").strip()
        git(wt, "commit", "-q", "--allow-empty", "-m", "after")
        after = git(wt, "rev-parse", "HEAD").strip()
        self.ledger(line("1", base, one), root=os.path.realpath(wt))
        self.assertIn(os.path.realpath(wt), [os.path.realpath(root) for root in self.history.worktree_roots()])
        reading = self.read()
        self.assertEqual([True, False], [unit.done for unit in reading.units])
        self.assertEqual((one,), reading.commits)
        self.assertEqual((after,), reading.candidates)

    def test_ledger_of_another_plan_is_not_used(self):
        base, one, _ = self.three_commits()
        self.ledger(line("1", base, one), owner="docs/superpowers/plans/other.md", header="# SDD ledger — plan: docs/superpowers/plans/other.md",
                    workspace=".superpowers/sdd/2026-12-01-parser-plans-2")
        self.ledger(line("2", base, one), workspace=WORKSPACE)
        self.assertEqual([False, True], [unit.done for unit in self.read().units])

    def test_first_line_names_the_owner_when_there_is_no_marker(self):
        base, one, _ = self.three_commits()
        self.ledger(line("1", base, one), owner=None)
        self.assertEqual([True, False], [unit.done for unit in self.read().units])

    def test_ledger_symlink_pointing_outside_the_worktree_is_ignored(self):
        base, one, _ = self.three_commits()
        outside = os.path.join(self.base, "outside-progress.md")
        with open(outside, "w", encoding="utf-8") as handle:
            handle.write(LEDGER_HEADER_PREFIX + " " + PLAN_PATH + "\n" + line("1", base, one) + "\n")
        folder = os.path.join(self.root, *WORKSPACE.split("/"))
        os.makedirs(folder)
        os.symlink(outside, os.path.join(folder, "progress.md"))
        reading = self.read()
        self.assertEqual([False, False], [unit.done for unit in reading.units])
        self.assertEqual((), reading.commits)

    def test_a_plan_path_marker_that_links_outside_the_worktree_is_not_read(self):
        base, one, _ = self.three_commits()
        self.ledger(line("1", base, one), owner=None, header=LEDGER_HEADER_PREFIX + " docs/superpowers/plans/other.md")
        outside = os.path.join(self.base, "outside-marker")
        with open(outside, "w", encoding="utf-8") as handle:
            handle.write(PLAN_PATH + "\n")
        os.symlink(outside, os.path.join(self.root, *WORKSPACE.split("/"), "plan-path"))
        self.assertEqual([False, False], [unit.done for unit in self.read().units])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs named pipes")
    def test_a_pipe_named_like_the_ledger_or_its_marker_is_skipped_without_blocking(self):
        base, one, _ = self.three_commits()
        self.ledger(line("1", base, one), owner=None)
        os.remove(os.path.join(self.root, *WORKSPACE.split("/"), "progress.md"))
        os.mkfifo(os.path.join(self.root, *WORKSPACE.split("/"), "progress.md"))
        other = ".superpowers/sdd/other"
        self.ledger(line("1", base, one), owner=None, workspace=other)
        os.mkfifo(os.path.join(self.root, *other.split("/"), "plan-path"))
        reading = self.read()
        self.assertEqual(([True, False], ()), ([unit.done for unit in reading.units], reading.missing))

    def test_a_glob_folder_that_links_out_of_the_worktree_is_not_walked(self):
        base, one, _ = self.three_commits()
        elsewhere = os.path.join(self.base, "elsewhere")
        folder = os.path.join(elsewhere, "sdd", "2026-12-01-parser")
        os.makedirs(folder)
        with open(os.path.join(folder, "progress.md"), "w", encoding="utf-8") as handle:
            handle.write(LEDGER_HEADER_PREFIX + " " + PLAN_PATH + "\n" + line("1", base, one) + "\n")
        os.symlink(elsewhere, os.path.join(self.root, ".superpowers"))
        self.assertEqual(([False, False], ()), ([unit.done for unit in self.read().units], self.read().commits))

    def test_a_unit_named_twice_claims_both_ranges_and_the_last_line_decides_the_candidates(self):
        base, one, two = self.three_commits()
        self.ledger(line("1", base, one), line("2", one, two), line("1", base, one))
        reading = self.read()
        self.assertEqual((one, two), reading.commits)
        self.assertEqual((), reading.candidates)

    def test_a_task_id_that_two_plans_share_is_done_only_in_the_plan_its_ledger_names(self):
        base, one, _ = self.three_commits()
        other = "docs/superpowers/plans/2026-12-02-other.md"
        self.write(other, PLAN)
        self.ledger(line("1", base, one))
        self.write(PLAN_PATH, PLAN)
        reading = self.adapter.read(self.project, self.history, (PLAN_PATH, other))
        self.assertEqual([(PLAN_PATH, True), (PLAN_PATH, False), (other, False), (other, False)],
                         [(path, unit.done) for path, unit in zip((PLAN_PATH, PLAN_PATH, other, other), reading.units)])

    def test_an_unclosed_fence_in_the_ledger_is_reported(self):
        base, one, _ = self.three_commits()
        self.ledger(line("1", base, one), "```", line("2", one, one))
        reading = self.read()
        self.assertEqual([True, False], [unit.done for unit in reading.units])
        self.assertEqual(1, len([entry for entry in reading.missing if "unclosed code fence" in entry]))

    def test_missing_ledger_is_silent(self):
        self.three_commits()
        reading = self.read()
        self.assertEqual(((), ()), (reading.commits, reading.missing))

    def test_unreadable_range_is_a_missing_line_not_an_exception(self):
        class Broken:
            def worktree_roots(self):
                return [self_.root]

            def range(self, base, head):
                raise EstimateError("git rev-list failed: bad")

            def head_of(self, root):
                raise EstimateError("git rev-parse failed: bad")

        self_ = self
        self.ledger(line("1", A, B))
        reading = self.read(ranges=Broken())
        self.assertTrue(reading.units[0].done)
        self.assertEqual((), reading.commits)
        self.assertTrue(any("rev-list failed" in entry for entry in reading.missing))

    def test_outside_git_the_ledger_marks_units_done_and_skips_ranges_without_crashing(self):
        project = SimpleNamespace(root=self.root, in_git=False, read_text=self.project.read_text)

        class Never:
            def __getattr__(self, name):
                raise AssertionError("ranges are never resolved outside git: " + name)

        self.ledger(line("1", A, B))
        reading = self.read(project=project, ranges=Never())
        self.assertEqual([True, False], [unit.done for unit in reading.units])
        self.assertEqual(((), (), ()), (reading.commits, reading.candidates, reading.missing))

    def test_held_keeps_hashes_of_an_unmerged_worktree_branch_and_a_remote_tracking_ref_and_rejects_unreferenced_ones(self):
        base = self.commit("base")
        wt = os.path.join(self.base, "wt")
        git(self.root, "worktree", "add", "-q", wt, "-b", "feature")
        git(wt, "commit", "-q", "--allow-empty", "-m", "on the worktree branch")
        on_branch = git(wt, "rev-parse", "HEAD").strip()
        git(self.root, "checkout", "-q", "--detach")
        stray = self.commit("stray")
        git(self.root, "checkout", "-q", "main")
        remote_only = self.commit("remote only")
        git(self.root, "update-ref", "refs/remotes/origin/work", remote_only)
        git(self.root, "reset", "-q", "--hard", base)
        held = self.history.held([base, on_branch, remote_only, stray])
        self.assertEqual({base, on_branch, remote_only}, held)

    def test_held_runs_one_rev_list_for_any_number_of_hashes(self):
        calls = []

        def spy(arguments, cwd):
            calls.append(arguments)
            return run_process(arguments, cwd)

        hashes = [self.commit("c%d" % number) for number in range(6)]
        spied = GitHistory(self.root, spy)
        self.assertEqual(set(hashes), spied.held(hashes))
        self.assertEqual(1, len([call for call in calls if "rev-list" in call]))
        self.assertEqual(set(), spied.held([]))

    def test_head_of_names_the_checked_out_commit_of_a_root(self):
        base = self.commit("base")
        self.assertEqual(base, self.history.head_of(self.root))


if __name__ == "__main__":
    unittest.main()
