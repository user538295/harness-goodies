"""Measuring-tool adapters (contract C3), one module per tool."""

from scoring.adapters.complexity import ComplexityAdapter
from scoring.adapters.coverage_report import CoverageReportAdapter
from scoring.adapters.cycles import CycleAdapter
from scoring.adapters.dependency_audit import DependencyAuditAdapter, OutdatedDependencyAdapter
from scoring.adapters.duplication import DuplicationAdapter
from scoring.adapters.git_history import GitHistoryAdapter


def measuring_adapters(environment, online=False):
    """The adapters of a run, built on the environment's `which` and `run`; each tool's adapter module adds itself here. `online` is the
    user's opt-in for lookups that leave the machine: without it the dependency audit does nothing."""
    return (CoverageReportAdapter(environment.which, environment.run), GitHistoryAdapter(environment.which, environment.run),
            DependencyAuditAdapter(environment.which, environment.run, online),
            OutdatedDependencyAdapter(environment.which, environment.run, online), ComplexityAdapter(environment.which, environment.run),
            DuplicationAdapter(environment.which, environment.run), CycleAdapter(environment.which, environment.run))
