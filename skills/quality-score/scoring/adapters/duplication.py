"""The duplication adapter (contract C3, S5): the percentage of duplicated lines, from the `jscpd` copy-paste detector, which reads source text
and runs none of it. jscpd writes its json report into a folder; the adapter gives it a temporary folder outside the project, so the project
stays untouched. jscpd would also read `.jscpd.json` and the `jscpd` key of package.json from the project, where a `threshold` makes it exit 1 and a
`minLines` or `mode` changes the number; `--config` names an empty config file in that same temporary folder instead (checked on jscpd 5.4.3). The report holds `statistics.total` (lines, percentage) and a `duplicates` list of clone pairs. A tool failure, an unreadable
report or a project without lines has no measurement."""
import json
import os
import tempfile

from scoring.adapters.base import Measurement, MeasuringAdapter
from scoring.detector import GENERATED_NAMES, GENERATED_SUFFIXES, SKIPPED_FOLDERS

TOOL_ID = "duplication"
REPORT_FILE = "jscpd-report.json"
CONFIG_FILE = "jscpd-config.json"
EMPTY_CONFIG = "{}"
EVIDENCE = "%s:%d-%d duplicates %s:%d-%d"
IGNORE_GLOBS = ",".join([*("**/%s/**" % folder for folder in sorted(SKIPPED_FOLDERS)), *("**/%s" % name for name in sorted(GENERATED_NAMES)),
                         *("**/*%s" % suffix for suffix in GENERATED_SUFFIXES)])


def _clone_location(clone, key):
    return clone[key]["name"], clone[key]["start"], clone[key]["end"]


class DuplicationAdapter(MeasuringAdapter):
    tool_id = TOOL_ID
    executable = "jscpd"

    def measure(self, project_path: str, item_id: str) -> Measurement:
        if not self.available():
            return self.unavailable(item_id)
        with tempfile.TemporaryDirectory(prefix="quality-score-jscpd-") as report_folder:
            config = os.path.join(report_folder, CONFIG_FILE)
            try:
                with open(config, "w", encoding="utf-8") as handle:
                    handle.write(EMPTY_CONFIG)
            except OSError:
                return self.unavailable(item_id)
            result = self._run([self._which(self.executable), ".", "--config", config, "--reporters", "json", "--output", report_folder, "--silent",
                                "--ignore", IGNORE_GLOBS], project_path)
            try:
                with open(os.path.join(report_folder, REPORT_FILE), encoding="utf-8") as handle:
                    report = json.load(handle)
                total = report["statistics"]["total"]
                if result.code != 0 or not total["lines"]:
                    return self.unavailable(item_id)
                value = float(total["percentage"])
                clones = report.get("duplicates", [])
                largest = max(clones, key=lambda clone: clone["lines"], default=None)
                evidence = None if largest is None else EVIDENCE % (*_clone_location(largest, "firstFile"), *_clone_location(largest, "secondFile"))
            except (OSError, ValueError, KeyError, TypeError):
                return self.unavailable(item_id)
        return self.ok(item_id, value, project_path, evidence)
