"""Where a feature stands, as pure functions of its counts (`collect` wires them to the stored feature). A feature read through a
profile adapter (`profile=True`: estimator hours, units that are done by the toolkit's own record) starts with its first done unit,
is delivered when every unit is done, and is never lowered once delivered, because a deleted ledger leaves its units unticked. An
own-format feature follows the ticks of its task section."""
from estimation.features import DELIVERED, IN_PROGRESS


def next_status(status, completed, tasks, *, profile):
    """The status after `completed` of `tasks` units are done: forward only for a profile feature; an own-format feature takes the
    ticks as they are (counts the document does not give leave the status as it is)."""
    if tasks is None or completed is None:
        return status
    if profile and status == DELIVERED:
        return status
    if completed == tasks and (tasks or not profile):
        return DELIVERED
    return IN_PROGRESS if completed else status


def needs_resize(status, updated_story_points, completed, tasks, *, profile):
    """Whether the feature was delivered and has no size after delivery yet: a profile feature by its stored `status` (the live
    units may be gone with the ledger), an own-format feature by its ticks (every task ticked)."""
    if updated_story_points is not None:
        return False
    if profile:
        return status == DELIVERED
    return tasks is not None and completed is not None and completed == tasks
