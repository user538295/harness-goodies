"""How `Commands` reads the documents of a feature through the adapters (`AdapterReader`): which stored feature holds a set, what a
set gives the feature (its plan counts, documents, adapter, related files and the total of its task hours), and what its records
add to a feature's claims (the ledger commits, the documents a prompt names only by their path)."""
import dataclasses
import os

from estimation.adapters.base import HoursSource
from estimation.errors import EstimateError
from estimation.features import ADAPTER_KEY, FROZEN_STATUSES, TASK_HOURS_KEY, DocSet, files_of, merge_plan, plan_total
from estimation.related_files import linked_files

NO_PLAN_OWNER = "no feature lists %s; run /estimate %s first"
UNIT_WITHOUT_HOURS = "unit %s has no hours"


class SetReading:
    def __init__(self, project, reader):
        self.project = project
        self.reader = reader

    def _is_profile_doc(self, path):
        """Whether a profile adapter (not the harness-goodies fallback) serves `path`."""
        registry = self.reader.registry
        return registry.adapter_for(path) is not registry.fallback

    def doc_set(self, docs):
        """The `DocSet` of the first of `docs` that a profile adapter with estimator hours reads; None when none does (the
        harness-goodies format carries its own hours, so its documents are not read here)."""
        reading = self.reader.profile_reading(docs)
        if reading is None or reading.hours_source is not HoursSource.ESTIMATE:
            return None
        return DocSet(reading.plan_docs, None if reading.units is None else tuple(unit.key for unit in reading.units))

    def path_only(self, docs):
        """The stored paths among `docs` that a profile adapter serves: a prompt names them by their full path only (a basename such
        as `spec.md` repeats in every feature)."""
        return tuple(doc for doc in docs if self._is_profile_doc(doc))

    def with_ledger(self, claim):
        """`claim` with the commits the ledger of its set records, when a profile adapter reads one."""
        reading = self.reader.profile_reading(claim.docs)
        return claim if reading is None else dataclasses.replace(claim, ledger=reading.commits)

    def ledger_commits(self, docs):
        """The commits the ledger of the set of `docs` records (none without a profile adapter's set)."""
        reading = self.reader.profile_reading(docs)
        return () if reading is None else reading.commits

    def recognizes(self, path):
        """Whether `path` is a document of an adapter's set (a plan, a spec, a ticket): planning, never work."""
        return self._is_profile_doc(path)

    def owner(self, document, stored, given):
        """(the feature that holds the document `stored`, the reading of its set). A document of the harness-goodies format is
        matched first (its reading fails for an unreadable file); the documents of a profile adapter's set are read first to find
        their feature."""
        if not self._is_profile_doc(stored):
            return self._document_owner(document, stored, given), self.reader.read_set(stored)[1]
        reading = self.reader.read_set(stored)[1]
        return self._plan_owner(document, stored, given, reading), reading

    @staticmethod
    def _document_owner(document, stored, given):
        """The one feature that lists the document `stored`."""
        owners = [feature for feature in document["features"] if stored in feature["sources"]["docs"]]
        if not owners:
            raise EstimateError(NO_PLAN_OWNER % (stored, given))
        if len(owners) > 1:
            raise EstimateError("%d features list %s: %s" % (len(owners), stored, files_of(owners)))
        return owners[0]

    @staticmethod
    def _plan_owner(document, stored, given, reading):
        """The one feature that lists a plan document of the set `reading`, so a new ticket joins its feature. A brief never finds a
        feature: several plans can cite one, so a brief that no single set owns finds none."""
        plan_docs = set(reading.plan_docs)
        owners = [feature for feature in document["features"] if plan_docs.intersection(feature["sources"]["docs"])]
        if not owners:
            detail = "; ".join(reading.missing) if not plan_docs else ""
            raise EstimateError(NO_PLAN_OWNER % (stored, given) + (": " + detail if detail else ""))
        if len(owners) > 1:
            raise EstimateError("%d features list %s: %s" % (len(owners), stored, files_of(owners)))
        return owners[0]

    @staticmethod
    def merge(feature, reading, missing):
        """Takes the plan counts of the set `reading` into the feature. Own-format documents carry their hours: the document's
        phases, tasks and hours, nothing else. A set read through a profile adapter also gives the feature its documents and its
        adapter; a unit without hours is named in `missing`. Its total of hours is `refresh_total`'s, once the status is known."""
        plan = feature["plan"]
        counts = {"phases": reading.phases, "tasks": reading.task_count}
        missing.extend(reading.missing)
        if reading.hours_source is HoursSource.DOC:
            merge_plan(plan, {**counts, "estimatedHours": reading.doc_hours})
            return
        merge_plan(plan, counts)
        sources = feature["sources"]
        sources["docs"] += [path for path in reading.docs if path not in sources["docs"]]
        sources[ADAPTER_KEY] = reading.adapter
        hours = plan.get(TASK_HOURS_KEY, {})
        missing.extend(UNIT_WITHOUT_HOURS % unit.key for unit in reading.units or () if unit.key not in hours)

    @staticmethod
    def refresh_total(feature, reading):
        """While the feature is not frozen with its size (judged by the status of now, after this run's own progress), its
        `estimatedHours` is the total of the stored `taskHours` over the units it has now (null when a unit lacks hours, which
        clears the stored total)."""
        if reading.hours_source is HoursSource.ESTIMATE and reading.units is not None and feature["status"] not in FROZEN_STATUSES:
            plan = feature["plan"]
            plan["estimatedHours"] = plan_total(plan.get(TASK_HOURS_KEY, {}), [unit.key for unit in reading.units])

    def refresh_files(self, feature, doc, history, document, reading):
        """Refreshes the related files of the feature's documents in its sources: `doc` and the other documents it lists. The files
        are rebuilt from the documents' links when every listed document is readable; when one is gone (an archived plan) the
        stored files stay, since its links are unknown, and the new ones are added. (`doc_stats` already failed on an unreadable
        `doc`.) The files the set's plans name (`reading.files`) join them when git lists them and they are no document."""
        sources = feature["sources"]
        stored_doc = self.project.stored(doc)
        paths = [self.project.absolute(doc)] + [self.project.located(stored) for stored in sources["docs"] if stored != stored_doc]
        tracked = set(history.files()) if self.project.in_git else set()
        documents = {stored for other in document["features"] for stored in other["sources"]["docs"]}
        files, all_read = [], True
        for absolute in paths:
            try:
                with open(absolute, encoding="utf-8", errors="replace") as handle:
                    text = handle.read()
            except OSError:
                all_read = False
                continue
            files += [path for path in linked_files(text, os.path.dirname(absolute), self.project, tracked, documents)
                      if path not in files]
        files += [path for path in reading.files if path in tracked and path not in documents and path not in files]
        sources["files"] = files if all_read else sources["files"] + [path for path in files if path not in sources["files"]]
