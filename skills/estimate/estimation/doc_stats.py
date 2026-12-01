"""`doc-stats`: what the adapter of a document reads from it: phases, tasks and ticked tasks, the sum of the `· <n>h` estimates on its
task lines, its units and where its hours come from. A value that cannot be found stays null and its reason goes to `missing`."""


def doc_stats(project, registry, ranges, stored):
    """The `doc-stats` object of the document at the stored path `stored`."""
    reading = registry.adapter_for(stored).read(project, ranges, (stored,))
    units = reading.units or ()
    return {"phases": reading.phases, "tasks": len(units) or None, "completed": reading.completed,
            "estimatedHours": reading.doc_hours, "missing": list(reading.missing), "adapter": reading.adapter,
            "set": list(reading.docs),
            "units": [{"id": unit.id, "key": unit.key, "title": unit.title, "done": unit.done, "hours": unit.hours}
                      for unit in units],
            "hoursSource": reading.hours_source.value, "started": any(unit.done for unit in units)}
