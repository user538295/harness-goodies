"""`read_task_section`, the Python port of `plan-progress.sh --counts`: the task section, the boxes at column 0 and the phases (level-3
headings that hold tasks) are read exactly as the script reads them, fences included."""
import os
import subprocess
import unittest

from estimation.task_section import Task, TaskSection, read_task_section

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "task_sections")
SKILLS_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(SKILLS_DIR, "implement", "scripts", "plan-progress.sh")


def fixture_names():
    return sorted(name[:-3] for name in os.listdir(FIXTURES) if name.endswith(".md"))


def read_fixture(name):
    with open(os.path.join(FIXTURES, name + ".md"), encoding="utf-8") as handle:
        return handle.read()


def expected_counts(name):
    with open(os.path.join(FIXTURES, name + ".expected"), encoding="utf-8") as handle:
        return handle.read().split()


def counts_of(section):
    if section is None:
        return ["NO_SECTION"]
    if not section.tasks:
        return ["EMPTY_SECTION"]
    done = sum(task.done for task in section.tasks)
    return ["PHASES=" + ("" if section.phases is None else str(section.phases)), "TASKS=%d" % len(section.tasks), "COMPLETED=%d" % done]


class TaskSectionTest(unittest.TestCase):
    def test_flat_list_has_no_phases(self):
        section = read_task_section("## Tasks\n- [ ] a\n- [x] b\n")
        self.assertIsNone(section.phases)
        self.assertEqual((Task("a", False), Task("b", True)), section.tasks)

    def test_phases_count_only_headings_with_tasks(self):
        section = read_task_section("## Tasks\n### P1\n- [ ] a\n### P2\ntext\n### P3\n- [x] b\n")
        self.assertEqual(2, section.phases)
        self.assertEqual(2, len(section.tasks))

    def test_checked_and_unchecked_boxes_count(self):
        section = read_task_section("## Tasks\n- [x] a\n- [X] b\n- [ ] c\n")
        self.assertEqual([True, True, False], [task.done for task in section.tasks])

    def test_task_and_task_breakdown_headings_are_recognized(self):
        for heading in ("## Task", "## TASKS", "## Task Breakdown  ", "## task breakdown"):
            with self.subTest(heading=heading):
                self.assertEqual(1, len(read_task_section(heading + "\n- [ ] a\n").tasks))
        self.assertIsNone(read_task_section("## Task list\n- [ ] a\n"))
        self.assertIsNone(read_task_section("### Tasks\n- [ ] a\n"))

    def test_no_section_returns_none(self):
        self.assertIsNone(read_task_section("# Title\n\n- [ ] a\n"))

    def test_empty_section_has_no_tasks(self):
        self.assertEqual(TaskSection(None, ()), read_task_section("## Tasks\n\nnothing\n"))

    def test_indented_boxes_are_not_tasks(self):
        section = read_task_section("## Tasks\n  - [ ] a\n\t- [x] b\n")
        self.assertEqual(TaskSection(None, ()), section)

    def test_boxes_outside_the_section_are_ignored(self):
        section = read_task_section("- [ ] a\n## Tasks\n- [x] b\n## Other\n- [ ] c\n")
        self.assertEqual((Task("b", True),), section.tasks)

    def test_fenced_boxes_count_like_the_script_does(self):
        section = read_task_section("## Tasks\n```\n- [ ] in fence\n```\n")
        self.assertEqual((Task("in fence", False),), section.tasks)

    def test_a_heading_with_nothing_after_it_is_no_section(self):
        self.assertIsNone(read_task_section("## Tasks"))
        self.assertIsNone(read_task_section("## Tasks\n## Other\n- [ ] a\n"))

    def test_a_trailing_blank_line_makes_the_section_recognized(self):
        self.assertEqual(TaskSection(None, ()), read_task_section("## Tasks\n\n"))

    def test_boxes_before_the_first_phase_heading_count_as_a_phase(self):
        self.assertEqual(2, read_task_section("## Tasks\n- [ ] a\n### P\n- [ ] b\n").phases)

    def test_matches_golden_counts_for_every_fixture(self):
        for name in fixture_names():
            with self.subTest(fixture=name):
                self.assertEqual(expected_counts(name), counts_of(read_task_section(read_fixture(name))))

    @unittest.skipUnless(os.path.isfile(SCRIPT), "skills/implement is absent")
    def test_matches_plan_progress_script_on_every_fixture(self):
        for name in fixture_names():
            with self.subTest(fixture=name):
                result = subprocess.run(["bash", SCRIPT, "--counts", os.path.join(FIXTURES, name + ".md")],
                                        capture_output=True, text=True)
                if result.returncode == 0:
                    scripted = result.stdout.split()
                else:
                    scripted = ["NO_SECTION"] if "no recognized task section" in result.stderr else ["EMPTY_SECTION"]
                self.assertEqual(scripted, counts_of(read_task_section(read_fixture(name))))


if __name__ == "__main__":
    unittest.main()
