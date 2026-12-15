"""Everything a run takes from the machine. Each argument defaults to the real thing and is a test injection point: `run` is the
one process runner behind git and the measuring tools."""
import subprocess
from typing import NamedTuple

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
    def __init__(self, run=None):
        self.run = run_process if run is None else run
