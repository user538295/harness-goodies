"""`glob_to_regex`: segment-aware globs where `*` and `?` never cross a `/` and `**` crosses folders."""
import unittest

from estimation.adapters.globs import glob_to_regex


def matches(glob, path):
    return glob_to_regex(glob).fullmatch(path) is not None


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
