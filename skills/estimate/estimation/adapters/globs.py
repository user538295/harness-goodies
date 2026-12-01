"""Segment-aware globs for the adapters' document patterns, matched without regexes so that a hostile pattern cannot backtrack."""
SEPARATOR = "/"
ANY_FOLDERS = "**"
ANY_CHARACTERS = "*"
ONE_CHARACTER = "?"
WILDCARDS = ANY_CHARACTERS + ONE_CHARACTER
GLOB_MAX_LENGTH = 200


def _segment_matches(pattern, text):
    """Whether one path segment matches one glob segment (`*` any characters, `?` one); the matching steps back to the last `*` only,
    so it takes at most len(pattern) * len(text) steps."""
    at, position, star, resume = 0, 0, None, 0
    while position < len(text):
        if at < len(pattern) and pattern[at] == ANY_CHARACTERS:
            star, resume = at, position
            at += 1
        elif at < len(pattern) and pattern[at] in (ONE_CHARACTER, text[position]):
            at += 1
            position += 1
        elif star is not None:
            at, resume = star + 1, resume + 1
            position = resume
        else:
            return False
    return pattern[at:].strip(ANY_CHARACTERS) == ""


class Glob:
    """A project-relative glob: `*` and `?` never match `/`, a `**` segment matches any number of folders (none included; a last one
    matches anything below)."""

    def __init__(self, glob):
        self.segments = glob.split(SEPARATOR)

    def fullmatch(self, path):
        """Whether the whole of `path` matches."""
        parts = path.split(SEPARATOR)
        known = {}

        def matches(at, position):
            if (at, position) not in known:
                known[(at, position)] = self._matches(at, position, parts, matches)
            return known[(at, position)]

        return matches(0, 0)

    def _matches(self, at, position, parts, matches):
        if at == len(self.segments):
            return position == len(parts)
        segment = self.segments[at]
        if segment == ANY_FOLDERS:
            if at == len(self.segments) - 1:
                return position < len(parts)
            return any(matches(at + 1, skipped) for skipped in range(position, len(parts) + 1))
        return position < len(parts) and _segment_matches(segment, parts[position]) and matches(at + 1, position + 1)


def glob_root(glob):
    """The folder before the first wildcard of a glob ('' when the glob starts in the project root, so a scan starts there)."""
    wild = min((glob.find(mark) for mark in WILDCARDS if mark in glob), default=len(glob))
    return glob[:wild].rpartition(SEPARATOR)[0]
