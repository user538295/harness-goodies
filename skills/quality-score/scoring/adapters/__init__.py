"""Measuring-tool adapters (contract C3), one module per tool."""

from scoring.adapters.coverage_report import CoverageReportAdapter
from scoring.adapters.git_history import GitHistoryAdapter


def measuring_adapters(environment):
    """The adapters of a run, built on the environment's `which` and `run`; each tool's adapter module adds itself here."""
    return (CoverageReportAdapter(environment.which, environment.run), GitHistoryAdapter(environment.which, environment.run))
