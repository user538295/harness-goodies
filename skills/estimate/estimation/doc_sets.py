"""`find-sets`: the planning-doc sets of the project and whether each is delivered. The files come from git (the tracked and
untracked-not-ignored ones) or, outside git, from a walk that skips hidden and dependency folders; each path goes to the first profile adapter
that matches it, else to the fallback, and the adapter groups its paths into sets; this module lists the files, reads each set
through its adapter and describes the set:
the set is delivered when it has units and every one is done."""
import os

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


def _root_files(project, root):
    """The project-relative paths of the files under the adapter folder `root`, dot-folders and git-ignored files included. A
    root that is absolute, climbs out of the project or resolves outside it lists nothing, and so does a file whose real path lies
    outside the project (a link out of it); folders are not followed through links."""
    if not root or os.path.isabs(root) or os.pardir in root.split("/"):
        return []
    base = os.path.join(project.root, *root.split("/"))
    inside = project.root + os.sep
    if not (os.path.realpath(base) + os.sep).startswith(inside):
        return []
    paths = []
    for folder, folders, files in os.walk(base):
        folders[:] = [name for name in folders if name != GIT_FOLDER]
        relative = os.path.relpath(folder, project.root).replace(os.sep, "/")
        paths += [relative + "/" + name for name in files if os.path.realpath(os.path.join(folder, name)).startswith(inside)]
    return paths


def listed(project, history, adapters=()):
    """(the project's file paths: the listing of `_listed` plus the files under each adapter's `roots()`, without duplicates,
    the reasons they could not be listed)."""
    paths, missing = _listed(project, history)
    seen = set(paths)
    for adapter in adapters:
        for root in adapter.roots():
            for path in _root_files(project, root):
                if path not in seen:
                    seen.add(path)
                    paths.append(path)
    return paths, missing


def _described(project, adapter, ranges, feature_set, whole_set):
    """The `{"docs", "planDoc", "plan", "delivered", "missing", "adapter", "unitKeys"}` of one set; a profile adapter (`whole_set`)
    reads every document of the set, the fallback its plan doc."""
    docs, missing = list(feature_set.docs), list(feature_set.missing)
    if not feature_set.plan_docs:
        return {"docs": docs, "planDoc": None, "plan": None, "delivered": False, "missing": missing + [NO_PLAN_DOC],
                "adapter": adapter.name, "unitKeys": []}
    plan_doc = feature_set.plan_docs[0]
    reading = adapter.read(project, ranges, feature_set.docs if whole_set else (plan_doc,))
    units = reading.units or ()
    plan = {"phases": reading.phases, "tasks": len(units) or None, "completed": reading.completed,
            "estimatedHours": reading.doc_hours}
    name = os.path.basename(plan_doc)
    return {"docs": docs, "planDoc": plan_doc, "plan": plan, "delivered": bool(units) and all(unit.done for unit in units),
            "missing": missing + ["%s: %s" % (name, line) for line in reading.missing], "adapter": reading.adapter,
            "unitKeys": [unit.key for unit in units]}


def doc_sets(project, history, registry):
    """The `find-sets` payload: `{"sets", "missing"}`, `missing` naming what kept the project's files from being listed and the
    paths several profiles claim. Each path goes to the first profile adapter that matches it, the rest to the fallback; the
    folders of the profile adapters are listed too, hidden or git-ignored ones included."""
    paths, missing = listed(project, history, registry.profiles)
    assignment = registry.assign(paths)
    described = []
    for adapter, claimed in assignment.served:
        found = adapter.sets(project, claimed)
        described += [_described(project, adapter, history, feature_set, True) for feature_set in found.sets]
        missing += found.missing
    fallback = registry.fallback
    found = fallback.sets(project, assignment.rest)
    described += [_described(project, fallback, history, feature_set, False) for feature_set in found.sets]
    return {"sets": described, "missing": missing + list(found.missing) + list(assignment.missing)}
