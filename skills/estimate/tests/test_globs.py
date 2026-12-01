"""`Glob`: segment-aware globs where `*` and `?` never cross a `/` and a `**` segment crosses folders; matching never backtracks
without bound."""
import time
import unittest

from estimation.adapters.globs import GLOB_MAX_LENGTH, Glob, glob_root

SLOWEST_MATCH_SECONDS = 1.0


def matches(glob, path):
    return Glob(glob).fullmatch(path)


class GlobTest(unittest.TestCase):
    def test_star_does_not_cross_a_slash(self):
        self.assertTrue(matches("docs/*.md", "docs/a.md"))
        self.assertFalse(matches("docs/*.md", "docs/sub/a.md"))
        self.assertFalse(matches("docs/?.md", "docs/ab.md"))
        self.assertFalse(matches("a?b", "a/b"))

    def test_double_star_crosses_folders(self):
        self.assertTrue(matches("docs/**/a.md", "docs/x/y/a.md"))
        self.assertTrue(matches("docs/**/a.md", "docs/a.md"))
        self.assertTrue(matches("docs/**", "docs/x/y.md"))
        self.assertFalse(matches("docs/**/a.md", "other/x/a.md"))

    def test_dot_folders_match_literally(self):
        self.assertTrue(matches(".scratch/*/issues/*.md", ".scratch/feature/issues/01-a.md"))
        self.assertFalse(matches(".scratch/*.md", "xscratch/a.md"))
        self.assertFalse(matches("a.md", "aXmd"))

    def test_a_leading_double_star_matches_at_any_depth_and_in_the_root(self):
        self.assertTrue(matches("**/issues/*.md", "issues/a.md"))
        self.assertTrue(matches("**/issues/*.md", "x/y/issues/a.md"))
        self.assertFalse(matches("**/issues/*.md", "x/issues/y/a.md"))

    def test_adjacent_double_stars_count_once(self):
        self.assertTrue(matches("**/**/a.md", "a.md"))
        self.assertTrue(matches("**/**/a.md", "x/y/a.md"))
        self.assertFalse(matches("**/**/a.md", "x/y/b.md"))

    def test_question_mark_and_star_match_inside_a_segment(self):
        self.assertTrue(matches("0?-*.md", "01-parser.md"))
        self.assertFalse(matches("0?-*.md", "1-parser.md"))
        self.assertTrue(matches("a*b*c", "aXXbYYc"))
        self.assertFalse(matches("a*b*c", "aXXbYY"))
        self.assertTrue(matches("*", "anything"))

    def test_regex_metacharacters_in_a_glob_are_literal(self):
        self.assertTrue(matches("docs/a+b(1).md", "docs/a+b(1).md"))
        self.assertFalse(matches("docs/a.md", "docs/aXmd"))
        self.assertFalse(matches("a|b", "a"))

    def test_a_pattern_made_to_backtrack_is_answered_at_once(self):
        slow = "*a" * (GLOB_MAX_LENGTH // 2 - 1) + "*b"
        deep = "**/a/" * (GLOB_MAX_LENGTH // 5 - 1) + "x.md"
        started = time.monotonic()
        self.assertFalse(matches(slow, "a" * 400 + "c"))
        self.assertFalse(matches(deep, "/".join(["a"] * 60) + "/y.md"))
        self.assertLess(time.monotonic() - started, SLOWEST_MATCH_SECONDS)


class GlobRootTest(unittest.TestCase):
    def test_the_root_is_the_folder_before_the_first_wildcard(self):
        self.assertEqual("docs/plans", glob_root("docs/plans/*.md"))
        self.assertEqual(".scratch", glob_root(".scratch/*/issues/*.md"))
        self.assertEqual("docs", glob_root("docs/spec.md"))

    def test_a_glob_that_starts_with_a_wildcard_is_rooted_in_the_project(self):
        self.assertEqual("", glob_root("**/issues/*.md"))
        self.assertEqual("", glob_root("*.md"))
