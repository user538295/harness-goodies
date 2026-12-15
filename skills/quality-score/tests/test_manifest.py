"""sync-manifest.txt registers the skill as repo-only."""

from pathlib import Path

SKILL_PATH = "skills/quality-score/"
MANIFEST = Path(__file__).resolve().parents[3] / "sync-manifest.txt"
COMMENT_PREFIX = "#"


def _split_manifest():
    lines = MANIFEST.read_text(encoding="utf-8").splitlines()
    note = [line for line in lines if line.startswith(COMMENT_PREFIX)]
    body = [line.strip() for line in lines if line.strip() and not line.startswith(COMMENT_PREFIX)]
    return note, body


def test_manifest_lists_skill_as_repo_only():
    note, body = _split_manifest()
    assert any(SKILL_PATH in line for line in note)
    assert not any(entry.startswith(SKILL_PATH.rstrip("/")) for entry in body)
