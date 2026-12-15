"""Measured signals for the judge (contract C1 `signals`): a judged item that lists signal ids in the rubric (the AI slop item: duplication,
unresolvable imports, stub markers) gets their values and a few file:line examples in its prompt, as evidence to check in the code. A signal
is a hint, never a score. `gather` computes only the signals that a judged item applying to the project asks for, once each; a signal that
cannot be measured (the duplication tool is not installed or failed) is still listed, as "not measured", so the judge knows it was not
checked. The scans read source text only and the duplication tool is the C3 adapter; nothing here runs project code."""
from typing import Dict, Tuple

from scoring.adapters.base import OK
from scoring.adapters.duplication import DuplicationAdapter
from scoring.adapters.scans import SignalCount, scan_stub_markers, scan_unresolvable_imports
from scoring.judge_prompts import judged_items
from scoring.rubric import DUPLICATION_SIGNAL, STUB_MARKERS_SIGNAL, UNRESOLVABLE_IMPORTS_SIGNAL

DUPLICATION_WITH_EXAMPLE = "duplicated lines: %.1f%% (largest clone: %s)"
DUPLICATION_PERCENT = "duplicated lines: %.1f%%"
DUPLICATION_NOT_MEASURED = "duplicated lines: not measured (the duplication tool is not installed or gave no result)"
EXAMPLES = " (%s)"
EXAMPLE_SEPARATOR = ", "


def _count_line(signal: SignalCount) -> str:
    return "%s: %d" % (signal.name, signal.count) + (EXAMPLES % EXAMPLE_SEPARATOR.join(signal.evidence) if signal.evidence else "")


def _duplication_line(project_path, environment, item_id) -> str:
    measurement = DuplicationAdapter(environment.which, environment.run).measure(project_path, item_id)
    if measurement.status != OK:
        return DUPLICATION_NOT_MEASURED
    return DUPLICATION_WITH_EXAMPLE % (measurement.value, measurement.evidence) if measurement.evidence else DUPLICATION_PERCENT % measurement.value


def _unresolvable_imports_line(project_path, environment, item_id) -> str:
    return _count_line(scan_unresolvable_imports(project_path))


def _stub_markers_line(project_path, environment, item_id) -> str:
    return _count_line(scan_stub_markers(project_path))


# the rubric loader accepts only these ids, so every signal of a loaded item has a line here
SIGNAL_LINES = {DUPLICATION_SIGNAL: _duplication_line, UNRESOLVABLE_IMPORTS_SIGNAL: _unresolvable_imports_line,
                STUB_MARKERS_SIGNAL: _stub_markers_line}


def gather(rubric, layers, project_path, environment) -> Dict[str, Tuple[str, ...]]:
    """`{signal id: prompt lines}` for the signals that the judged items applying to a project with `layers` ask for."""
    signals: Dict[str, Tuple[str, ...]] = {}
    for item in judged_items(rubric, layers):
        for signal_id in item.signals:
            if signal_id not in signals:
                signals[signal_id] = (SIGNAL_LINES[signal_id](project_path, environment, item.id),)
    return signals
