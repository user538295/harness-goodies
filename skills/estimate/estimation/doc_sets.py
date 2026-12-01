"""`find-sets`: the planning-doc sets of the project and whether each is delivered. The files come from git (the tracked and
untracked-not-ignored ones) or, outside git, from a walk that skips hidden and dependency folders; the adapter groups them into sets
(`HarnessGoodiesAdapter.sets`); this module lists the files, reads each set's plan doc through its adapter and describes the set:
the set is delivered when it has units and every one is done."""
import os

from estimation.errors import EstimateError
from estimation.line_kinds import VENDORED_SEGMENTS

HIDDEN_PREFIX = "."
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


def _described(project, adapter, ranges, feature_set):
    """The `{"docs", "planDoc", "plan", "delivered", "missing", "adapter", "unitKeys"}` of one set."""
    docs, missing = list(feature_set.docs), list(feature_set.missing)
    if not feature_set.plan_docs:
        return {"docs": docs, "planDoc": None, "plan": None, "delivered": False, "missing": missing + [NO_PLAN_DOC],
                "adapter": adapter.name, "unitKeys": []}
    plan_doc = feature_set.plan_docs[0]
    reading = adapter.read(project, ranges, (plan_doc,))
    units = reading.units or ()
    plan = {"phases": reading.phases, "tasks": len(units) or None, "completed": reading.completed,
            "estimatedHours": reading.doc_hours}
    name = os.path.basename(plan_doc)
    return {"docs": docs, "planDoc": plan_doc, "plan": plan, "delivered": plan["completed"] == plan["tasks"],
            "missing": missing + ["%s: %s" % (name, line) for line in reading.missing], "adapter": reading.adapter,
            "unitKeys": [unit.key for unit in units]}


def doc_sets(project, history, registry):
    """The `find-sets` payload: `{"sets", "missing"}`, `missing` naming what kept the project's files from being listed."""
    paths, missing = _listed(project, history)
    adapter = registry.fallback
    result = adapter.sets(project, paths)
    return {"sets": [_described(project, adapter, history, feature_set) for feature_set in result.sets],
            "missing": missing + list(result.missing)}
