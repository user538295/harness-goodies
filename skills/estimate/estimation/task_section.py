"""The task section of a plan, read in Python with the rules of `plan-progress.sh --counts` (its source is
`skills/implement/scripts/task_section.awk` and `plan-progress.sh`): the lines under a level-2 heading named `Tasks`, `Task` or
`Task breakdown`; a task is a checkbox line at column 0; a phase is a level-3 heading whose block holds tasks. Like the script this
does not skip fenced code, and a heading with no line after it before the next level-2 heading (or the end) is not a section."""
import re
from dataclasses import dataclass

SECTION_HEADINGS = ("## task", "## tasks", "## task breakdown")
LEVEL_2_PREFIX = "## "
PHASE_PREFIX = "### "
TASK_LINE = re.compile(r"- \[([ xX])\]")
TASK_TITLE_START = len("- [ ]")


@dataclass(frozen=True)
class Task:
    title: str
    done: bool


@dataclass(frozen=True)
class TaskSection:
    phases: int | None
    tasks: tuple[Task, ...]


def _lines(text):
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def read_task_section(text: str) -> TaskSection | None:
    """The section's tasks and phases; `None` when no section is recognized; `TaskSection(None, ())` when it holds no task."""
    in_section = False
    has_section = False
    has_phases = False
    phases = 0
    block_tasks = 0
    tasks = []
    for line in _lines(text):
        if line.startswith(LEVEL_2_PREFIX):
            in_section = line.rstrip().lower() in SECTION_HEADINGS
            continue
        if not in_section:
            continue
        has_section = True
        if line.startswith(PHASE_PREFIX):
            phases += block_tasks > 0
            block_tasks = 0
            has_phases = True
            continue
        match = TASK_LINE.match(line)
        if match:
            tasks.append(Task(line[TASK_TITLE_START:].strip(), match.group(1) != " "))
            block_tasks += 1
    if not has_section:
        return None
    if has_phases:
        phases += block_tasks > 0
    return TaskSection(phases if has_phases and tasks else None, tuple(tasks))
