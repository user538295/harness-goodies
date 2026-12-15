"""Judge slicing and prompts (contract C5). Every readable text file of the project goes to exactly one slice, in the detector's deterministic walk order (folder by
folder, names sorted inside a folder); a slice closes when the next file would push it past SLICE_TOKEN_BUDGET estimated tokens (a single larger file gets a slice
of its own), so a large repository splits across parallel judging agents. A prompt is generated from the rubric: each applicable
item with its id, area and 1/3/5 anchors, the slice's files and the result shape the evidence validator expects."""
import os
from dataclasses import dataclass
from typing import Tuple

from scoring.detector import CHARS_PER_TOKEN, walk_text_files
from scoring.errors import ProjectError

SLICE_TOKEN_BUDGET = 60000
SLICE_ID_PREFIX = "slice-"
LAYER_APPLICABILITY = {"ui": "ui", "database": "database", "api": "api", "personalData": "personal_data"}
ALWAYS = "always"
RESULT_SHAPE = """Return one JSON object and nothing else:
{
  "sliceId": "<the slice id above>",
  "scores": [
    {
      "itemId": "<item id>",
      "score": <1-5, or omit when the item does not apply>,
      "notApplicable": <true when the item does not apply, else false>,
      "matchedAnchor": "<the anchor sentence (1, 3 or 5) your score is closest to>",
      "evidence": [{"file": "<path relative to the project root>", "line": <line number>}],
      "rationale": "<why this score>"
    }
  ],
  "assignedFiles": [<the files listed above>],
  "filesRead": [<the files you actually read>]
}
Give one entry per item. Every score needs at least one evidence reference to a real file and line; a score without one is
rejected. Read every assigned file."""


@dataclass(frozen=True)
class Slice:
    id: str
    files: Tuple[str, ...]
    estimated_tokens: int


@dataclass(frozen=True)
class SlicePlan:
    slices: Tuple[Slice, ...]
    skipped_files: Tuple[str, ...] = ()

    @property
    def assigned_files(self):
        return tuple(path for part in self.slices for path in part.files)


def plan_slices(project_path, token_budget=SLICE_TOKEN_BUDGET):
    """The slice plan of the project's files (relative, '/'-separated paths); an empty project has no slices. Files and
    folders that could not be read are listed in `skipped_files`. Raises ProjectError when the path is not a folder."""
    root = os.path.abspath(project_path)
    if not os.path.isdir(root):
        raise ProjectError("project path %s is not a folder" % project_path)
    slices, files, tokens, skipped = [], [], 0, []
    for folder, name, counted in walk_text_files(root, skipped):
        size = counted[1] // CHARS_PER_TOKEN
        if files and tokens + size > token_budget:
            slices.append((files, tokens))
            files, tokens = [], 0
        files.append(os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/"))
        tokens += size
    if files:
        slices.append((files, tokens))
    return SlicePlan(tuple(Slice("%s%d" % (SLICE_ID_PREFIX, number), tuple(paths), size)
                           for number, (paths, size) in enumerate(slices, 1)),
                     tuple(skipped))


def judged_items(rubric, layers, measured_ids=()):
    """The rubric items a judge scores: those that apply to the project's layers and were not already measured."""
    measured = set(measured_ids)
    return tuple(item for item in rubric.items if item.id not in measured and (
        item.applies_to == ALWAYS or getattr(layers, LAYER_APPLICABILITY[item.applies_to])))


def build_prompt(rubric, layers, slice_, project_path, measured_ids=()):
    """The judging prompt of one slice; file paths are relative to `project_path`, printed as the project root."""
    area_names = {area.id: area.name for area in rubric.areas}
    lines = ["You judge one slice of a codebase against quality rubric items. Score each item from 1 to 5 using its anchors, "
             "or leave the score out and set notApplicable to true when it does not apply (never write \"N/A\" as a score).",
             "Only read files: never run, build or test the project or its code.", "",
             "Project root: %s" % os.path.abspath(project_path), "Slice: %s" % slice_.id,
             "Files to read (relative to the project root):"]
    lines.extend("- %s" % path for path in slice_.files)
    lines.extend(["", "Items:"])
    for item in judged_items(rubric, layers, measured_ids):
        lines.extend(["", "%s (area: %s)" % (item.id, area_names[item.area]), "  1: %s" % item.anchors.one,
                      "  3: %s" % item.anchors.three, "  5: %s" % item.anchors.five])
    lines.extend(["", RESULT_SHAPE])
    return "\n".join(lines)
