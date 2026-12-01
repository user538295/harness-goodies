"""Text rules of planning documents that several estimation modules share and that import nothing else of the package: the `· <n>h`
estimate line, the rounding of summed hours and the resolution of a link to a document."""
import posixpath
import re

HOURS_LINE = re.compile(r"^\s*-\s.*·\s*(\d+(?:\.\d+)?)h\s*$", re.MULTILINE)
HOURS_DECIMALS = 2


def link_target(folder, value, paths, by_name):
    """The document a link value names: relative to `folder` (the linking document's), else to the project root, else the document
    of that basename in `folder` (values go stale when a document moves, e.g. from Backlog/ to Completed/). `paths` holds the known
    documents' project-relative paths and `by_name` maps (folder, basename) to such a path; None when nothing matches."""
    for candidate in (posixpath.normpath(posixpath.join(folder, value)), posixpath.normpath(value)):
        if candidate in paths:
            return candidate
    return by_name.get((folder, posixpath.basename(value)))
