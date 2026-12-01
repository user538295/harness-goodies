"""The edge of `estimation.cli`: a defect or an interrupt ends as one `estimate:` line, a gone output pipe is an error exit, and
the streams are switched to UTF-8 when they can be."""
import io
import unittest
from unittest import mock

from estimation import cli
from estimation.environment import Environment
from tests.support import EXIT_OK, EXIT_RUNTIME_ERROR, SKILL_DIR


class ClosedPipe(io.StringIO):
    def write(self, text):
        raise BrokenPipeError("pipe closed")


class Reconfigurable(io.StringIO):
    def __init__(self):
        super().__init__()
        self.settings = None

    def reconfigure(self, **settings):
        self.settings = settings


def environment(stdout=None, stderr=None):
    return Environment(stdout=stdout or io.StringIO(), stderr=stderr or io.StringIO(), stdin=io.StringIO())


class CliEdgeTest(unittest.TestCase):
    def run_with_dispatch_raising(self, error):
        stderr = io.StringIO()
        with mock.patch.object(cli, "_dispatch", side_effect=error):
            code = cli.run(["read"], environment(stderr=stderr), SKILL_DIR)
        return code, stderr.getvalue()

    def test_an_interrupt_is_one_error_line(self):
        code, err = self.run_with_dispatch_raising(KeyboardInterrupt())
        self.assertEqual(EXIT_RUNTIME_ERROR, code)
        self.assertEqual("estimate: interrupted\n", err)

    def test_a_defect_is_one_error_line_naming_its_type_and_message(self):
        code, err = self.run_with_dispatch_raising(RuntimeError("boom"))
        self.assertEqual(EXIT_RUNTIME_ERROR, code)
        self.assertEqual("estimate: internal error: RuntimeError: boom\n", err)

    def test_a_defect_without_a_message_names_only_its_type(self):
        code, err = self.run_with_dispatch_raising(RuntimeError())
        self.assertEqual(EXIT_RUNTIME_ERROR, code)
        self.assertEqual("estimate: internal error: RuntimeError\n", err)

    def test_a_closed_output_pipe_turns_a_successful_run_into_an_error_exit(self):
        with mock.patch.object(cli, "_dispatch", return_value=({"ok": True}, [])):
            code = cli.run(["read"], environment(stdout=ClosedPipe()), SKILL_DIR)
        self.assertEqual(EXIT_RUNTIME_ERROR, code)

    def test_streams_that_can_be_reconfigured_are_switched_to_utf8(self):
        stdout, stderr = Reconfigurable(), Reconfigurable()
        with mock.patch.object(cli, "_dispatch", return_value=({"ok": True}, [])):
            code = cli.run(["read"], environment(stdout=stdout, stderr=stderr), SKILL_DIR)
        self.assertEqual(EXIT_OK, code)
        for stream in (stdout, stderr):
            self.assertEqual({"encoding": "utf-8", "errors": "replace", "newline": "\n"}, stream.settings)


if __name__ == "__main__":
    unittest.main()
