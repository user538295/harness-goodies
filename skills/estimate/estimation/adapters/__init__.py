"""The adapters of a run and the lookup of the one that serves a path."""
import os
from dataclasses import dataclass

from estimation.adapters.base import Adapter
from estimation.adapters.harness_goodies import HarnessGoodiesAdapter
from estimation.adapters.profile_adapter import ProfileAdapter
from estimation.adapters.profiles import load_profiles

PRESET_FOLDER = "adapters"
CLAIMED = "%s: claimed by adapters %s; read by %s"


@dataclass(frozen=True)
class Assignment:
    """The paths split between the adapters: each profile adapter that serves some (registry order) with its paths, the paths no
    profile adapter matches (the fallback's), and a line for every path that more than one profile adapter matches."""
    served: tuple[tuple[Adapter, tuple[str, ...]], ...]
    rest: tuple[str, ...]
    missing: tuple[str, ...]


class Registry:
    """Profile adapters in order, then the fallback; `adapter_for(path)` is the first profile adapter that matches the path, else the
    fallback, so a specific pattern beats the fallback's name rule. `warnings` are the profiles that were skipped as invalid."""

    def __init__(self, fallback, profiles=(), warnings=()):
        self.fallback = fallback
        self.profiles = tuple(profiles)
        self.warnings = tuple(warnings)

    def _claimants(self, path):
        """The positions in `profiles` of the adapters that match `path`."""
        return [position for position, adapter in enumerate(self.profiles) if adapter.matches(path)]

    def adapter_for(self, path):
        return next((adapter for adapter in self.profiles if adapter.matches(path)), self.fallback)

    def assign(self, paths):
        """Splits `paths` between the profile adapters: a path goes to the first adapter that matches it, and a path that several
        match adds a line."""
        served = [[] for _ in self.profiles]
        rest, missing = [], []
        for path in paths:
            claimants = self._claimants(path)
            if not claimants:
                rest.append(path)
                continue
            served[claimants[0]].append(path)
            if len(claimants) > 1:
                names = ", ".join(self.profiles[position].name for position in claimants)
                missing.append(CLAIMED % (path, names, self.profiles[claimants[0]].name))
        return Assignment(tuple((adapter, tuple(found)) for adapter, found in zip(self.profiles, served) if found),
                          tuple(rest), tuple(missing))


def build_adapters(project, skill_dir, user_profiles):
    """The registry of a run: the presets of `skill_dir`/adapters sorted by name, then the `user_profiles` (the raw `adapters` list
    of the project's estimation.json, or None; one with a preset's name replaces it in place), the harness-goodies adapter last."""
    loaded = load_profiles(os.path.join(skill_dir, PRESET_FOLDER), user_profiles)
    return Registry(HarnessGoodiesAdapter(), [ProfileAdapter(profile) for profile in loaded.profiles], loaded.warnings)
