import unittest

from textkit import parse_duration


class ParseDurationTest(unittest.TestCase):
    def test_hours_and_minutes_are_added_up(self):
        self.assertEqual(5400, parse_duration("1h30m"))

    def test_seconds_alone(self):
        self.assertEqual(45, parse_duration("45s"))


if __name__ == "__main__":
    unittest.main()
