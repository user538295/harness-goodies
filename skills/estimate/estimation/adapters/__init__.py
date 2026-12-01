"""The adapters of a run and the lookup of the one that serves a path."""


class Registry:
    """Profile adapters (none yet) in order, then the fallback; `adapter_for(path)` is the first profile adapter that matches the
    path, else the fallback, so a specific pattern beats the fallback's name rule."""

    def __init__(self, fallback, profiles=()):
        self.fallback = fallback
        self.profiles = tuple(profiles)

    def adapter_for(self, path):
        return next((adapter for adapter in self.profiles if adapter.matches(path)), self.fallback)
