"""Segment-aware globs for the adapters' document patterns."""
import re

ANY_FOLDERS = "**"
NOT_A_SLASH = "[^/]*"
ONE_NON_SLASH = "[^/]"
WILDCARDS = "*?"


def glob_to_regex(glob):
    """The regex of a project-relative glob (use `fullmatch`): `*` and `?` never match `/`, `**/` matches any number of folders
    (none included) and a trailing `**` matches anything below."""
    parts, position = [], 0
    while position < len(glob):
        if glob.startswith(ANY_FOLDERS + "/", position):
            parts.append("(?:.*/)?")
            position += len(ANY_FOLDERS) + 1
        elif glob.startswith(ANY_FOLDERS, position):
            parts.append(".*")
            position += len(ANY_FOLDERS)
        elif glob[position] == "*":
            parts.append(NOT_A_SLASH)
            position += 1
        elif glob[position] == "?":
            parts.append(ONE_NON_SLASH)
            position += 1
        else:
            parts.append(re.escape(glob[position]))
            position += 1
    return re.compile("".join(parts), re.DOTALL)


def glob_root(glob):
    """The folder before the first wildcard of a glob ('' when the glob starts in the project root)."""
    wild = min((glob.find(mark) for mark in WILDCARDS if mark in glob), default=len(glob))
    return glob[:wild].rpartition("/")[0]
