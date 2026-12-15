"""Evidence validator and merge (contract C5). A score needs a matched anchor and at least one reference to a real file inside the project at a line within
the file; an item with a defect goes back for one re-score and, when still invalid, becomes an unscored row. Slices that read fewer files than the slice plan
assigned, or failed, are reported as shortfalls. An item several slices answered gets the mean of their scores, each weighted by the slice's
estimated tokens."""
import json
import os
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from scoring.errors import JudgmentError
from scoring.judge_prompts import SlicePlan

MIN_SCORE = 1
MAX_SCORE = 5
MIN_SLICE_WEIGHT = 1  # a slice of empty files still has a vote, a tiny one
UNSCORED_RATIONALE = "unscored: no valid evidence"


@dataclass(frozen=True)
class EvidenceRef:
    file: str
    line: int


@dataclass(frozen=True)
class JudgedScore:
    itemId: str
    score: Optional[int]
    notApplicable: bool
    matchedAnchor: Optional[str]
    evidence: Tuple[EvidenceRef, ...]
    rationale: str


@dataclass(frozen=True)
class Rejection:
    itemId: str
    reason: str


@dataclass(frozen=True)
class SliceResult:
    sliceId: str
    scores: Tuple[JudgedScore, ...]
    assignedFiles: Tuple[str, ...]
    filesRead: Tuple[str, ...]
    malformed: Tuple[Rejection, ...] = ()  # items whose entry is not of the result shape: set aside, to be judged again


@dataclass(frozen=True)
class Shortfall:
    sliceId: str
    unreadFiles: Tuple[str, ...]


@dataclass(frozen=True)
class MergeResult:
    scores: Tuple[JudgedScore, ...]
    shortfalls: Tuple[Shortfall, ...]


UNKNOWN_ITEM = "(no item id)"


class _ItemError(Exception):
    """One item of a judge result is not of the result shape; the file is still usable."""

    def __init__(self, item_id: str, message: str):
        super().__init__(f"{item_id!r} {message}")
        self.item_id = item_id


