"""The git-history adapter (S28): the share of file changes that land in the most-changed tenth of the files, read from `git log`; a folder
outside git, or a history too short to say anything, is unavailable and never an error."""
import os
import subprocess
import tempfile
import unittest

from scoring.adapters.base import OK, UNAVAILABLE, measure_items, score_for
from scoring.adapters.git_history import GitHistoryAdapter
from scoring.aggregate import TYPE_JUDGED_TOOL_UNAVAILABLE, TYPE_MEASURED, build_rows
from scoring.environment import Environment, ProcessResult
from scoring import rubric as rubric_module
from scoring.validator import MergeResult
from tests.support import RUBRIC_PATH, make_files

GIT = "/usr/bin/git"
ITEM = "git-history-01"
NOT_A_REPOSITORY = ProcessResult(128, "", "fatal: not a git repository")


def history(*commits):
    """The `git log --name-only --format=` text of commits, each a list of changed files, separated by the blank lines git prints."""
    return "\n\n".join("\n".join(files) for files in commits) + "\n"


def changes(counts):
    """One commit per change so file `name` appears `counts[name]` times."""
    return [[name] for name, count in counts.items() for _ in range(count)]


class FakeGit:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def __call__(self, argv, cwd):
        self.calls.append((argv, cwd))
        return self.result


def adapter_with(result, installed=True):
    run = FakeGit(result)
    return GitHistoryAdapter(lambda name: GIT if installed and name == "git" else None, run), run


# ten files: a.py changed 8 times, nine others once: top decile (1 file) holds 8 of 17 changes
TEN_FILES = {"a.py": 8, **{"f%d.py" % number: 1 for number in range(9)}}


class HistoryValueTest(unittest.TestCase):
    def test_value_is_percent_of_changes_in_the_top_tenth_of_files(self):
        adapter, run = adapter_with(ProcessResult(0, history(*changes(TEN_FILES)), ""))
        measurement = adapter.measure("/p", ITEM)
        self.assertEqual((measurement.status, measurement.itemId), (OK, ITEM))
        self.assertAlmostEqual(measurement.value, 100 * 8 / 17, places=1)
        self.assertIn("a.py", measurement.evidence)
        self.assertIn("8", measurement.evidence)

    def test_top_tenth_rounds_up_to_whole_files(self):
        counts = {"a.py": 4, "b.py": 3, **{"f%d.py" % number: 1 for number in range(10)}}  # 12 files -> top 2 files hold 7 of 17
        adapter, _ = adapter_with(ProcessResult(0, history(*changes(counts)), ""))
        self.assertAlmostEqual(adapter.measure("/p", ITEM).value, 100 * 7 / 17, places=1)

    def test_one_commit_touching_many_files_counts_each_file_once(self):
        adapter, _ = adapter_with(ProcessResult(0, history(["a.py"] + ["f%d.py" % n for n in range(9)], ["a.py"]), ""))
        self.assertAlmostEqual(adapter.measure("/p", ITEM).value, 100 * 2 / 11, places=1)

    def test_git_is_called_on_the_project_with_log_only(self):
        adapter, run = adapter_with(ProcessResult(0, history(*changes(TEN_FILES)), ""))
        adapter.measure("/p", ITEM)
        argv, cwd = run.calls[0]
        self.assertEqual((argv[0], cwd, "log" in argv), (GIT, "/p", True))
        self.assertEqual([call[0][1] for call in run.calls[1:]], ["--version"])  # the version probe is the only other process

    def test_the_hotspot_figure_maps_to_the_rubric_bands(self):
        spec = next(item for item in rubric_module.load(RUBRIC_PATH).items if item.id == ITEM).measured
        self.assertEqual([score_for(spec, value) for value in (20, 50, 90)], [5, 3, 1])


class HistoryUnavailableTest(unittest.TestCase):
    def test_git_non_git_project_is_unavailable(self):
        adapter, _ = adapter_with(NOT_A_REPOSITORY)
        measurement = adapter.measure("/p", ITEM)
        self.assertEqual((measurement.status, measurement.value, measurement.tool), (UNAVAILABLE, None, "git-history"))

    def test_git_not_installed_is_unavailable(self):
        adapter, run = adapter_with(NOT_A_REPOSITORY, installed=False)
        self.assertFalse(adapter.available())
        self.assertEqual(adapter.measure("/p", ITEM).status, UNAVAILABLE)
        self.assertEqual(run.calls, [])

    def test_history_too_short_to_rank_files_is_unavailable(self):
        adapter, _ = adapter_with(ProcessResult(0, history(*changes({"a.py": 3, "b.py": 1})), ""))
        self.assertEqual(adapter.measure("/p", ITEM).status, UNAVAILABLE)

    def test_empty_history_is_unavailable(self):
        adapter, _ = adapter_with(ProcessResult(0, "", ""))
        self.assertEqual(adapter.measure("/p", ITEM).status, UNAVAILABLE)

    def test_needs_no_network(self):
        self.assertFalse(adapter_with(NOT_A_REPOSITORY)[0].requires_network())


def git(folder, *arguments):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *arguments], cwd=folder,
                   check=True, capture_output=True, text=True)


class RealGitTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.rubric = rubric_module.load(RUBRIC_PATH)
        self.environment = Environment()

    def history_row(self, project):
        adapter = GitHistoryAdapter(self.environment.which, self.environment.run)
        outcome = measure_items(self.rubric, (adapter,), project)
        rows = build_rows(self.rubric, MergeResult((), ()), outcome.results, ())
        return outcome, next(row for row in rows if row.itemId == ITEM)

    def test_non_git_folder_row_is_judged_and_labelled(self):
        make_files(self.folder, {"a.py": "x = 1\n"})
        outcome, row = self.history_row(self.folder)
        self.assertEqual(row.type, TYPE_JUDGED_TOOL_UNAVAILABLE)
        self.assertEqual(outcome.results, ())

    def test_real_repository_row_is_measured(self):
        git(self.folder, "init", "-q")
        names = ["f%d.py" % number for number in range(10)]
        make_files(self.folder, {name: "0\n" for name in names})
        git(self.folder, "add", ".")
        git(self.folder, "commit", "-q", "-m", "first")
        for step in range(1, 4):
            make_files(self.folder, {"f0.py": "%d\n" % step})
            git(self.folder, "commit", "-q", "-am", "edit %d" % step)
        outcome, row = self.history_row(self.folder)
        self.assertEqual((row.type, row.evidence.startswith("most changed: f0.py")), (TYPE_MEASURED, True))
        self.assertEqual(len(outcome.results), 1)
        self.assertTrue(outcome.toolsRan[0].startswith("git-history"))

    def test_repository_without_commits_is_unavailable(self):
        git(self.folder, "init", "-q")
        self.assertEqual(self.history_row(self.folder)[0].results, ())
