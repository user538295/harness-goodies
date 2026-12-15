"""Size advisor (contract C2): turns a project's size into an advisory warning and into Run Info facts. The warning never blocks:
the run always continues, and the cost is warned about, never capped."""
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple, Union


LARGE_PROJECT_FILES = 2000
LARGE_PROJECT_TOKENS = 1_000_000  # judge agents read every file, so the estimated tokens are the cost driver
FILES_FACT, LINES_FACT, TOKENS_FACT = "Project files", "Project lines", "Estimated tokens"
GENERATED_FACT, SKIPPED_FOLDERS_FACT = "Generated files left out", "Skipped folders"
EXTRAS_FACT, EXTRAS_SCORED, EXTRAS_OFF = "Extra items", "scored", "switched off"
FOLDER_SEPARATOR = ", "
GENERATED_NOTE_LIMIT = 10  # generated files named in the note; Run Info counts them all
SKIPPED_FOLDERS_LIMIT = 20  # skipped folders named in Run Info before "and N more"
NO_SKIPPED_FOLDERS = "none"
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


def left_out_facts(slice_plan) -> Tuple[Tuple[str, Union[int, str]], ...]:
    """What the judges did not read by design, as Run Info rows: the generated files of this project and the folders skipped in it."""
    folders = slice_plan.skipped_folders
    more = len(folders) - SKIPPED_FOLDERS_LIMIT
    named = FOLDER_SEPARATOR.join(folders[:SKIPPED_FOLDERS_LIMIT]) + (" and %d more" % more if more > 0 else "")
    return (GENERATED_FACT, len(slice_plan.generated_files)), (SKIPPED_FOLDERS_FACT, named or NO_SKIPPED_FOLDERS)


def extras_facts(extras: bool) -> Tuple[Tuple[str, str], ...]:
    """The Run Info row that tells a workbook with the extra items from one without them (`plan --no-extras`)."""
    return ((EXTRAS_FACT, EXTRAS_SCORED if extras else EXTRAS_OFF),)


def generated_files_note(generated: Sequence[str]) -> str:
    """The build note for generated files (lockfiles, minified bundles, source maps) that no judge read: a count and the first few paths."""
    shown = FOLDER_SEPARATOR.join(generated[:GENERATED_NOTE_LIMIT])
    more = len(generated) - GENERATED_NOTE_LIMIT
    return "%d generated file(s) were left out of judging: %s%s" % (len(generated), shown, " and %d more" % more if more > 0 else "")
