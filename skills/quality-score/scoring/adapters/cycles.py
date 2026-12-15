"""The dependency-cycle adapter (contract C3, S5): the number of circular dependencies between the project's JavaScript and TypeScript
modules, from `madge --circular --json`, which reads import statements and runs no project code (no webpack or RequireJS config is passed,
because madge would load those as code). madge also reads `.madgerc` and the `madge` key of package.json from its working folder, and a
`webpackConfig` there is loaded as code too, so it runs in an empty temporary folder outside the project and is given the project as an
absolute path (and as `--basedir`, which keeps the reported paths relative to the project). madge prints a json list of cycles, each a list of files, and exits 1 when it found any. A project
without script files, a madge error or output that is not that list has no measurement: an empty list for a project madge cannot read would
otherwise score as "no cycles"."""
import json
import os
import re
import tempfile

from scoring.adapters.base import Measurement, MeasuringAdapter
from scoring.detector import GENERATED_NAMES, GENERATED_SUFFIXES, SKIPPED_FOLDERS, walk_text_files

TOOL_ID = "dependency-cycles"
SCRIPT_EXTENSIONS = ("js", "jsx", "ts", "tsx")  # the extensions madge is told to read, when the project has files of them
TS_CONFIG = "tsconfig.json"
EXIT_CODES = (0, 1)  # madge exits 1 when it found cycles; any other code is an error
CYCLE_SEPARATOR = " > "
EXCLUDE_PATTERN = "(^|/)(%s)/|(^|/)(%s)$|(%s)$" % ("|".join(sorted(SKIPPED_FOLDERS)), "|".join(re.escape(name) for name in sorted(GENERATED_NAMES)),
                                                   "|".join(re.escape(suffix) for suffix in GENERATED_SUFFIXES))
ARGUMENTS = ("--circular", "--json", "--no-spinner", "--no-color", "--exclude", EXCLUDE_PATTERN)
SCRATCH_PREFIX = "quality-score-madge-"


def _script_extensions(project_path):
    present = {os.path.splitext(name)[1].lstrip(".").lower() for _, name, _ in walk_text_files(project_path)}
    return [extension for extension in SCRIPT_EXTENSIONS if extension in present]


class CycleAdapter(MeasuringAdapter):
    tool_id = TOOL_ID
    executable = "madge"

    def measure(self, project_path: str, item_id: str) -> Measurement:
        if not self.available():
            return self.unavailable(item_id)
        extensions = _script_extensions(project_path)
        if not extensions:
            return self.unavailable(item_id)
        root = os.path.abspath(project_path)
        arguments = [*ARGUMENTS, "--extensions", ",".join(extensions), "--basedir", root]
        if os.path.isfile(os.path.join(root, TS_CONFIG)):
            arguments += ["--ts-config", os.path.join(root, TS_CONFIG)]
        with tempfile.TemporaryDirectory(prefix=SCRATCH_PREFIX) as scratch_folder:
            result = self._run([self._which(self.executable), *arguments, root], scratch_folder)
        try:
            cycles = json.loads(result.stdout)
        except ValueError:
            return self.unavailable(item_id)
        if not isinstance(cycles, list) or result.code not in EXIT_CODES or not all(isinstance(cycle, list) and cycle for cycle in cycles):
            return self.unavailable(item_id)
        evidence = CYCLE_SEPARATOR.join([*cycles[0], cycles[0][0]]) if cycles else None
        return self.ok(item_id, float(len(cycles)), project_path, evidence)
