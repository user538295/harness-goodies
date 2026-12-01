"""The status and re-size signals of `collect`, as pure functions of the counts. A feature read through an adapter starts with its first
done unit and is delivered when every unit is done and the set was read completely (never lowered once delivered); a re-size is due
when it is delivered and has no size after delivery. Own-format features follow the ticks of their task section."""
import unittest

from estimation.features import DELIVERED, ESTIMATED, IN_PROGRESS
from estimation.git_history import CommitChanges, FileChange
from estimation.progress import (document_needs_resize, document_status, profile_needs_resize, profile_status, work_started)

DOCS = ("docs/plan.md", "docs/spec.md")


def commit(*paths):
    return CommitChanges("a" * 40, None, "subject", tuple(FileChange(path, 1, 0) for path in paths))


def status(current, completed, tasks, started=False, complete=True):
    return profile_status(current, completed, tasks, started=started, complete=complete)


def nothing_recognized(path):
    return False


class ProfileFeatureTest(unittest.TestCase):
    def test_a_done_unit_moves_a_profile_feature_to_in_progress(self):
        self.assertEqual(IN_PROGRESS, status(ESTIMATED, 1, 3))

    def test_no_done_unit_keeps_the_status(self):
        self.assertEqual(ESTIMATED, status(ESTIMATED, 0, 3))
        self.assertEqual(IN_PROGRESS, status(IN_PROGRESS, 0, 3))

    def test_every_unit_done_gives_delivered(self):
        self.assertEqual(DELIVERED, status(ESTIMATED, 3, 3))

    def test_every_unit_done_of_an_incomplete_read_is_in_progress_never_delivered(self):
        self.assertEqual(IN_PROGRESS, status(ESTIMATED, 1, 1, complete=False))
        self.assertEqual(IN_PROGRESS, status(IN_PROGRESS, 3, 3, complete=False))

    def test_no_unit_at_all_is_never_delivered(self):
        self.assertEqual(ESTIMATED, status(ESTIMATED, 0, 0))

    def test_stored_delivered_is_not_lowered(self):
        self.assertEqual(DELIVERED, status(DELIVERED, 0, 3))
        self.assertEqual(DELIVERED, status(DELIVERED, 1, 3))
        self.assertEqual(DELIVERED, status(DELIVERED, 3, 3, complete=False))

    def test_resize_is_needed_when_stored_status_is_delivered_and_no_updated_story_points(self):
        self.assertTrue(profile_needs_resize(DELIVERED, None))

    def test_resize_is_not_asked_again_once_updated_story_points_is_set(self):
        self.assertFalse(profile_needs_resize(DELIVERED, 5))

    def test_resize_is_not_due_before_delivery(self):
        self.assertFalse(profile_needs_resize(IN_PROGRESS, None))


class WorkStartedTest(unittest.TestCase):
    def started(self, changes, recognized=nothing_recognized, docs=DOCS):
        return work_started(changes, docs, recognized)

    def test_planning_only_commits_do_not_start_a_profile_feature(self):
        self.assertFalse(self.started([commit("docs/plan.md"), commit("docs/spec.md", "docs/plan.md")]))
        self.assertFalse(self.started([]))
        self.assertEqual(ESTIMATED, status(ESTIMATED, 0, 3, started=False))

    def test_a_claimed_commit_outside_the_documents_marks_a_profile_feature_in_progress(self):
        self.assertTrue(self.started([commit("docs/plan.md"), commit("docs/plan.md", "src/code.py")]))
        self.assertEqual(IN_PROGRESS, status(ESTIMATED, 0, 3, started=True))
        self.assertEqual(IN_PROGRESS, status(ESTIMATED, None, None, started=True))
        self.assertEqual(DELIVERED, status(DELIVERED, 0, 3, started=True))
        self.assertEqual(DELIVERED, status(ESTIMATED, 3, 3, started=True))

    def test_the_estimate_files_are_planning(self):
        self.assertFalse(self.started([commit("docs/plan.md", ".harness-goodies/estimations/x.json", ".harness-goodies/estimation.json")]))

    def test_a_document_of_another_feature_or_another_adapter_set_is_planning(self):
        def recognized(path):
            return path.startswith("docs/superpowers/")

        self.assertFalse(self.started([commit("docs/plan.md", "docs/superpowers/plans/other.md", "docs/other-feature.md")],
                                      recognized, (*DOCS, "docs/other-feature.md")))
        self.assertTrue(self.started([commit("docs/superpowers/plans/other.md", "src/code.py")], recognized))

    def test_a_folder_that_merely_starts_like_the_estimate_folder_is_work(self):
        self.assertTrue(self.started([commit(".harness-goodies-extra/tool.py")]))


class OwnFormatTest(unittest.TestCase):
    def test_own_format_status_and_resize_rules_are_unchanged(self):
        self.assertEqual(IN_PROGRESS, document_status(ESTIMATED, 1, 2))
        self.assertEqual(DELIVERED, document_status(IN_PROGRESS, 2, 2))
        self.assertEqual(ESTIMATED, document_status(ESTIMATED, 0, 2))
        self.assertEqual(IN_PROGRESS, document_status(IN_PROGRESS, 0, 2))
        self.assertEqual(ESTIMATED, document_status(ESTIMATED, None, None))
        self.assertEqual(IN_PROGRESS, document_status(DELIVERED, 1, 2))  # the ticks decide; an own-format status can move back
        self.assertTrue(document_needs_resize(None, 2, 2))
        self.assertFalse(document_needs_resize(5, 2, 2))
        self.assertFalse(document_needs_resize(None, 0, 2))  # boxes unticked: the ticks decide
        self.assertFalse(document_needs_resize(None, None, None))


if __name__ == "__main__":
    unittest.main()
