"""The controller behind `quality_score.py`: parses the arguments, runs the command and turns every outcome into stdout, `quality-score:`
lines on stderr and an exit code (0 ok, 1 runtime error, 2 bad arguments)."""
import json
import os

from scoring import judge_prompts, rubric as rubric_module, run_info, workdir
from scoring.adapters import measuring_adapters
from scoring.adapters.base import measure_items
from scoring.aggregate import UNSCORED, build_rows, item_facts, summarize
from scoring.arguments import ArgumentError, parse
from scoring.detector import detect
from scoring.errors import JudgmentError, OutputError, ProjectError, RubricError
from scoring.evidence import EvidenceIngester, attach, never_run, note_lines, run_info_facts
from scoring.rubric import not_applicable_ids
from scoring.signals import gather
from scoring.validator import JudgmentMerger, find_shortfalls, parse_slice_result, relative_path, validate

EXIT_OK = 0
EXIT_RUNTIME_ERROR = 1
EXIT_BAD_ARGUMENTS = 2
ERROR_PREFIX = "quality-score: "
OPENPYXL_MISSING = "openpyxl is required: pip install openpyxl"
RUBRIC_FILE = "rubric.json"
NO_SCORE = "none"


def _line(message):
    return ERROR_PREFIX + message + "\n"


def _emit(stream, text):
    """Writes `text`; False when the stream is gone (a closed pipe must not raise)."""
    try:
        stream.write(text)
        stream.flush()
    except (OSError, ValueError):
        return False
    return True


def _json(payload):
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _project(invocation, environment):
    return os.path.abspath(os.path.join(environment.get_cwd(), invocation.path))


def _detect(invocation, environment, skill_dir):
    return _json(workdir.profile_document(detect(_project(invocation, environment), environment))), []


def _run_rubric(path, extras):
    rubric = rubric_module.load(path)
    return rubric if extras else rubric.without_extras()


def _plan(invocation, environment, skill_dir):
    project = _project(invocation, environment)
    source = os.path.join(skill_dir, RUBRIC_FILE)
    extras = not invocation.no_extras
    rubric = _run_rubric(source, extras)
    profile = detect(project, environment)
    plan = judge_prompts.plan_slices(project)
    work_dir = environment.make_work_dir()
    signals = gather(rubric, profile.layers, project, environment) if plan.slices else {}
    prompts = {part.id: judge_prompts.build_prompt(rubric, profile.layers, part, project, signals=signals, slice_plan=plan)
               for part in plan.slices}
    workdir.save(work_dir, workdir.RunPlan(project, profile, plan, source, extras), source, prompts)
    slices = [{"id": part.id, "promptFile": workdir.prompt_path(work_dir, part.id), "files": list(part.files)} for part in plan.slices]
    warning = run_info.warn(profile)
    return _json({"workDir": work_dir, "slices": slices, "skippedFiles": list(plan.skipped_files)}), [warning.message] if warning else []


