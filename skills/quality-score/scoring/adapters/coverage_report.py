"""The coverage adapter (contract C3, S7): reads the line coverage of a report that already exists in the project. It never runs the project's
tests or any tool, so it needs no installed tool and no network; a project without a readable report has no measurement, and the item falls
back to judged. The evidence names the report and the day it was written, so a stale report shows as stale in the workbook: there is no age
limit, because a checkout resets file times and any limit would misjudge a fresh clone."""
import json
import os
import re
from datetime import datetime
from typing import Callable, Optional

from scoring.adapters.base import Measurement, MeasuringAdapter, OK, UNAVAILABLE

TOOL_NAME = "coverage report"
PERCENT = 100
MAX_PERCENT = 100
COBERTURA_LINE_RATE = re.compile(r"<coverage\b[^>]*?\bline-rate=\"([^\"]+)\"")
LCOV_FOUND = "LF:"
LCOV_HIT = "LH:"
EVIDENCE = "%s (written %s)"


def _number(value) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _percent(value) -> Optional[float]:
    number = _number(value)
    return number if number is not None and 0 <= number <= MAX_PERCENT else None  # also rejects nan


def _cobertura(text: str) -> Optional[float]:
    found = COBERTURA_LINE_RATE.search(text)
    rate = _number(found.group(1)) if found else None
    return None if rate is None else _percent(rate * PERCENT)


def _lcov(text: str) -> Optional[float]:
    found = hit = 0
    for line in text.splitlines():
        if line.startswith(LCOV_FOUND):
            found += _count(line[len(LCOV_FOUND):])
        elif line.startswith(LCOV_HIT):
            hit += _count(line[len(LCOV_HIT):])
    return _percent(PERCENT * hit / found) if found else None


def _count(text: str) -> int:
    return int(text) if text.strip().isdigit() else 0


def _json_at(*path: str) -> Callable[[str], Optional[float]]:
    def parse(text: str) -> Optional[float]:
        try:
            value = json.loads(text)
            for key in path:
                value = value[key]
        except (ValueError, KeyError, TypeError):
            return None
        return _percent(value)
    return parse


# Known report locations in the order they are tried: the coverage.py and Istanbul/jest defaults, as written by their standard report commands.
REPORTS = (
    ("coverage.xml", _cobertura),
    ("coverage/cobertura-coverage.xml", _cobertura),
    ("coverage.json", _json_at("totals", "percent_covered")),
    ("coverage/coverage-summary.json", _json_at("total", "lines", "pct")),
    ("lcov.info", _lcov),
    ("coverage/lcov.info", _lcov),
)


class CoverageReportAdapter(MeasuringAdapter):
    tool_id = "coverage"

    def available(self) -> bool:
        return True  # reading a file needs no tool; a missing report shows up as an unavailable measurement

    def version(self, project_path: str) -> Optional[str]:
        return None

    def measure(self, project_path: str, item_id: str) -> Measurement:
        for relative, parse in REPORTS:
            value = _read(os.path.join(project_path, *relative.split("/")), parse)
            if value is not None:
                return Measurement(item_id, OK, value, TOOL_NAME, None, _evidence(project_path, relative))
        return Measurement(item_id, UNAVAILABLE, None, TOOL_NAME)


def _read(path: str, parse: Callable[[str], Optional[float]]) -> Optional[float]:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return parse(handle.read())
    except OSError:  # no such report, or a folder of that name
        return None


def _evidence(project_path, relative):
    modified = os.path.getmtime(os.path.join(project_path, *relative.split("/")))
    return EVIDENCE % (relative, datetime.fromtimestamp(modified).date().isoformat())
