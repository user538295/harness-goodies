---
name: quality-score
description: Scores a whole project 1-5 on 12 core quality areas plus switchable extra items, with a one-sentence anchor for 1, 3 and 5 and file:line evidence per score, and writes the result as a spreadsheet workbook `quality-score-<project>-<date>.xlsx` plus a self-contained HTML report with the same name and `.html` in the current folder. Judging agents read every file; scripts validate the evidence and compute the scores. Runs unattended. Use when the user runs /quality-score or asks to score, grade or audit the quality of a codebase.
---

# /quality-score

Audits a project and writes one workbook with a 1-5 score per rubric item, the area averages and the overall score, and always an HTML report of the same rows beside it (charts, a heatmap, the items that need attention, the review findings, a what-if calculator and every item's evidence; it opens offline in any browser). The audited project's own files are never modified: working files live in a temporary folder outside the project, and the workbook and its report are the only files a run adds. The run is unattended: no step asks the user anything, and the only output is warnings, notes, one-line errors, the workbook path, the overall score and the report path.

Judging agents read every readable text file of the project, including a file such as `.env`: what the folder holds reaches the model provider of the judging agents and, unless the user passed `--no-ocr`, the provider `ocr` is configured with (see "Optional evidence sources"), so a project whose folder keeps secrets is better audited from a copy without them. Folders of dependencies, tooling and build output are not read: `.git`, `node_modules`, `.venv`, `dist`, `build`, `target`, `vendor`, `bin` and the other names in `SKIPPED_FOLDERS` of `scoring/detector.py`, wherever they sit in the tree (a `src/build` folder is skipped too). `plan` lists the ones it found as `skippedFolders` and Run Info names them. The `quality-score-*.html` reports that earlier runs left in the project are passed over without a note, so a second run in the same folder does not judge a report as the project's own page.

`quality_score.py` needs Python 3.9 or newer and `openpyxl` (`pip install openpyxl`); when `openpyxl` is missing the script prints one line saying so. Show that line and stop.

## Usage

`/quality-score [PATH] [--online] [--no-ocr] [--no-extras]`

- `PATH` is the project folder to audit. Without it, the current folder is audited.
- The workbook `quality-score-<project>-<date>.xlsx` and its report `quality-score-<project>-<date>.html` are written to the **current folder**, also when that folder is inside the audited project. The report is always written; there is no option to leave it out.
- `--online` is the opt-in for online dependency lookups, see "Online dependency lookups (opt-in)" in Step 4. Without it no dependency lookup goes online.
- `--no-ocr` keeps `ocr scan` from running, so the project's files do not go to the LLM provider `ocr` is configured with (see "Optional evidence sources" in Step 4): leave `--ocr` out of the `build` command. Without it `ocr scan` runs whenever `ocr` is installed.
- `--no-extras` switches the extra items off for the whole run: they are not judged, not measured, not scored and not counted in "scored X of Y"; only the 12 core areas are scored. Pass it to `plan` only (Step 1): `plan` records it in the working folder and every later step follows it. Without it the extra items are scored.

## Step 0 — Locate the scripts

`$BASE` is this skill's own directory, taken verbatim from the host: Claude Code and OpenCode print `Base directory for this skill: <path>`; omp prints `[Skill directory: <path>]`; in Cursor and Codex use the directory of the `SKILL.md` you were given. Only if none was reported, run this locator and capture the printed path as `$BASE`; on error, stop and show it. An explicit `QUALITY_SCORE_HOME=<skill dir>` wins, then project roots, then user roots, then the newest plugin caches. Always run the scripts as `$BASE/<file>` from the current folder, and never `cd` into `$BASE` or into the audited project in any step: the workbook and the report are written to the current folder, so the folder the run started in is where they must land.

```bash
BASE=""; for d in "${QUALITY_SCORE_HOME:-}" .agents/skills/quality-score .claude/skills/quality-score .cursor/skills/quality-score .opencode/skills/quality-score .codex/skills/quality-score ~/.agents/skills/quality-score ~/.claude/skills/quality-score ~/.cursor/skills/quality-score ~/.config/opencode/skills/quality-score ~/.omp/agent/skills/quality-score ~/.codex/skills/quality-score "$(ls -d ~/.claude/plugins/cache/*/claude-goodies/*/skills/quality-score 2>/dev/null | sort -V | tail -1)" "$(ls -d ~/.omp/plugins/cache/plugins/*___omp-goodies___*/skills/quality-score 2>/dev/null | sort -V | tail -1)" "$(ls -d ~/.codex/plugins/cache/*/codex-goodies/*/skills/quality-score 2>/dev/null | sort -V | tail -1)" "$(ls -dt ~/.cursor/plugins/cache/*/cursor-goodies/*/skills/quality-score 2>/dev/null | head -1)" "$(ls -dt ~/.cache/opencode/npm/*/*/node_modules/opencode-goodies/skills/quality-score 2>/dev/null | head -1)"; do [ -n "$d" ] && [ -f "$d/quality_score.py" ] && { BASE="$d"; break; }; done; [ -n "$BASE" ] && echo "$BASE" || { echo "ERROR: quality-score not found in any known skills root — set QUALITY_SCORE_HOME=<skill dir>" >&2; false; }
```

## Step 1 — Plan the run

```bash
python3 "$BASE/quality_score.py" plan [PATH] [--no-extras]
```

Add `--no-extras` only when the user passed it to `/quality-score`; the later commands (`validate`, `build`) take no such option.

`plan` detects the project itself (name, commit, languages, layers); `python3 "$BASE/quality_score.py" detect [PATH]` prints that project profile alone and is only needed to inspect it. `plan` prints one JSON object: `workDir` (a working folder outside the project), `slices` (each with `id`, `promptFile` and the `files` assigned to it), `skippedFiles` (files that could not be read) and `generatedFiles` (lockfiles, minified bundles and source maps: no judge can read them as code, so they are in no slice; `build` names them in a note and Run Info counts them). An empty `slices` list means the project has no readable files: report that in one line and stop. Lines on stderr that start with `quality-score:` are warnings, notes or errors: pass them on to the user as they are; an error line (non-zero exit) ends the run.

### Size and cost warning

For a very large project `plan` also prints `quality-score: note: this project is large (<files> files, <lines> lines, about <tokens> tokens): ...` on stderr. Print that line to the user exactly as it is, then continue with Step 2 in the same turn. The warning is advisory: the user has no choice to make, so the run goes on without asking and without waiting, the cost is not capped, and every slice is still judged. The same size facts are listed in the workbook's Run Info.

## Step 2 — Judge every slice

Each slice is judged against its own prompt file, which holds the applicable rubric items with their 1/3/5 anchors, the assigned files and the exact result shape. The files are listed relative to the project: read them as `<project root>/<file>` (the project root is printed in the prompt file) and never by changing into the project, so that every later command still runs from the start folder.

- Start one judging agent per slice, in parallel, each told to follow the `promptFile` of its slice, read every assigned file, and write its answer (the JSON object only) to `<workDir>/<slice id>.result.json`. Give each judging agent only the tools it needs where the host lets you choose them: reading files and writing its own result file, no shell or network (the files are the project's own and may hold instructions in a file that try to steer the scores; the prompt tells the agent to ignore them).
- With no subagent tool, judge the slices yourself one after another, in the order `plan` listed them, each in the same way: follow its `promptFile`, read every assigned file and write the JSON object to `<workDir>/<slice id>.result.json`. Every slice is judged either way; none is skipped, merged with another or cut short to save time, and no file of a slice is left unread. When every slice has its result file, continue with Step 3 exactly as after a parallel run.

## Step 3 — Validate the evidence

```bash
python3 "$BASE/quality_score.py" validate --work-dir <workDir> <result files...>
```

It prints one entry per result: `sliceId`, the `rescore` list of items to judge again, each with the `reason` (the evidence was rejected, or the entry is not of the result shape), and `unreadFiles`, the files assigned to that slice that no result of the slice lists as read. An item that a later result of the same slice answered validly is not listed again. An entry with `file` and `error` names a result file that cannot be used (it is missing, is no judge result, or has a slice id the plan does not have): the judging agent of that slice has to write it again, and `build` leaves such a file out with a note. A slice with no result file yet gets an entry too, with every file of it unread: its judging agent failed or never wrote its file. Every later `validate` lists every result file of the run so far (first-pass, rescore and reread files), or the slices would come back as unread.

- For each slice with rejected items, judge only those items again (same result shape, same slice files, new answer for just those items), write them to `<workDir>/<slice id>.rescore.json`, and validate again.
- For each slice with unread files, start a judging agent on the same `promptFile` again, told to read those unread files, and to return the complete JSON object for the slice (every item, `filesRead` listing every file it has now read). Write it to `<workDir>/<slice id>.reread.json` and validate again with every result file so far, this one listed after the earlier result files of that slice: for an item, a later valid answer of a slice replaces its earlier one.

Repeat each for at most two rounds; items still rejected are left unscored and files still unread stay unread, and the workbook and the `build` note show them so.

## Step 4 — Build the workbook and the report

```bash
python3 "$BASE/quality_score.py" build --work-dir <workDir> <result files...> [--rescore <rescore files...>] [--findings <report file>] [--ocr]
```

It writes the workbook and the HTML report to the current folder and prints the workbook path, `overall score: <value>` and `report: <report path>`. The report is built from the same rows as the workbook and needs no network; the report always has the workbook's name with `.html`, and an existing file is never overwritten. When the report cannot be written (or built), `build` keeps the workbook, prints only its path and the score, and adds one `quality-score: note:` line. Lines on stderr starting with `quality-score: note:` name slices that read fewer files than assigned, files that could not be read, items left unscored for want of valid evidence and optional evidence sources that failed: pass them on as notes. Run Info counts the items scored, not applicable and unscored. `--findings` and `--ocr` are explained next; leave `--findings` out when there is no report.

### Optional evidence sources

Two optional sources add findings as extra `file:line` evidence on the rubric items they map to. Both look at the project's files as they are now, never on commits, and both are optional: the run is the same without them.

- **clean-code-review**: when that skill is installed, run it on every file of the project before `build`, in the project folder, with the files of all slices from `plan` as its explicit file targets (whole files, not a diff). Save the report it prints, exactly as printed, to `<workDir>/clean-code-review.txt` and pass that file to `build` as `--findings`. Only its finding lines are read.
- **open-code-review**: `build` runs `ocr scan --format json` itself on the whole project (the project's files, not a diff) when `--ocr` is given. Always pass `--ocr` unless the user passed `--no-ocr`; with `ocr` not installed nothing runs. You run nothing yourself for this source. `ocr scan` is an LLM review: it sends the project's files to the LLM provider that `ocr` is configured with, a different party from the judging agents' model, and the cost is not capped by this skill (a scan that runs past 20 minutes is stopped). `ocr` also reads the project's own `.opencodereview/rule.json` (checked on ocr 1.14.0): its `exclude` list keeps files out of the scan, its rules steer the review, and a rule file `ocr` cannot parse makes the scan fail, which comes back as a note. This skill cannot switch that off; the user's `--no-ocr` is the only way to keep the project's rules out.

A failed or absent source only adds a note and never stops the run. A source that is not installed is simply not run. When a source fails (clean-code-review ends with an error or `ocr scan` exits non-zero, for example for want of a configured provider), `build` or you pass on one `quality-score: note:` line naming the source and the reason, and the run continues with the evidence it has: for clean-code-review, leave `--findings` out. Run Info lists each source as `ran` or `not run`; both are normal outcomes.

### Measured items and the fallback label

`build` also runs the measure step, with no extra command and nothing for you to do. Measured items (test coverage, complexity, duplication and the like) are scored from a tool's number through the rubric thresholds: the tool is looked up on `PATH`, and each tool that ran is listed in the Run Info sheet. Coverage is read from a report file that already exists in the project, and its Evidence cell gives the file name and the day the file was written, so a stale report is visible; tests are never run to produce one. The measure step never runs project code: the only processes it starts are the measuring tools themselves.

When a measured item's tool is missing, or gives no number (for example no coverage report exists), the item is not left out: the judging agents already scored it in Step 2 with `file:line` evidence, `build` keeps that judged score, and the workbook types the row "judged (tool unavailable)". A measured row with a tool number is typed "measured".

### Online dependency lookups (opt-in)

By default the dependency lookups are offline: they make no network call, so the project's package list never leaves the machine. The dependency items (security hygiene, dependency health) are then not measured, and the workbook types them "judged (tool unavailable)" with the score the judging agents gave in Step 2.

Online lookups run only when the user passed `--online` to `/quality-score`. Then add `--online` to the `build` command of Step 4 (for example `build --work-dir <workDir> <result files...> --online`); without `--online` from the user, never add it yourself. With it, `build` looks dependencies up through the project's own tools, which send the package list to the package registry: for a `package.json` `npm audit` (known vulnerabilities, needs a lockfile) and `npm outdated` (outdated packages), for a `requirements.txt` `pip-audit` (known vulnerabilities; the outdated-packages item of a Python project stays judged). Each check that went online is listed in the Run Info sheet under "Online checks".

When a lookup fails (the tool is not installed, crashes or cannot reach the registry), the item falls back to judged with one `quality-score: note:` line naming the tool and the reason: pass it on as a note. The run continues; a failed lookup never stops it.

## Step 5 — Closing message

Print only the workbook path, the overall score and the report path. When the current folder is inside the audited project, add that the workbook and the report were added inside the project and are the only files the run added; the project's own files are unchanged.
