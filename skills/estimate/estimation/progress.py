"""Where a feature stands, as pure functions of its counts (`collect` wires them to the stored feature). A feature read through a
profile adapter (estimator hours, units that are done by the toolkit's own record) starts with its first done unit, is delivered when
every unit is done and every document of the set was read, and is never lowered once delivered, because a deleted ledger leaves its
units unticked. An own-format feature follows the ticks of its task section."""
from estimation.features import DELIVERED, ESTIMATED, IN_PROGRESS
from estimation.store import DATA_FOLDER


def _planning(path, docs, recognized):
    """Whether `path` is planning, not work: one of `docs`, a path `recognized` as an adapter's document, or an estimate file."""
    return path in docs or recognized(path) or path == DATA_FOLDER or path.startswith(DATA_FOLDER + "/")


def work_started(changes, docs, recognized):
    """Whether any of the claimed commits (`changes`: their CommitChanges) changes a file that is no planning document: none of
    `docs` (the documents of every stored feature), no path `recognized` (a function of a path) as a document of an adapter's set,
    nothing under the estimate folder. Commits that change only plans, specs, tickets and estimates are planning, never work."""
    documents = set(docs)
    return any(not _planning(change.path, documents, recognized) for commit in changes for change in commit.files)


def _counted(completed, tasks):
    """Whether the document gives both counts."""
    return tasks is not None and completed is not None


def document_status(status, completed, tasks):
    """The status of an own-format feature, which takes the ticks as they are (counts the document does not give leave the status
    as it is)."""
    if not _counted(completed, tasks):
        return status
    if completed == tasks:
        return DELIVERED
    return IN_PROGRESS if completed else status


def profile_status(status, completed, tasks, *, started, complete):
    """The status of a feature read through a profile adapter, forward only: in progress with its first done unit, or when `started`
    (a claimed commit changed a file outside its documents), delivered when every unit is done and the set was read `complete`."""
    if status == DELIVERED:
        return status
    if _counted(completed, tasks) and completed:
        return DELIVERED if completed == tasks and complete else IN_PROGRESS
    return IN_PROGRESS if started and status == ESTIMATED else status


def document_needs_resize(updated_story_points, completed, tasks):
    """Whether an own-format feature has every task ticked and no size after delivery yet."""
    return updated_story_points is None and _counted(completed, tasks) and completed == tasks


def profile_needs_resize(status, updated_story_points):
    """Whether a profile feature was delivered, by its stored `status` (the live units may be gone with the ledger), and has no size
    after delivery yet."""
    return updated_story_points is None and status == DELIVERED
