"""SKILL.md documents the estimator-hours flow and its links resolve. This proves the text, not that an agent follows it; the scripted
behavior is covered by the tests of the commands."""
import os
import re
import unittest

from tests.support import SKILL_DIR

SKILL_PATH = os.path.join(SKILL_DIR, "SKILL.md")
LINK = re.compile(r"\]\(([^)\s]+)\)")
EXTERNAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|#)", re.IGNORECASE)
HOURS_FLOW_TERMS = ("taskHours", "deliveredHours", "hoursBasis", "unitKeys", "started", "adapters", "hours sub-agent",
                    "sources.adapter", "hindsight")


def skill_text():
    with open(SKILL_PATH, encoding="utf-8") as handle:
        return handle.read()


class SkillDocTest(unittest.TestCase):
    def test_skill_md_documents_the_estimator_hours_flow(self):
        text = skill_text()
        missing = [term for term in HOURS_FLOW_TERMS if term not in text]
        self.assertEqual([], missing)

    def test_skill_md_links_resolve(self):
        broken = []
        for target in LINK.findall(skill_text()):
            if EXTERNAL.match(target):
                continue
            if not os.path.exists(os.path.join(SKILL_DIR, target.split("#")[0])):
                broken.append(target)
        self.assertEqual([], broken)


if __name__ == "__main__":
    unittest.main()
