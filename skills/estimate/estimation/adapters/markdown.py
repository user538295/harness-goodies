"""A line scanner that skips fenced code blocks, so a heading, a checkbox or a link inside a sample is never read as the document's own."""
import re
from dataclasses import dataclass
from typing import Iterator

FENCE_MARKERS = ("```", "~~~")
LINE_SCAN_LIMIT = 2000
MAX_FENCE_INDENT = 3
FENCE_RUN = re.compile(r"^ {0,%d}(`{3,}|~{3,})(.*)$" % MAX_FENCE_INDENT)


@dataclass(frozen=True)
class Line:
    number: int  # 1-based
    text: str    # cut at LINE_SCAN_LIMIT


def _fence(text):
    """(the run of fence characters, what follows) of a line that opens or closes a fence, else None."""
    found = FENCE_RUN.match(text)
    if not found:
        return None
    run, rest = found.groups()
    if run[0] == FENCE_MARKERS[0][0] and "`" in rest:  # a backtick fence's info string holds no backtick
        return None
    return run, rest


def scan_lines(text):
    """The lines of `text` outside fenced code blocks (the fence lines excluded); a fence closes only on a line of the same
    character, at least as long as the opening one and with nothing after it; an unclosed fence runs to the end."""
    opened = None
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw[:LINE_SCAN_LIMIT]
        fence = _fence(line)
        if opened is None:
            if fence:
                opened = fence[0]
                continue
            yield Line(number, line)
        elif fence and fence[0][0] == opened[0] and len(fence[0]) >= len(opened) and not fence[1].strip():
            opened = None
