"""The adapters of one command run, loaded on first use: the presets of the skill folder and the user profiles of the project's
estimation.json build the `Registry`; `read_set` is the one way a command reads a document's set."""
import dataclasses

from estimation.adapters import build_adapters
from estimation.doc_sets import listed


class AdapterReader:
    def __init__(self, skill_dir, project, store, history):
        self.skill_dir = skill_dir
        self.project = project
        self.store = store
        self.history = history
        self._registry = None

    @property
    def registry(self):
        """The registry; the project's profiles are read from the store on the first call only, so a command that never asks
        for adapters never reads (or trips over) them."""
        if self._registry is None:
            self._registry = build_adapters(self.project, self.skill_dir, self.store.load().get("adapters"))
        return self._registry

    @property
    def warnings(self):
        """One line for each profile that was skipped as invalid."""
        return list(self.registry.warnings)

    def read_set(self, path):
        """(adapter name, Reading) of the document at the stored path `path`. A profile adapter reads the whole set the document
        belongs to, whichever document of it is given (the document alone when no set lists it); the fallback reads the document."""
        registry = self.registry
        adapter = registry.adapter_for(path)
        if adapter is registry.fallback:
            reading = adapter.read(self.project, self.history, (path,))
            return adapter.name, reading
        paths, _ = listed(self.project, self.history, registry.profiles)
        found = next((item for item in adapter.sets(self.project, paths).sets if path in item.docs), None)
        if found is None:
            return adapter.name, adapter.read(self.project, self.history, (path,))
        reading = adapter.read(self.project, self.history, found.docs)
        return adapter.name, dataclasses.replace(reading, missing=found.missing + reading.missing)

    def profile_reading(self, docs):
        """The Reading of the set of the first of the stored paths `docs` that a profile adapter serves; None when none is (the
        harness-goodies format carries its own hours and records)."""
        registry = self.registry
        for doc in docs:
            if registry.adapter_for(doc) is not registry.fallback:
                return self.read_set(doc)[1]
        return None
