"""The complexity adapter (contract C3, S5): the average cyclomatic complexity (CCN) per function, from the `lizard` analyzer, which reads source
text of many languages and runs none of it. `lizard --csv` prints one row per function and no header: NLOC, CCN, token, PARAM, length,
location, file, function, long_name, start, end. A tool failure, or a project with no function in it, has no measurement."""
import csv
import io

from scoring.adapters.base import Measurement, MeasuringAdapter
from scoring.detector import GENERATED_NAMES, GENERATED_SUFFIXES, SKIPPED_FOLDERS

TOOL_ID = "complexity"
CCN_COLUMN = 1
FILE_COLUMN = 6
FUNCTION_COLUMN = 7
START_COLUMN = 9
MIN_COLUMNS = START_COLUMN + 1
CURRENT_FOLDER_PREFIX = "./"
EVIDENCE = "%s:%s %s (CCN %d)"
EXCLUDED = ([*("*/%s/*" % folder for folder in sorted(SKIPPED_FOLDERS)), *("*/%s" % name for name in sorted(GENERATED_NAMES)),
             *("*%s" % suffix for suffix in GENERATED_SUFFIXES)])
ARGUMENTS = ("--csv", ".") + tuple(argument for pattern in EXCLUDED for argument in ("-x", pattern))


class ComplexityAdapter(MeasuringAdapter):
    tool_id = TOOL_ID
    executable = "lizard"

    def measure(self, project_path: str, item_id: str) -> Measurement:
        if not self.available():
            return self.unavailable(item_id)
        result = self._run([self._which(self.executable), *ARGUMENTS], project_path)
        functions = [row for row in csv.reader(io.StringIO(result.stdout)) if len(row) >= MIN_COLUMNS and row[CCN_COLUMN].isdigit()]
        if result.code != 0 or not functions:
            return self.unavailable(item_id)
        worst = max(functions, key=lambda row: int(row[CCN_COLUMN]))
        location = worst[FILE_COLUMN].removeprefix(CURRENT_FOLDER_PREFIX)
        average = sum(int(row[CCN_COLUMN]) for row in functions) / len(functions)
        return self.ok(item_id, average, project_path, EVIDENCE % (location, worst[START_COLUMN], worst[FUNCTION_COLUMN], int(worst[CCN_COLUMN])))