def _whole(value) -> Optional[int]:
    """`value` as an integer when it is one (a whole number written as a float, `4.0`, counts); None for anything else."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return int(value) if isinstance(value, float) and value.is_integer() else None


def _fail(message: str):
    raise JudgmentError(f"judge result: {message}")


def _list_of(document: dict, key: str, default: Optional[list] = None) -> list:
    value = document.get(key, default)
    if not isinstance(value, list):
        _fail(f"{key!r} must be a list")
    return value


def _strings(document: dict, key: str) -> Tuple[str, ...]:
    values = _list_of(document, key, [])
    if not all(isinstance(v, str) for v in values):
        _fail(f"{key!r} must hold strings")
    return tuple(values)


def _evidence_refs(raw: dict, item_id: str) -> Tuple[EvidenceRef, ...]:
    evidence = raw.get("evidence", [])
    if not isinstance(evidence, list):
        raise _ItemError(item_id, "evidence must be a list")
    refs = []
    for ref in evidence:
        line = _whole(ref.get("line")) if isinstance(ref, dict) else None
        if line is None or not isinstance(ref.get("file"), str):
            raise _ItemError(item_id, "evidence needs a string 'file' and an integer 'line'")
        refs.append(EvidenceRef(ref["file"], line))
    return tuple(refs)


def _parse_score(raw) -> JudgedScore:
    if not isinstance(raw, dict) or not isinstance(raw.get("itemId"), str):
        raise _ItemError(UNKNOWN_ITEM, "each score needs a string 'itemId'")
    item_id = raw["itemId"]
    score, anchor = raw.get("score"), raw.get("matchedAnchor")
    if score is not None and _whole(score) is None:
        raise _ItemError(item_id, "score must be an integer")
    if anchor is not None and not isinstance(anchor, str):
        raise _ItemError(item_id, "matchedAnchor must be a string")
    if not isinstance(raw.get("notApplicable"), bool):
        raise _ItemError(item_id, "needs a boolean 'notApplicable'")
    refs = _evidence_refs(raw, item_id)
    rationale = raw.get("rationale")
    if not isinstance(rationale, str):
        raise _ItemError(item_id, "needs a string 'rationale'")
    return JudgedScore(item_id, None if score is None else _whole(score), raw["notApplicable"], anchor, refs, rationale)


def _document(text: str):
    """The first JSON object in `text`: a judge may wrap its answer in a code fence or a sentence."""
    start = text.find("{")
    if start < 0:
        _fail("not valid JSON")
    try:
        return json.JSONDecoder().raw_decode(text, start)[0]
    except RecursionError:
        _fail("JSON is nested too deeply")
    except ValueError:
        _fail("not valid JSON")


def parse_slice_result(text: str) -> SliceResult:
    """Parse a judge's JSON answer. A file that is no result at all raises a one-line JudgmentError; an item that is not of the result shape
    does not: it is set aside in `malformed`, so one slip never discards the judging of the other items."""
    document = _document(text)
    if not isinstance(document, dict) or not isinstance(document.get("sliceId"), str):
        _fail("expected an object with a string 'sliceId'")
    scores, malformed = [], []
    for raw in _list_of(document, "scores"):
        try:
            scores.append(_parse_score(raw))
        except _ItemError as error:
            malformed.append(Rejection(error.item_id, f"judge result: {error}"))
    return SliceResult(document["sliceId"], tuple(scores), _strings(document, "assignedFiles"), _strings(document, "filesRead"), tuple(malformed))


class _Evidence:
    """Checks evidence references against one project; line counts are read once per file."""

    def __init__(self, project_path: str):
        self.root = os.path.realpath(project_path)
        self._lines: Dict[str, int] = {}

    def _line_count(self, path: str) -> int:
        if path not in self._lines:
            with open(path, "rb") as handle:
                data = handle.read()
            self._lines[path] = data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
        return self._lines[path]

    def _ref_defect(self, ref: EvidenceRef) -> Optional[str]:
        try:
            path = os.path.realpath(os.path.join(self.root, ref.file))
            if os.path.commonpath([self.root, path]) != self.root:
                return f"{ref.file!r} is outside the project"
            if not os.path.isfile(path):
                return f"{ref.file!r} does not exist"
            if not 1 <= ref.line <= self._line_count(path):
                return f"{ref.file!r}:{ref.line} is outside the file"
        except (ValueError, OSError):
            return f"{ref.file!r} cannot be read"
        return None

    def defect(self, item: JudgedScore) -> Optional[str]:
        if item.notApplicable:
            return "notApplicable cannot come with a score" if item.score is not None else None
        if item.score is None or not MIN_SCORE <= item.score <= MAX_SCORE:
            return f"score must be {MIN_SCORE}-{MAX_SCORE}"
        if not item.matchedAnchor or not item.matchedAnchor.strip():
            return "no matched anchor"
        if not item.evidence:
            return "no evidence reference"
        for ref in item.evidence:
            defect = self._ref_defect(ref)
            if defect:
                return defect
        return None


def validate(project_path: str, result: SliceResult) -> List[Rejection]:
    """The items of a slice result to send back for re-scoring: the malformed ones first, then those whose evidence is rejected."""
    checker = _Evidence(project_path)
    return [*result.malformed, *(Rejection(item.itemId, defect) for item in result.scores if (defect := checker.defect(item)))]


def _round_half_up_weighted_mean(values: List[int], weights: List[int]) -> int:
    total = sum(weights)
    return (2 * sum(value * weight for value, weight in zip(values, weights)) + total) // (2 * total)


def _combine(item_id: str, entries: List[Tuple[int, JudgedScore]]) -> JudgedScore:
    """One row from the valid per-slice answers of an item, each with the weight of its slice (in slice order); no answer makes an unscored
    row. A slice counts as much as the text it read: a one-file slice does not outvote a slice that read most of the code."""
    if not entries:
        return JudgedScore(item_id, None, False, None, (), UNSCORED_RATIONALE)
    evidence = tuple(dict.fromkeys(ref for _, item in entries for ref in item.evidence))
    rationale = " | ".join(item.rationale for _, item in entries)
    scored = [(weight, item) for weight, item in entries if not item.notApplicable]
    if not scored:
        return JudgedScore(item_id, None, True, None, evidence, rationale)
    score = _round_half_up_weighted_mean([item.score for _, item in scored], [weight for weight, _ in scored])
    closest = min(scored, key=lambda entry: abs(entry[1].score - score))[1]
    return JudgedScore(item_id, score, False, closest.matchedAnchor, evidence, rationale)


class JudgmentMerger:
    """Merges all judge attempts of a run (first pass and re-scores, in order) against the slice plan."""

    def __init__(self, project_path: str, slice_plan: SlicePlan):
        self._checker = _Evidence(project_path)
        self._plan = slice_plan
        self._order = {part.id: number for number, part in enumerate(slice_plan.slices)}
        self._weights = {part.id: max(part.estimated_tokens, MIN_SLICE_WEIGHT) for part in slice_plan.slices}

    def merge(self, results: Iterable[SliceResult]) -> MergeResult:
        results = list(results)
        valid: Dict[str, Dict[str, JudgedScore]] = {}
        for result in results:
            for item in result.scores:
                answers = valid.setdefault(item.itemId, {})
                if not self._checker.defect(item):
                    answers[result.sliceId] = item
        rows = tuple(_combine(item_id, [(self._weights.get(slice_id, MIN_SLICE_WEIGHT), answers[slice_id])
                                        for slice_id in sorted(answers, key=self._slice_key)])
                     for item_id, answers in valid.items())
        return MergeResult(rows, find_shortfalls(self._plan, results, self._checker.root))

    def _slice_key(self, slice_id: str):
        return self._order.get(slice_id, len(self._order)), slice_id


def relative_path(path: str, project_path: str) -> str:
    """`path` as the plan names a file: relative to the project and '/'-separated; an absolute path inside the project loses the project
    folder and `./` is dropped, a path outside the project stays as it is."""
    root = os.path.realpath(project_path)
    relative = os.path.relpath(os.path.realpath(os.path.join(root, path)), root)
    return path if relative == os.pardir or relative.startswith(os.pardir + os.sep) else relative.replace(os.sep, "/")


def find_shortfalls(slice_plan: SlicePlan, results: Iterable[SliceResult], project_path: str) -> Tuple[Shortfall, ...]:
    """The slices of the plan with assigned files that no result of that slice lists as read (a slice without any result has all of them).
    A file counts as read however the agent wrote its path: relative, with `./`, or absolute inside `project_path`."""
    read: Dict[str, set] = {}
    for result in results:
        read.setdefault(result.sliceId, set()).update(relative_path(path, project_path) for path in result.filesRead)
    shortfalls = []
    for part in slice_plan.slices:
        seen = read.get(part.id, set())
        unread = tuple(path for path in part.files if path not in seen)
        if unread:
            shortfalls.append(Shortfall(part.id, unread))
    return tuple(shortfalls)
