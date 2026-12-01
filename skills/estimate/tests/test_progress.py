"""The status and re-size signals of `collect`, as pure functions of the counts. A feature read through an adapter starts with its first
done unit and is delivered when every unit is done (never lowered once delivered); a re-size is due when it is delivered and has no
size after delivery. Own-format features follow the ticks of their task section."""
import unittest

from estimation.features import DELIVERED, ESTIMATED, IN_PROGRESS
from estimation.progress import needs_resize, next_status


class ProfileFeatureTest(unittest.TestCase):
    def test_a_done_unit_moves_a_profile_feature_to_in_progress(self):
        self.assertEqual(IN_PROGRESS, next_status(ESTIMATED, 1, 3, profile=True))

    def test_no_done_unit_keeps_the_status(self):
        self.assertEqual(ESTIMATED, next_status(ESTIMATED, 0, 3, profile=True))
        self.assertEqual(IN_PROGRESS, next_status(IN_PROGRESS, 0, 3, profile=True))

    def test_every_unit_done_gives_delivered(self):
        self.assertEqual(DELIVERED, next_status(ESTIMATED, 3, 3, profile=True))

    def test_no_unit_at_all_is_never_delivered(self):
        self.assertEqual(ESTIMATED, next_status(ESTIMATED, 0, 0, profile=True))

    def test_stored_delivered_is_not_lowered(self):
        self.assertEqual(DELIVERED, next_status(DELIVERED, 0, 3, profile=True))
        self.assertEqual(DELIVERED, next_status(DELIVERED, 1, 3, profile=True))

    def test_resize_is_needed_when_stored_status_is_delivered_and_no_updated_story_points(self):
        self.assertTrue(needs_resize(DELIVERED, None, 3, 3, profile=True))

    def test_resize_is_not_asked_again_once_updated_story_points_is_set(self):
        self.assertFalse(needs_resize(DELIVERED, 5, 3, 3, profile=True))

    def test_resize_still_fires_when_the_ledger_is_gone_and_boxes_are_unticked(self):
        self.assertTrue(needs_resize(DELIVERED, None, 0, 3, profile=True))

    def test_resize_is_not_due_before_delivery(self):
        self.assertFalse(needs_resize(IN_PROGRESS, None, 3, 3, profile=True))


class OwnFormatTest(unittest.TestCase):
    def test_own_format_status_and_resize_rules_are_unchanged(self):
        self.assertEqual(IN_PROGRESS, next_status(ESTIMATED, 1, 2, profile=False))
        self.assertEqual(DELIVERED, next_status(IN_PROGRESS, 2, 2, profile=False))
        self.assertEqual(ESTIMATED, next_status(ESTIMATED, 0, 2, profile=False))
        self.assertEqual(IN_PROGRESS, next_status(IN_PROGRESS, 0, 2, profile=False))
        self.assertEqual(ESTIMATED, next_status(ESTIMATED, None, None, profile=False))
        self.assertEqual(IN_PROGRESS, next_status(DELIVERED, 1, 2, profile=False))  # the ticks decide; an own-format status can move back
        self.assertTrue(needs_resize(DELIVERED, None, 2, 2, profile=False))
        self.assertTrue(needs_resize(IN_PROGRESS, None, 2, 2, profile=False))  # every task ticked, no size after delivery
        self.assertFalse(needs_resize(DELIVERED, 5, 2, 2, profile=False))
        self.assertFalse(needs_resize(DELIVERED, None, 0, 2, profile=False))  # boxes unticked: the ticks decide
        self.assertFalse(needs_resize(DELIVERED, None, None, None, profile=False))


if __name__ == "__main__":
    unittest.main()
