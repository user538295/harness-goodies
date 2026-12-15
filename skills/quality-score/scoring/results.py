"""The judges' result files of a run: reading them and reporting what `validate` tells the host to do next. A file that cannot be used (missing,
not JSON, not a result, a slice id the plan does not have) is a problem to report, never a reason to end the run: the other slices stay judged and
the host asks for that slice again."""
from dataclasses import dataclass
from typing import Dict, List, Tuple

from scoring.errors import JudgmentError
from scoring.validator import SliceResult, find_shortfalls, parse_slice_result, validate


@dataclass(frozen=True)
class Problem:
    file: str
    error: str


def read_results(paths, slice_ids) -> Tuple[List[SliceResult], List[Problem]]:
    """The usable results of the files at `paths`, in order, and the problem of each file that is not usable. `slice_ids` are the plan's."""
    results, problems = [], []
    for path in paths:
        try:
            with open(path, encoding="utf-8") as handle:
                result = parse_slice_result(handle.read())
        except (OSError, ValueError) as error:
            problems.append(Problem(path, "cannot read result: %s" % (getattr(error, "strerror", None) or error)))
            continue
        except JudgmentError as error:
            problems.append(Problem(path, str(error)))
            continue
        if result.sliceId in slice_ids:
            results.append(result)
        else:
            problems.append(Problem(path, "slice id %r is not in the plan (slices: %s)" % (result.sliceId, ", ".join(slice_ids))))
    return results, problems


def _still_rejected(project_path, results):
    """`{id of a result in the list: its rejections}`, leaving out an item that a result of the same slice answered validly: the merge keeps
    that later valid answer, so it needs no new round."""
    checked = [(result, validate(project_path, result)) for result in results]
    answered = {(result.sliceId, score.itemId)
                for result, rejected in checked for score in result.scores if score.itemId not in {item.itemId for item in rejected}}
    return {id(result): [item for item in rejected if (result.sliceId, item.itemId) not in answered] for result, rejected in checked}


def validation_report(run_plan, results, problems) -> List[Dict]:
    """The `validate` entries: per usable result its slice, the items to judge again and the files of the slice no result of it lists as read;
    per unusable file its path and error; per slice of the plan without any result, all of its files as unread."""
    rejected = _still_rejected(run_plan.project_path, results)
    unread = {shortfall.sliceId: list(shortfall.unreadFiles)
              for shortfall in find_shortfalls(run_plan.slice_plan, results, run_plan.project_path)}
    report = [{"sliceId": result.sliceId, "rescore": [{"itemId": item.itemId, "reason": item.reason} for item in rejected[id(result)]],
               "unreadFiles": unread.get(result.sliceId, [])} for result in results]
    report.extend({"file": problem.file, "error": problem.error} for problem in problems)
    answered = {result.sliceId for result in results}
    report.extend({"sliceId": slice_id, "rescore": [], "unreadFiles": files} for slice_id, files in unread.items() if slice_id not in answered)
    return report
