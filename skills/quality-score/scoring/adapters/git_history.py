"""The git-history adapter (contract C3, S28): how concentrated the project's changes are, as the percentage of all file changes in the recent
history that land in the most-changed tenth of the files. It only reads `git log`; outside a git repository, without commits, or with too few
files to rank, it has no measurement and the item falls back to judged. Generated files (lockfiles, minified bundles) are left out: every
dependency update rewrites a lockfile, so it would otherwise always be the hotspot."""
import math
import posixpath
from collections import Counter

from scoring.adapters.base import Measurement, MeasuringAdapter, OK, UNAVAILABLE
from scoring.detector import is_generated

TOOL_ID = "git-history"
HISTORY_COMMIT_LIMIT = 1000  # recent commits read; older history is left out so a huge repository stays fast
HOTSPOT_FRACTION = 0.1
MIN_FILES_TO_RANK = 10  # fewer files and the "most-changed tenth" is a single file of a tiny project
PERCENT = 100
EVIDENCE = "most changed: %s (%d changes)"
# --no-show-signature: a repository's `log.showSignature` would otherwise start the gpg program named in its own config
LOG_ARGUMENTS = ("-c", "core.quotepath=off", "log", "--no-show-signature", "--no-merges", "--relative", "--name-only", "--format=",
                 "--max-count=%d" % HISTORY_COMMIT_LIMIT, "--", ".")


class GitHistoryAdapter(MeasuringAdapter):
    tool_id = TOOL_ID
    executable = "git"

    def measure(self, project_path: str, item_id: str) -> Measurement:
        if not self.available():
            return self.unavailable(item_id)
        result = self._run([self._which(self.executable), *LOG_ARGUMENTS], project_path)
        counts = Counter(line for line in result.stdout.splitlines() if line and not is_generated(posixpath.basename(line))
                         ) if result.code == 0 else Counter()
        if len(counts) < MIN_FILES_TO_RANK:
            return self.unavailable(item_id)
        ranked = counts.most_common()
        hotspots = ranked[:math.ceil(len(ranked) * HOTSPOT_FRACTION)]
        value = PERCENT * sum(count for _, count in hotspots) / sum(counts.values())
        return self.ok(item_id, value, project_path, EVIDENCE % ranked[0])
