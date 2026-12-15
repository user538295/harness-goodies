"""Size advisor (contract C2): turns a project's size into an advisory warning and into Run Info facts. The warning never blocks:
the run always continues, and the cost is warned about, never capped."""
from dataclasses import dataclass
from typing import Optional, Tuple

LARGE_PROJECT_FILES = 2000
LARGE_PROJECT_TOKENS = 1_000_000  # judge agents read every file, so the estimated tokens are the cost driver
FILES_FACT, LINES_FACT, TOKENS_FACT = "Project files", "Project lines", "Estimated tokens"
WARNING_TEMPLATE = ("this project is large (%d files, %d lines, about %d tokens): reading every file takes long and costs "
                    "many tokens; the run continues and the cost is not capped")


@dataclass(frozen=True)
class SizeWarning:
    message: str
    blocking: bool = False  # advisory only


def warn(profile) -> Optional[SizeWarning]:
    """A warning when the project reaches a size threshold, else None."""
    size = profile.size
    if size.files < LARGE_PROJECT_FILES and size.estimated_tokens < LARGE_PROJECT_TOKENS:
        return None
    return SizeWarning(WARNING_TEMPLATE % (size.files, size.lines, size.estimated_tokens))


def size_facts(profile) -> Tuple[Tuple[str, int], ...]:
    """The size and cost facts Run Info lists, as (label, value) rows."""
    size = profile.size
    return (FILES_FACT, size.files), (LINES_FACT, size.lines), (TOKENS_FACT, size.estimated_tokens)
