"""The controller behind `quality_score.py`: parses the arguments, runs the command and turns every outcome into stdout, `quality-score:`
lines on stderr and an exit code (0 ok, 1 runtime error, 2 bad arguments)."""
import json
import os
import traceback

from scoring import html_report, judge_prompts, rubric as rubric_module, run_info, workdir
from scoring.adapters import measuring_adapters
from scoring.adapters.base import measure_items
from scoring.aggregate import UNSCORED, build_rows, item_facts, summarize
from scoring.arguments import ArgumentError, parse
from scoring.detector import detect
from scoring.errors import OutputError, ProjectError, RubricError
from scoring.evidence import EvidenceIngester, attach, never_run, note_lines, run_info_facts
from scoring.presentation import RunInfo, WorkbookInput
from scoring.results import read_results, validation_report
from scoring.rubric import not_applicable_ids
from scoring.signals import gather
from scoring.validator import JudgmentMerger, relative_path

EXIT_OK = 0
EXIT_RUNTIME_ERROR = 1
EXIT_BAD_ARGUMENTS = 2
ERROR_PREFIX = "quality-score: "
OPENPYXL_MISSING = "openpyxl is required: pip install openpyxl"
RUBRIC_FILE = "rubric.json"
NO_SCORE = "none"
REPORT_LINE = "report: %s\n"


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
    return _json({"workDir": work_dir, "slices": slices, "skippedFiles": list(plan.skipped_files),
                  "generatedFiles": list(plan.generated_files), "skippedFolders": list(plan.skipped_folders)}), [warning.message] if warning else []


def _validate(invocation, environment, skill_dir):
    run_plan = workdir.load(invocation.work_dir)
    results, problems = read_results(invocation.results, [part.id for part in run_plan.slice_plan.slices])
    return _json(validation_report(run_plan, results, problems)), []


def _unscored_note(rows):
    unscored = sum(1 for row in rows if row.status == UNSCORED)
    return ["%d item(s) have no valid evidence and are not in the overall score" % unscored] if unscored else []


def _notes(shortfalls, skipped, generated=()):
    notes = ["slice %s: %d assigned file(s) were not read: %s" % (item.sliceId, len(item.unreadFiles), ", ".join(item.unreadFiles))
             for item in shortfalls]
    if skipped:
        notes.append("%d file(s) could not be read and were skipped: %s" % (len(skipped), ", ".join(skipped)))
    if generated:
        notes.append(run_info.generated_files_note(generated))
    return notes


def _collect_notes(problems, merged, run_plan, rows, measured, evidence, report_notes):
    """Every note of a build, in the order the run reports them."""
    return (["cannot use result file %s: %s" % (problem.file, problem.error) for problem in problems]
            + _notes(merged.shortfalls, run_plan.slice_plan.skipped_files, run_plan.slice_plan.generated_files)
            + _unscored_note(rows) + list(measured.notes) + note_lines(evidence) + report_notes)


def _origin(error):
    """`file:line` of the innermost frame of the traceback of `error`."""
    frame = traceback.extract_tb(error.__traceback__)[-1]
    return "%s:%d" % (os.path.basename(frame.filename), frame.lineno)


def _write_report(workbook_input, workbook_path):
    """(path of the HTML report beside the workbook, notes): a report that cannot be built or written is a note, never a lost workbook."""
    try:
        return html_report.write(workbook_input, workbook_path), []
    except OutputError as error:
        return None, [str(error)]
    except Exception as error:  # the workbook is already written: whatever the report hits (a bad row, text that cannot be encoded) must not lose it
        return None, ["cannot build the HTML report: %s: %s (at %s)" % (type(error).__name__, error, _origin(error))]


def _result_text(path, summary, report):
    overall = NO_SCORE if summary.overall is None else "%.1f" % summary.overall
    return "%s\noverall score: %s\n%s" % (path, overall, REPORT_LINE % report if report else "")


def _build(invocation, environment, skill_dir):
    from scoring.xlsx_writer import write
    run_plan = workdir.load(invocation.work_dir)
    rubric = _run_rubric(run_plan.rubric_path, run_plan.extras)
    results, problems = read_results(invocation.results + invocation.rescores, [part.id for part in run_plan.slice_plan.slices])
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
                   workdir.layer_names(profile.layers), measured.toolsRan, measured.onlineChecks, files_read,
                   run_info.size_facts(profile) + run_info.left_out_facts(run_plan.slice_plan)
                   + run_info.extras_facts(run_plan.extras),
                   run_info_facts(evidence), item_facts(rows))
    workbook_input = WorkbookInput(rows, summary, info, rubric)
    path = write(workbook_input, environment.get_cwd(), environment.now)
    report, report_notes = _write_report(workbook_input, path)
    notes = _collect_notes(problems, merged, run_plan, rows, measured, evidence, report_notes)
    return _result_text(path, summary, report), notes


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
    except (RubricError, ProjectError, OutputError, OSError) as error:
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