def _read_result(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return parse_slice_result(handle.read())
    except (OSError, ValueError) as error:
        raise JudgmentError("cannot read result %s: %s" % (path, getattr(error, "strerror", None) or error))
    except JudgmentError as error:
        raise JudgmentError("%s: %s" % (path, error))


def _validate(invocation, environment, skill_dir):
    run_plan = workdir.load(invocation.work_dir)
    results = [_read_result(path) for path in invocation.results]
    unread = {shortfall.sliceId: list(shortfall.unreadFiles)
              for shortfall in find_shortfalls(run_plan.slice_plan, results, run_plan.project_path)}
    report = [{"sliceId": result.sliceId,
               "rescore": [{"itemId": item.itemId, "reason": item.reason} for item in validate(run_plan.project_path, result)],
               "unreadFiles": unread.get(result.sliceId, [])} for result in results]
    answered = {result.sliceId for result in results}
    report.extend({"sliceId": slice_id, "rescore": [], "unreadFiles": files} for slice_id, files in unread.items() if slice_id not in answered)
    return _json(report), []


def _unscored_note(rows):
    unscored = sum(1 for row in rows if row.status == UNSCORED)
    return ["%d item(s) have no valid evidence and are not in the overall score" % unscored] if unscored else []


def _notes(shortfalls, skipped):
    notes = ["slice %s: %d assigned file(s) were not read: %s" % (item.sliceId, len(item.unreadFiles), ", ".join(item.unreadFiles))
             for item in shortfalls]
    if skipped:
        notes.append("%d file(s) could not be read and were skipped: %s" % (len(skipped), ", ".join(skipped)))
    return notes


def _build(invocation, environment, skill_dir):
    from scoring.xlsx_writer import RunInfo, WorkbookInput, write
    run_plan = workdir.load(invocation.work_dir)
    rubric = _run_rubric(run_plan.rubric_path, run_plan.extras)
    results = [_read_result(path) for path in invocation.results + invocation.rescores]
    merged = JudgmentMerger(run_plan.project_path, run_plan.slice_plan).merge(results)
    profile = run_plan.profile
    measured = measure_items(rubric, measuring_adapters(environment, invocation.online), run_plan.project_path, invocation.online)
    evidence = EvidenceIngester(rubric.evidence_rules, environment.run if invocation.ocr else never_run, invocation.findings or None
                                ).ingest(run_plan.project_path)
    rows = attach(build_rows(rubric, merged, measured.results, not_applicable_ids(rubric, profile.layers)), evidence.records)
    summary = summarize(rubric, rows)
    assigned = set(run_plan.slice_plan.assigned_files)
    files_read = len(assigned.intersection(relative_path(name, run_plan.project_path) for result in results for name in result.filesRead))
    info = RunInfo(environment.now(), profile.name, profile.commit, rubric.version, profile.languages,
                   workdir.layer_names(profile.layers), measured.toolsRan, measured.onlineChecks, files_read, run_info.size_facts(profile),
                   run_info_facts(evidence), item_facts(rows))
    path = write(WorkbookInput(rows, summary, info, rubric), environment.get_cwd(), environment.now)
    overall = NO_SCORE if summary.overall is None else "%.1f" % summary.overall
    notes = (_notes(merged.shortfalls, run_plan.slice_plan.skipped_files) + _unscored_note(rows) + list(measured.notes)
             + note_lines(evidence))
    return "%s\noverall score: %s\n" % (path, overall), notes


COMMANDS = {"detect": _detect, "plan": _plan, "validate": _validate, "build": _build}


def _execute(argv, environment, skill_dir):
    """Returns (code, stdout text, stderr text)."""
    try:
        invocation = parse(argv)
    except ArgumentError as error:
        return EXIT_BAD_ARGUMENTS, "", _line(str(error))
    try:
        environment.import_module("openpyxl")
    except ImportError:
        return EXIT_RUNTIME_ERROR, "", _line(OPENPYXL_MISSING)
    try:
        text, notes = COMMANDS[invocation.command](invocation, environment, skill_dir)
    except (RubricError, ProjectError, JudgmentError, OutputError, OSError) as error:
        return EXIT_RUNTIME_ERROR, "", _line(str(error))
    except KeyboardInterrupt:
        return EXIT_RUNTIME_ERROR, "", _line("interrupted")
    except Exception as error:  # a defect must end as one line, never a traceback
        name = type(error).__name__
        return EXIT_RUNTIME_ERROR, "", _line("internal error: %s: %s" % (name, error) if str(error) else "internal error: " + name)
    return EXIT_OK, text, "".join(_line("note: " + note) for note in notes)


def run(argv, environment, skill_dir):
    """Runs one command and returns the exit code."""
    code, out_text, err_text = _execute(argv, environment, skill_dir)
    if out_text and not _emit(environment.stdout, out_text) and code == EXIT_OK:
        code = EXIT_RUNTIME_ERROR
    if err_text:
        _emit(environment.stderr, err_text)
    return code
