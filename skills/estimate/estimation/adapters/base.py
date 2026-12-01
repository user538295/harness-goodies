"""The shapes an adapter reads a feature's documents into, and what adapters may ask of the rest of the package. An adapter knows one
planning toolkit's documents: which paths are its own, how they group into features, and the task units, hours and git records they
name."""
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class HoursSource(Enum):
    DOC = "doc"            # hours the document itself carries (harness-goodies format)
    ESTIMATE = "estimate"  # hours an estimator sub-agent supplies


@dataclass(frozen=True)
class Unit:
    """One task unit of a feature."""
    id: str                # the toolkit's own id, used only for ledger matching and display
    key: str               # the only identity of hours: the stored `taskHours` key
    title: str
    done: bool
    hours: float | None    # only the document's own hours; None for estimate-hours adapters


@dataclass(frozen=True)
class Reading:
    """What an adapter knows about one feature."""
    adapter: str
    docs: tuple[str, ...]        # the feature's documents, project-relative, sorted
    units: tuple[Unit, ...] | None
    plan_docs: tuple[str, ...]   # the documents that hold the units; never a `brief`
    phases: int | None
    completed: int | None        # done units (own format: ticked boxes)
    doc_hours: float | None      # own format: the sum of the document's `HOURS_LINE` values; None otherwise
    hours_source: HoursSource
    commits: tuple[str, ...]     # full hashes the toolkit's own records name
    candidates: tuple[str, ...]  # commits after the last recorded head up to the worktree HEAD
    files: tuple[str, ...]       # related files the documents name
    missing: tuple[str, ...]
    complete: bool = True        # False when a plan document or ticket of the set could not be read: no `delivered` verdict then

    @property
    def task_count(self):
        """The one task count of a read: its units; None when the documents state no units. The own format also gives None for a
        task section without tasks, a profile read of a plan without units gives 0."""
        if self.units is None:
            return None
        return len(self.units) if self.hours_source is HoursSource.ESTIMATE else len(self.units) or None


@dataclass(frozen=True)
class FeatureSet:
    docs: tuple[str, ...]        # the documents of one feature
    plan_docs: tuple[str, ...]   # the subset that holds the units
    missing: tuple[str, ...]     # this set's diagnostics (unresolvable links, unreadable documents); a path that several profiles
                                 # claim is reported once, in the `missing` of `find-sets`
    complete: bool = True        # False when a document that holds units could not be read, so its units are not in the set


@dataclass(frozen=True)
class SetsResult:
    sets: tuple[FeatureSet, ...]
    missing: tuple[str, ...]     # lines that belong to no set


class Project(Protocol):
    root: str
    in_git: bool

    def read_text(self, path: str) -> str: ...


class RangeResolver(Protocol):
    """The only git access an adapter gets."""

    def worktree_roots(self) -> list[str]: ...

    def range(self, base: str, head: str) -> list[str]: ...

    def head_of(self, root: str) -> str: ...

    def held(self, hashes: Sequence[str]) -> set[str]: ...


class Adapter(Protocol):
    name: str

    def matches(self, path: str) -> bool: ...

    def roots(self) -> tuple[str, ...]: ...

    def sets(self, project: Project, paths: Sequence[str]) -> SetsResult: ...

    def read(self, project: Project, ranges: RangeResolver, docs: tuple[str, ...]) -> Reading: ...
