"""Everything a run takes from the machine. Each argument defaults to the real thing and is a test injection point: `run` is the
one process runner behind git and the measuring tools; `which` finds a measuring tool on PATH; `import_module` is the probe for `openpyxl`; `make_work_dir` creates the
run's working folder outside the project."""
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime
from typing import NamedTuple

WORK_DIR_PREFIX = "quality-score-"
NOT_STARTED_CODE = 127  # the shell's "command not found"


class ProcessResult(NamedTuple):
    code: int
    stdout: str
    stderr: str


def run_process(argv, cwd):
    """Runs `argv` in `cwd` and returns its exit code and text output; a program that cannot start is a NOT_STARTED_CODE result."""
    try:
        completed = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   stdin=subprocess.DEVNULL)
    except OSError as error:
        return ProcessResult(NOT_STARTED_CODE, "", str(error))
    return ProcessResult(completed.returncode, completed.stdout, completed.stderr)


class Environment:
    def __init__(self, run=None, stdout=None, stderr=None, get_cwd=None, today=None, now=None, import_module=None, make_work_dir=None, which=None):
        self.run = run_process if run is None else run
        self.which = shutil.which if which is None else which
        self.stdout = sys.stdout if stdout is None else stdout
        self.stderr = sys.stderr if stderr is None else stderr
        self.get_cwd = os.getcwd if get_cwd is None else get_cwd
        self.today = date.today if today is None else today
        self.now = datetime.now if now is None else now
        self.import_module = importlib.import_module if import_module is None else import_module
        self.make_work_dir = (lambda: tempfile.mkdtemp(prefix=WORK_DIR_PREFIX)) if make_work_dir is None else make_work_dir
