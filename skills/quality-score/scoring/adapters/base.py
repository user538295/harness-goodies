"""The measuring adapter base (contract C3) and the measure step. An adapter knows one tool: whether it is installed, whether it looks
things up online, and the raw number it gives for one item. It never executes project code: the only processes an adapter spawns are the
tool itself (and its version probe), through the injected `run`; `which` finds the tool. `score_for` turns a tool number into 1-5
through the rubric thresholds (the bands are defined in `scoring.rubric`). `measure_items` runs every measured item whose adapter is
available (and, if it needs the network, only when the user opted in); an item with no result is simply left out, so aggregation types
it "judged (tool unavailable)" and the judge scores it from the code."""
import os
import re
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Tuple

from scoring.aggregate import MeasuredResult
from scoring.environment import TIMED_OUT_CODE
from scoring.rubric import MEASURED, SCORE_BANDS, MeasuredSpec, Rubric

OK = "ok"
UNAVAILABLE = "unavailable"
VERSION_PATTERN = re.compile(r"\d+(?:\.\d+)+\S*")
RATIONALE = "measured by %s: %s"
NOTE_TIMED_OUT = "%s timed out and was stopped; its item is judged from the code instead"


@dataclass(frozen=True)
class Measurement:
    itemId: str
    status: str
    value: Optional[float]
    tool: str
    toolVersion: Optional[str] = None
    evidence: Optional[str] = None
    note: Optional[str] = None  # why an unavailable measurement is unavailable, when the user should be told


@dataclass(frozen=True)
class MeasureOutcome:
    """What the measure step hands on: the scored results, the Run Info lists of tools that ran and of those that checked online, and the
    notes of measurements that failed (the run goes on without them)."""
    results: Tuple[MeasuredResult, ...]
    toolsRan: Tuple[str, ...]
    onlineChecks: Tuple[str, ...]
    notes: Tuple[str, ...] = ()


def score_for(spec: MeasuredSpec, value: float) -> int:
    """The 1-5 score of `value`. Thresholds are the inclusive upper bounds of bands 1-4 of the better-is-higher scale; for a lower-is-better
    tool they are the inclusive upper bounds of bands 5-2, so a value equal to a threshold gets the better band."""
    below = sum(1 for threshold in spec.thresholds if value > threshold)  # thresholds the value has passed
    return below + 1 if spec.higher_is_better else SCORE_BANDS - below


class MeasuringAdapter:
    """Subclass per tool: set `tool_id` (the rubric's `toolId`), `executable` and `version_args`, and implement `measure`."""
    tool_id = ""
    executable = ""
    version_args: Tuple[str, ...] = ("--version",)

    def __init__(self, which: Callable, run: Callable):
        self._which = which
        self._run = self._watched(run)
        self._version: Optional[str] = None
        self._timed_out: List[str] = []

    def _watched(self, run: Callable) -> Callable:
        """`run`, remembering the tools it had to stop for running too long, so that their items can say why they are judged."""
        def watched(argv, cwd):
            result = run(argv, cwd)
            if result.code == TIMED_OUT_CODE:
                self._timed_out.append(os.path.basename(argv[0]))
            return result
        return watched

    def available(self) -> bool:
        return self._which(self.executable) is not None

    def requires_network(self) -> bool:
        return False

    def measure(self, project_path: str, item_id: str) -> Measurement:
        raise NotImplementedError

    def version(self, project_path: str) -> Optional[str]:
        """The tool's version from its version probe; None when it prints none."""
        if self._version is None and self.available():
            result = self._run([self._which(self.executable), *self.version_args], project_path)
            found = VERSION_PATTERN.search(result.stdout) if result.code == 0 else None
            self._version = found.group(0) if found else ""
        return self._version or None

    def ok(self, item_id: str, value: float, project_path: str, evidence: Optional[str] = None) -> Measurement:
        return Measurement(item_id, OK, value, self.tool_id, self.version(project_path), evidence)

    def unavailable(self, item_id: str, note: Optional[str] = None) -> Measurement:
        timed_out = NOTE_TIMED_OUT % self._timed_out[0] if self._timed_out else None
        return Measurement(item_id, UNAVAILABLE, None, self.tool_id, note=note or timed_out)


def _label(measurement: Measurement) -> str:
    return "%s %s" % (measurement.tool, measurement.toolVersion) if measurement.toolVersion else measurement.tool


def _number(value: float) -> str:
    return "%g" % value


def measure_items(rubric: Rubric, adapters: Iterable[MeasuringAdapter], project_path: str, network_allowed: bool = False) -> MeasureOutcome:
    """Measures every measured rubric item that has an available adapter (network adapters only when `network_allowed`)."""
    by_tool = {adapter.tool_id: adapter for adapter in adapters}
    results, ran, online, notes = [], [], [], []
    for item in rubric.items:
        if item.type != MEASURED:
            continue
        adapter = by_tool.get(item.measured.tool_id)
        if adapter is None or not adapter.available() or (adapter.requires_network() and not network_allowed):
            continue
        measurement = adapter.measure(project_path, item.id)
        if measurement.status != OK or measurement.value is None:
            if measurement.note and measurement.note not in notes:
                notes.append(measurement.note)
            continue
        label = _label(measurement)
        results.append(MeasuredResult(item.id, score_for(item.measured, measurement.value), measurement.evidence or "",
                                      RATIONALE % (label, _number(measurement.value))))
        for names in (ran, online) if adapter.requires_network() else (ran,):
            if label not in names:
                names.append(label)
    return MeasureOutcome(tuple(results), tuple(ran), tuple(online), tuple(notes))
