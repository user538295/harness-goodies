"""`find-sets`: the planning-doc sets of the project and whether each is delivered. The files come from git (the tracked and
untracked-not-ignored ones) or, outside git, from a walk that skips hidden and dependency folders; each path goes to the first profile
adapter that matches it, else to the fallback, and the adapter groups its paths into sets; this module lists the files, reads each set
through its adapter and describes the set: the set is delivered when it has units, every one is done and every document that holds
units was read."""
import os
from dataclasses import dataclass

from estimation.adapters.base import Adapter, SetsResult
from estimation.errors import EstimateError
from estimation.line_kinds import VENDORED_SEGMENTS

HIDDEN_PREFIX = "."
GIT_FOLDER = ".git"
NO_PLAN_DOC = "no plan or tasks file with tasks"


def _walked(root):
    """The root-relative paths of the files under `root`, outside hidden and dependency folders."""
    paths = []
    for folder, folders, files in os.walk(root):
        folders[:] = [name for name in folders if not name.startswith(HIDDEN_PREFIX) and name.lower() not in VENDORED_SEGMENTS]
        relative = os.path.relpath(folder, root).replace(os.sep, "/")
        paths += [name if relative == os.curdir else relative + "/" + name for name in files]
    return paths


def _listed(project, history):
    """(the root-relative paths of the project's files, the reason they could not be listed or none)."""
    if not project.in_git:
        return _walked(project.root), []
    try:
        return history.files(), []
    except EstimateError as error:
        return [], [str(error)]


def _root_files(project, root, wanted):
    """The project-relative paths of the files under the adapter folder `root` that `wanted` accepts, dot-folders and git-ignored files
    included; '' is the project root. A root that is absolute, climbs out of the project or resolves outside it lists nothing, and so
    does a file whose real path lies outside the project (a link out of it); folders are not followed through links."""
    if os.path.isabs(root) or os.pardir in root.split("/"):
        return []
    base = os.path.join(project.root, *root.split("/")) if root else project.root
    inside = os.path.realpath(project.root) + os.sep
    if not (os.path.realpath(base) + os.sep).startswith(inside):
        return []
    paths = []
    for folder, folders, files in os.walk(base):
        folders[:] = [name for name in folders if name != GIT_FOLDER and name.lower() not in VENDORED_SEGMENTS]
        relative = os.path.relpath(folder, project.root).replace(os.sep, "/")
        for name in files:
            path = name if relative == os.curdir else relative + "/" + name
            if wanted(path) and os.path.realpath(os.path.join(folder, name)).startswith(inside):
                paths.append(path)
    return paths


def listed(project, history, adapters=()):
    """(the project's file paths: the listing of `_listed` plus the files under each adapter's `roots()` that some adapter matches,
    without duplicates, the reasons they could not be listed)."""
    paths, missing = _listed(project, history)
    seen = set(paths)

    def wanted(path):
        return path not in seen and any(adapter.matches(path) for adapter in adapters)

    for adapter in adapters:
        for root in adapter.roots():
            for path in _root_files(project, root, wanted):
                seen.add(path)
                paths.append(path)
    return paths, missing


def _described(project, adapter, ranges, feature_set, whole_set):
    """The `{"docs", "planDoc", "plan", "delivered", "missing", "adapter", "unitKeys"}` of one set; a profile adapter (`whole_set`)
    reads every document of the set, the fallback its plan doc. A set is delivered when it has units, every one is done and no
    document that holds units was unreadable."""
    docs, missing = list(feature_set.docs), list(feature_set.missing)
    if not feature_set.plan_docs:
        return {"docs": docs, "planDoc": None, "plan": None, "delivered": False, "missing": missing + [NO_PLAN_DOC],
                "adapter": adapter.name, "unitKeys": []}
    plan_doc = feature_set.plan_docs[0]
    reading = adapter.read(project, ranges, feature_set.docs if whole_set else (plan_doc,))
    units = reading.units or ()
    plan = {"phases": reading.phases, "tasks": reading.task_count, "completed": reading.completed,
            "estimatedHours": reading.doc_hours}
    name = os.path.basename(plan_doc)
    delivered = bool(units) and all(unit.done for unit in units) and reading.complete and feature_set.complete
    return {"docs": docs, "planDoc": plan_doc, "plan": plan, "delivered": delivered,
            "missing": missing + ["%s: %s" % (name, line) for line in reading.missing if line not in feature_set.missing],
            "adapter": reading.adapter, "unitKeys": [unit.key for unit in units]}


@dataclass(frozen=True)
class ProfileSets:
    """The project's files split between the profile adapters and what each one groups its share into."""
    served: tuple[tuple[Adapter, SetsResult], ...]  # each profile adapter that serves some path (registry order) with its sets
    rest: tuple[str, ...]                          # the paths no profile adapter matches: the fallback's
    listing: tuple[str, ...]                       # why the files could not be listed
    ungrouped: tuple[str, ...]                     # the lines of the adapters' sets that belong to no set
    claims: tuple[str, ...]                        # a line for every path that several profiles match


def profile_sets(project, history, registry):
    """Lists the project's files, gives each to the first profile adapter that matches it (the rest are the fallback's) and lets
    each adapter group its paths; the folders of the profile adapters are listed too, hidden or git-ignored ones included."""
    paths, listing = listed(project, history, registry.profiles)
    assignment = registry.assign(paths)
    served, ungrouped = [], []
    for adapter, claimed in assignment.served:
        found = adapter.sets(project, claimed)
        served.append((adapter, found))
        ungrouped += found.missing
    return ProfileSets(tuple(served), assignment.rest, tuple(listing), tuple(ungrouped), assignment.missing)


def doc_sets(project, history, registry):
    """The `find-sets` payload: `{"sets", "missing"}`, `missing` naming what kept the project's files from being listed and the
    paths several profiles claim."""
    profiles = profile_sets(project, history, registry)
    described = []
    for adapter, found in profiles.served:
        described += [_described(project, adapter, history, feature_set, True) for feature_set in found.sets]
    fallback = registry.fallback
    found = fallback.sets(project, profiles.rest)
    described += [_described(project, fallback, history, feature_set, False) for feature_set in found.sets]
    return {"sets": described, "missing": list(profiles.listing + profiles.ungrouped + found.missing + profiles.claims)}
