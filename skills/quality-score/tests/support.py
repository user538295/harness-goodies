"""Shared fixtures of the quality-score tests: the skill folder, the shipped rubric and a small valid rubric document that a test
copies and breaks in one place."""
import copy
import json
import os
import tempfile
import unittest

from scoring.rubric import RUBRIC_VERSION

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUBRIC_PATH = os.path.join(SKILL_DIR, "rubric.json")
SAMPLE_ANCHORS = {"one": "Bad.", "three": "Fine.", "five": "Best in class."}

SAMPLE_RUBRIC = {
    "version": RUBRIC_VERSION,
    "areas": [{"id": "solid", "name": "SOLID"}, {"id": "test-coverage", "name": "Test coverage"}],
    "items": [
        {"id": "solid-01", "area": "solid", "type": "judged", "extra": False, "appliesTo": "always", "anchors": SAMPLE_ANCHORS},
        {"id": "coverage-01", "area": "test-coverage", "type": "measured", "extra": False, "appliesTo": "always",
         "anchors": SAMPLE_ANCHORS, "measured": {"toolId": "coverage", "thresholds": [40, 60, 75, 85], "higherIsBetter": True}},
    ],
}


def sample_rubric():
    """A fresh deep copy of the valid sample, safe to break."""
    return copy.deepcopy(SAMPLE_RUBRIC)


class RubricFileTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def write_rubric(self, document, name="rubric.json"):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)
        return path


def make_files(root, files):
    """Writes `{relative path: text}` under `root`, creating folders."""
    for relative, text in files.items():
        path = os.path.join(root, *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
