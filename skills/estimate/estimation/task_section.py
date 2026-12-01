"""The task section of a plan, read in Python with the rules of `plan-progress.sh --counts` (its source is
`skills/implement/scripts/task_section.awk` and `plan-progress.sh`): the lines under a level-2 heading named `Tasks`, `Task` or
`Task breakdown`; a task is a checkbox line at column 0; a phase is a level-3 heading whose block holds tasks. Like the script this
does not skip fenced code, and a heading with no line after it before the next level-2 heading (or the end) is not a section."""
import re
from dataclasses import dataclass, field

SECTION_HEADINGS = ("## task", "## tasks", "## task breakdown")
LEVEL_2_PREFIX = "## "
PHASE_PREFIX = "### "
TASK_LINE = re.compile(r"- \[([ xX])\]")
TASK_TITLE_START = len("- [ ]")
HEADING = re.compile(r"#{1,6}\s")


@dataclass(frozen=True)
class Task:
    """`heading` (the nearest heading line above the box inside the section) and `block` (the box line and the lines up to the next
    column-0 box or heading) describe where the task stands; they take no part in equality."""
    title: str
    done: bool
    heading: str | None = field(default=None, compare=False)
    block: tuple[str, ...] = field(default=(), compare=False)


@dataclass
class _OpenTask:
    """A task whose block is still growing."""
    title: str
    done: bool
    heading: str | None
    block: list

    def closed(self):
        return Task(self.title, self.done, self.heading, tuple(self.block))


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
    heading = None
    open_task = None

    def close():
        nonlocal open_task
        if open_task is not None:
            tasks.append(open_task.closed())
            open_task = None

    for line in _lines(text):
        if line.startswith(LEVEL_2_PREFIX):
            close()
            in_section = line.rstrip().lower() in SECTION_HEADINGS
            heading = None
            continue
        if not in_section:
            continue
        has_section = True
        if line.startswith(PHASE_PREFIX):
            close()
            phases += block_tasks > 0
            block_tasks = 0
            has_phases = True
            heading = line
            continue
        match = TASK_LINE.match(line)
        if match:
            close()
            open_task = _OpenTask(line[TASK_TITLE_START:].strip(), match.group(1) != " ", heading, [line])
            block_tasks += 1
        elif HEADING.match(line):
            close()
            heading = line
        elif open_task is not None:
            open_task.block.append(line)
    close()
    if not has_section:
        return None
    if has_phases:
        phases += block_tasks > 0
    return TaskSection(phases if has_phases and tasks else None, tuple(tasks))
