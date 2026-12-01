"""`scan_lines`: the lines outside fenced code blocks, numbered and cut at the scan limit."""
import unittest

from estimation.adapters.markdown import LINE_SCAN_LIMIT, scan_lines


def texts(text):
    return [line.text for line in scan_lines(text)]


class ScanLinesTest(unittest.TestCase):
    def test_fenced_heading_and_box_lines_are_skipped(self):
        text = "# Real\n```\n### Task 1: fake\n- [ ] fake\n```\n- [ ] real\n"
        self.assertEqual(["# Real", "- [ ] real"], texts(text))
        self.assertEqual([1, 6], [line.number for line in scan_lines(text)])

    def test_tilde_and_backtick_fences_are_skipped(self):
        self.assertEqual(["a", "b"], texts("a\n~~~\nx\n~~~\nb\n"))
        self.assertEqual(["a", "b"], texts("a\n```md\nx\n```\nb\n"))

    def test_unclosed_fence_skips_to_the_end(self):
        self.assertEqual(["a"], texts("a\n```\nx\ny\n"))

    def test_longer_outer_fence_is_not_closed_by_a_nested_shorter_one(self):
        text = "a\n````markdown\n```\n- [ ] sample\n```\n- [ ] still sample\n````\nb\n"
        self.assertEqual(["a", "b"], texts(text))

    def test_a_tilde_fence_is_not_closed_by_backticks(self):
        self.assertEqual(["a", "b"], texts("a\n~~~\n```\n- [ ] x\n```\n~~~\nb\n"))

    def test_lines_longer_than_the_limit_are_cut(self):
        (line,) = scan_lines("x" * (LINE_SCAN_LIMIT + 500))
        self.assertEqual(LINE_SCAN_LIMIT, len(line.text))
