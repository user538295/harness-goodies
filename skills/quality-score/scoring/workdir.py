"""The working folder of one run, outside the project: the project path, its profile, the slice plan and the rubric snapshot
(`plan` writes them, `validate` and `build` read them), plus one prompt file per slice."""
import json
import os
import shutil
from dataclasses import dataclass
from typing import Tuple

from scoring.detector import Layers, ProjectProfile, Size
from scoring.errors import OutputError, ProjectError
from scoring.judge_prompts import Slice, SlicePlan

PLAN_FILE = "plan.json"
RUBRIC_SNAPSHOT = "rubric.json"
PROMPT_FILE = "%s.prompt.md"


@dataclass(frozen=True)
class RunPlan:
    project_path: str
    profile: ProjectProfile
    slice_plan: SlicePlan
    rubric_path: str
    extras: bool = True  # False when the run switched the extra items off (`plan --no-extras`)


def prompt_path(work_dir, slice_id):
    return os.path.join(work_dir, PROMPT_FILE % slice_id)


def profile_document(profile):
    return {"name": profile.name, "commit": profile.commit, "languages": list(profile.languages), "layers": vars(profile.layers),
            "size": vars(profile.size)}


def save(work_dir, run_plan, rubric_source, prompts):
    """Writes the plan, the rubric snapshot and `{slice id: prompt text}` into `work_dir`."""
    profile, plan = run_plan.profile, run_plan.slice_plan
    document = {
        "projectPath": run_plan.project_path,
        "profile": profile_document(profile),
        "slices": [{"id": part.id, "files": list(part.files), "estimatedTokens": part.estimated_tokens} for part in plan.slices],
        "skippedFiles": list(plan.skipped_files),
        "generatedFiles": list(plan.generated_files),
        "skippedFolders": list(plan.skipped_folders),
        "extras": run_plan.extras,
    }
    try:
        shutil.copyfile(rubric_source, os.path.join(work_dir, RUBRIC_SNAPSHOT))
        with open(os.path.join(work_dir, PLAN_FILE), "w", encoding="utf-8") as handle:
            json.dump(document, handle, indent=2)
        for slice_id, text in prompts.items():
            with open(prompt_path(work_dir, slice_id), "w", encoding="utf-8") as handle:
                handle.write(text)
    except OSError as error:
        raise OutputError("cannot write into work folder %s: %s" % (work_dir, error.strerror or error)) from error


def load(work_dir):
    path = os.path.join(work_dir, PLAN_FILE)
    try:
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
        profile = document["profile"]
        parts = tuple(Slice(raw["id"], tuple(raw["files"]), raw["estimatedTokens"]) for raw in document["slices"])
        return RunPlan(document["projectPath"],
                       ProjectProfile(profile["name"], profile["commit"], tuple(profile["languages"]), Layers(**profile["layers"]),
                                      Size(**profile["size"])),
                       SlicePlan(parts, tuple(document["skippedFiles"]), tuple(document["generatedFiles"]), tuple(document["skippedFolders"])), os.path.join(work_dir, RUBRIC_SNAPSHOT), document["extras"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ProjectError("work folder %s has no usable plan (run plan first): %s" % (work_dir, error)) from error


def layer_names(layers: Layers) -> Tuple[str, ...]:
    return tuple(name for name, present in vars(layers).items() if present)
