import unittest

from textkit import slugify


class SlugifyTest(unittest.TestCase):
    def test_punctuation_and_spaces_become_single_hyphens(self):
        self.assertEqual("hello-world", slugify("Hello,   World!"))

    def test_no_hyphen_is_left_at_either_end(self):
        self.assertEqual("edge-case", slugify("--Edge case--"))

    def test_digits_are_kept(self):
        self.assertEqual("top-10-tips", slugify("Top 10 tips"))


if __name__ == "__main__":
    unittest.main()
