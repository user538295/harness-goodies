"""The adapters of one command run, loaded on first use: the presets of the skill folder and the user profiles of the project's
estimation.json build the `Registry`; `read_set` is the one way a command reads a document's set. The project's files and the sets
the profile adapters group them into are worked out once per run."""
import dataclasses

from estimation.adapters import build_adapters
from estimation.doc_sets import profile_sets

AMBIGUOUS_BRIEF = "%s: cited by several plans (%s); read on its own"


class AdapterReader:
    def __init__(self, skill_dir, project, store, history):
        self.skill_dir = skill_dir
        self.project = project
        self.store = store
        self.history = history
        self._registry = None
        self._profile_sets = None

    @property
    def registry(self):
        """The registry; the project's profiles are read from the store on the first call only, so a command that never asks
        for adapters never reads (or trips over) them."""
        if self._registry is None:
            self._registry = build_adapters(self.skill_dir, self.store.load().get("adapters"))
        return self._registry

    @property
    def warnings(self):
        """One line for each profile that was skipped as invalid."""
        return list(self.registry.warnings)

    def _sets_of(self, adapter):
        """(the feature sets `adapter` groups the paths assigned to it into, the reasons the files could not be listed); the listing,
        the assignment and the grouping are done on the first call of a run."""
        if self._profile_sets is None:
            self._profile_sets = profile_sets(self.project, self.history, self.registry)
        found = next((result for served, result in self._profile_sets.served if served is adapter), None)
        return (found.sets if found else ()), self._profile_sets.listing

    def read_set(self, path):
        """(adapter name, Reading) of the document at the stored path `path`. A profile adapter reads the whole set the document
        belongs to, whichever document of it is given (the document alone when no set lists it); a brief that the sets of several
        plans list belongs to none of them: it is read alone, with a line naming the plans. The fallback reads the document."""
        registry = self.registry
        adapter = registry.adapter_for(path)
        if adapter is registry.fallback:
            return adapter.name, adapter.read(self.project, self.history, (path,))
        sets, problems = self._sets_of(adapter)
        containing = [item for item in sets if path in item.docs]
        owning = [item for item in containing if path in item.plan_docs]
        if len(containing) > 1 and not owning:
            reading = adapter.read(self.project, self.history, (path,))
            plans = ", ".join(plan for item in containing for plan in item.plan_docs)
            reading = dataclasses.replace(reading, units=None, completed=None, missing=(AMBIGUOUS_BRIEF % (path, plans),) + reading.missing)
            return adapter.name, reading
        found = (owning or containing or [None])[0]
        if found is None:
            reading = adapter.read(self.project, self.history, (path,))
            return adapter.name, dataclasses.replace(reading, missing=tuple(problems) + reading.missing)
        reading = adapter.read(self.project, self.history, found.docs)
        own = tuple(line for line in reading.missing if line not in found.missing)  # an unreadable plan is in both
        return adapter.name, dataclasses.replace(reading, missing=found.missing + own + tuple(problems),
                                                  complete=reading.complete and found.complete)

    def profile_reading(self, docs):
        """The Reading of the set of the stored paths `docs` that a profile adapter serves: the first of them that belongs to a set
        with plan documents, else the first read; None when no path is served by a profile adapter (the harness-goodies format carries
        its own hours and records)."""
        registry = self.registry
        readings = [self.read_set(doc)[1] for doc in docs if registry.adapter_for(doc) is not registry.fallback]
        return next((reading for reading in readings if reading.plan_docs), readings[0] if readings else None)
