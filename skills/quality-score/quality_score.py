"""Entry script of the quality-score skill: `detect|plan|validate|build ...` (see `scoring.arguments`).

This file parses on old Pythons and holds no logic: every step (arguments, commands, every `quality-score:` text on stderr) lives in
`scoring.cli`. Exit codes: 0 ok, 1 runtime error, 2 bad arguments; never a traceback.
"""
import os
import sys

SKILL_DIR = os.path.dirname(os.path.realpath(__file__))


def main(argv, environment=None):
    """Runs one command and returns the exit code. `environment` (a `scoring.environment.Environment`) is the test injection point."""
    if SKILL_DIR not in sys.path:
        sys.path.insert(0, SKILL_DIR)
    from scoring.cli import run
    from scoring.environment import Environment
    return run(argv, Environment() if environment is None else environment, SKILL_DIR)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
