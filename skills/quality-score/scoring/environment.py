"""Everything a run takes from the machine. Each argument defaults to the real thing and is a test injection point: `run` is the
one process runner behind git and the measuring tools; `which` finds a measuring tool on PATH; `import_module` is the probe for `openpyxl`; `make_work_dir` creates the
run's working folder outside the project. A tool that runs longer than TOOL_TIMEOUT_SECONDS is stopped with everything it started, so an
unattended run always ends."""
import importlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from datetime import date, datetime
from typing import NamedTuple

WORK_DIR_PREFIX = "quality-score-"
NOT_STARTED_CODE = 127  # the shell's "command not found"
TIMED_OUT_CODE = 124  # the exit code of GNU `timeout`
TOOL_TIMEOUT_SECONDS = 20 * 60  # longer than the 15 minutes `ocr scan` gives itself (its --timeout default), far above any local analyzer


class ProcessResult(NamedTuple):
    code: int
    stdout: str
    stderr: str


def _stop(process):
    """Kills the tool and every process it started (the tool leads its own session; where there are no process groups, the tool alone), and
    collects it."""
    try:
        if hasattr(os, "killpg"):
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
    except ProcessLookupError:
        pass  # it ended by itself just now
    process.communicate()


def run_process(argv, cwd, timeout=TOOL_TIMEOUT_SECONDS):
    """Runs `argv` in `cwd` and returns its exit code and text output; a program that cannot start is a NOT_STARTED_CODE result and one
    that runs past `timeout` seconds is stopped and a TIMED_OUT_CODE result. An interrupt stops the tool too, then propagates."""
    try:
        process = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                                   encoding="utf-8", errors="replace", start_new_session=True)
    except OSError as error:
        return ProcessResult(NOT_STARTED_CODE, "", str(error))
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _stop(process)
        return ProcessResult(TIMED_OUT_CODE, "", "timed out after %d seconds" % timeout)
    except BaseException:  # an interrupt must not leave the tool running: it leads its own session, so the terminal's Ctrl-C misses it
        _stop(process)
        raise
    return ProcessResult(process.returncode, stdout, stderr)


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
