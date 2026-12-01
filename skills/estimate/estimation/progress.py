"""Where a feature stands, as pure functions of its counts (`collect` wires them to the stored feature). A feature read through a
profile adapter (`profile=True`: estimator hours, units that are done by the toolkit's own record) starts with its first done unit,
is delivered when every unit is done, and is never lowered once delivered, because a deleted ledger leaves its units unticked. An
own-format feature follows the ticks of its task section."""
from estimation.features import DELIVERED, ESTIMATED, IN_PROGRESS


def work_started(changes, docs):
    """Whether any of the claimed commits (`changes`: their CommitChanges) changes a file that is not one of the feature's `docs`:
    commits that change only the plan, the spec or the tickets are planning, never work."""
    documents = set(docs)
    return any(change.path not in documents for commit in changes for change in commit.files)


def next_status(status, completed, tasks, *, profile, started=False):
    """The status after `completed` of `tasks` units are done: forward only for a profile feature, which also starts when `started`
    (a claimed commit changed a file outside its documents); an own-format feature takes the ticks as they are (counts the
    document does not give leave the status as it is)."""
    if profile and status == DELIVERED:
        return status
    if tasks is not None and completed is not None and completed == tasks and (tasks or not profile):
        return DELIVERED
    if tasks is not None and completed is not None and completed:
        return IN_PROGRESS
    return IN_PROGRESS if profile and started and status == ESTIMATED else status


def needs_resize(status, updated_story_points, completed, tasks, *, profile):
    """Whether the feature was delivered and has no size after delivery yet: a profile feature by its stored `status` (the live
    units may be gone with the ledger), an own-format feature by its ticks (every task ticked)."""
    if updated_story_points is not None:
        return False
    if profile:
        return status == DELIVERED
    return tasks is not None and completed is not None and completed == tasks
