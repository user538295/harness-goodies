"""End to end: the locator block of SKILL.md, taken verbatim, finds a full copy of the skill at each harness's on-disk layout under a sandbox
HOME, and the entry script found that way runs `plan` on a project. The layouts are the ones the harnesses use for a user-level skill and for
an installed plugin copy; that a real harness installs there is covered by the manual tests of the plan."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.support import SKILL_DIR, make_files

SKILL_NAME = "quality-score"
PROBE = "quality_score.py"
BASH = "/bin/bash"
BASH_BLOCK = re.compile(r"^```bash\n(?P<body>.*?)^```$", re.DOTALL | re.MULTILINE)
PROJECT = {"README.md": "# demo\n", "app/__init__.py": "", "app/main.py": "def main():\n    return 1\n"}
COPY_SKIP = shutil.ignore_patterns("__pycache__", "benchmark", "tests")
# Where each harness keeps the skill (relative to HOME): a user-level skills root, and the installed copy of the marketplace plugin.
HARNESS_LAYOUTS = {
    "claude user": ".claude/skills",
    "claude plugin cache": ".claude/plugins/cache/user538295/claude-goodies/2.7.0/skills",
    "cursor user": ".cursor/skills",
    "cursor plugin cache": ".cursor/plugins/cache/user538295/cursor-goodies/9de1ab435251042efbb6839a1ca748eacecf4727/skills",
    "opencode user": ".config/opencode/skills",
    "opencode package cache": ".cache/opencode/npm/git-harness-goodies-34d26d07be94/1794429124084/node_modules/opencode-goodies/skills",
    "omp user": ".omp/agent/skills",
    "omp plugin cache": ".omp/plugins/cache/plugins/user538295___omp-goodies___2.7.0/skills",
    "codex user": ".codex/skills",
    "codex plugin cache": ".codex/plugins/cache/user538295/codex-goodies/2.7.0/skills",
    "shared agents": ".agents/skills",
}


def locator_block():
    """The bash block of SKILL.md that holds the locator, exactly as written there."""
    with open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8") as handle:
        blocks = [match.group("body") for match in BASH_BLOCK.finditer(handle.read())]
    return next(block for block in blocks if "QUALITY_SCORE_HOME" in block)


def run_bash(script, home, cwd):
    """Runs `script` under the system bash with HOME set to the sandbox and no override variable."""
    environment = {**os.environ, "HOME": home}
    environment.pop("QUALITY_SCORE_HOME", None)
    return subprocess.run([BASH, "-c", script], cwd=cwd, env=environment, capture_output=True, text=True, check=False)


class HarnessLayoutCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = os.path.realpath(folder.name)
        self.project = os.path.join(self.root, "demo")
        make_files(self.project, PROJECT)

    def home_with_skill_at(self, relative_root):
        home = os.path.join(self.root, "home")
        shutil.rmtree(home, ignore_errors=True)
        shutil.copytree(SKILL_DIR, os.path.join(home, *relative_root.split("/"), SKILL_NAME), ignore=COPY_SKIP)
        return home

    def test_entry_script_runs_from_each_harness_layout(self):
        for harness, relative_root in HARNESS_LAYOUTS.items():
            with self.subTest(harness=harness):
                home = self.home_with_skill_at(relative_root)
                found = run_bash(locator_block(), home, self.project)
                expected = os.path.join(home, *relative_root.split("/"), SKILL_NAME)
                self.assertEqual((expected + "\n", "", 0), (found.stdout, found.stderr, found.returncode))
                planned = run_bash('"%s" "%s/%s" plan' % (sys.executable, found.stdout.strip(), PROBE), home, self.project)
                self.assertEqual(0, planned.returncode, planned.stderr)
                plan = json.loads(planned.stdout)
                self.assertEqual({"app/__init__.py", "app/main.py", "README.md"}, {name for part in plan["slices"] for name in part["files"]})
                self.assertFalse(os.path.realpath(plan["workDir"]).startswith(self.project))

    def test_entry_script_not_found_names_the_override_variable(self):
        found = run_bash(locator_block(), os.path.join(self.root, "empty-home"), self.project)
        self.assertEqual(("", 1), (found.stdout, found.returncode))
        self.assertIn("QUALITY_SCORE_HOME", found.stderr)
