"""Text rules of planning documents that several estimation modules share and that import nothing else of the package: the `· <n>h`
estimate line, the rounding of summed hours, the unique keys of units and the resolution of a link to a document."""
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


def unique_keys(bases):
    """One key per base: the base itself, a repeated one numbered `-2`, `-3`, … skipping every key another unit's own base already is,
    so inserting a duplicate never takes the key of a unit that already has hours."""
    reserved, taken, keys = set(bases), set(), []
    for base in bases:
        key, number = base, 1
        while key in taken or (number > 1 and key in reserved):
            number += 1
            key = "%s-%d" % (base, number)
        taken.add(key)
        keys.append(key)
    return keys
