"""The real process runner behind git and every measuring tool: an unattended run must end even when a tool hangs."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from scoring.environment import NOT_STARTED_CODE, TIMED_OUT_CODE, run_process

SHORT_TIMEOUT_SECONDS = 1
GENEROUS_SECONDS = 30
HANG_FOREVER = "import time; time.sleep(600)"
# a tool that starts a helper process and waits on it, the way npm starts node
HANG_WITH_HELPER = "import subprocess, sys; subprocess.run([sys.executable, '-c', %r])" % HANG_FOREVER


class RunProcessTest(unittest.TestCase):
    def run_python(self, code, timeout=GENEROUS_SECONDS):
        with tempfile.TemporaryDirectory() as folder:
            return run_process([sys.executable, "-c", code], folder, timeout)

    def test_returns_code_and_both_streams(self):
        result = self.run_python("import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)")
        self.assertEqual((result.code, result.stdout.strip(), result.stderr.strip()), (3, "out", "err"))

    def test_program_that_cannot_start_is_not_started(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(run_process([os.path.join(folder, "missing")], folder).code, NOT_STARTED_CODE)

    def test_hanging_tool_is_stopped_at_the_timeout(self):
        started = time.monotonic()
        result = self.run_python(HANG_FOREVER, SHORT_TIMEOUT_SECONDS)
        self.assertEqual(result.code, TIMED_OUT_CODE)
        self.assertIn("timed out", result.stderr)
        self.assertLess(time.monotonic() - started, GENEROUS_SECONDS)

    def test_helper_process_of_a_hanging_tool_does_not_keep_the_run_waiting(self):
        started = time.monotonic()
        result = self.run_python(HANG_WITH_HELPER, SHORT_TIMEOUT_SECONDS)
        self.assertEqual(result.code, TIMED_OUT_CODE)
        self.assertLess(time.monotonic() - started, GENEROUS_SECONDS)

    def test_interrupted_run_does_not_leave_the_tool_running(self):
        """The tool leads its own session, so the terminal's Ctrl-C does not reach it: the runner must stop it itself."""
        with tempfile.TemporaryDirectory() as folder:
            pid_file = os.path.join(folder, "pid")
            code = "import os, time; open(%r, 'w').write(str(os.getpid())); time.sleep(600)" % pid_file
            real_communicate = subprocess.Popen.communicate
            interrupts = []

            def interrupted(process, *args, **kwargs):
                if interrupts:  # only the first wait is interrupted; the runner's own clean-up wait is the real one
                    return real_communicate(process, *args, **kwargs)
                interrupts.append(process)
                for _ in range(100):  # the child has started and written its pid
                    if os.path.exists(pid_file) and os.path.getsize(pid_file):
                        break
                    time.sleep(0.05)
                raise KeyboardInterrupt

            with mock.patch.object(subprocess.Popen, "communicate", interrupted):
                with self.assertRaises(KeyboardInterrupt):
                    run_process([sys.executable, "-c", code], folder, GENEROUS_SECONDS)
            with open(pid_file, encoding="utf-8") as handle:
                pid = int(handle.read())
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)


if __name__ == "__main__":
    unittest.main()
