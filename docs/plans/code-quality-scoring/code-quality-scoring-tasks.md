---
feature: Code Quality Scoring Skill
plan: code-quality-scoring-team-plan.md
status: done         # draft → in-progress → done
---

# CQS · Code Quality Scoring Skill — Task Breakdown

**Story Points:** 40 — estimated 2026-12-15 with /estimate

**How to read this file**

- This is the **order view** for `code-quality-scoring-team-plan.md` — every task is a single-role checkbox in execution order, opening with a dependency graph.
- **Phases are vertical slices**: each delivers a working end-to-end increment, not a horizontal layer. No separate "integrate" phase. Sliced with the `vertical-slicer` skill (verticality test, smell list, behaviour-first order).
- Each task carries the **role tag at the end of its title line**, then sub-bullets: **layer · estimate** (decimal hours), **needs · completes**, and a **Tests** block. **needs** = predecessor tasks; **completes** = the scenario `S#` (from the plan) it makes true, or the contract `C#` (from the plan) it realises.
- **Tests** are tagged by level. **Unit and integration tests belong to the implementing dev** (test-first); **e2e and manual tests are the tester's tasks**. The close-out task writes no tests.
- IDs (`BE-#`/`FE-#`/`T-#`/`K#`) are this file's traceability thread; `S#`/`C#`/`Q#` are defined in the plan.
- Planned files appear as code spans (they do not exist yet); existing files are links. The new skill lives in `skills/quality-score/` of this repo; its Python modules live under `scoring/` (names follow the [estimate](../../../skills/estimate/SKILL.md) package style).
- **Rule:** edit your own tasks freely.

---

## References

- **Plan:** [code-quality-scoring-team-plan.md](./code-quality-scoring-team-plan.md) — the full team plan (contracts, scenarios, architecture, allocation). **Always read the plan before you start planning the next task** — it holds the context this file only cites (`S#`/`C#`/`Q#`).
- **Brief:** [code-quality-scoring-brief.md](./code-quality-scoring-brief.md) — the source feature brief behind the plan.

---

## Task Breakdown

Single-role tasks in execution order, grouped into **vertical slices**.

### Dependency graph

```mermaid
flowchart LR
  K1([K1 · align])
  subgraph P1["Phase 1 · Score a project and open the workbook"]
    BE1["BE-1 rubric+loader"]
    BE2["BE-2 detector"]
    BE3["BE-3 slices+prompts"]
    BE4["BE-4 validator+merge"]
    BE5["BE-5 aggregation"]
    BE6["BE-6 xlsx writer"]
    BE7["BE-7 entry+wiring"]
    FE1["FE-1 SKILL.md"]
    T1["T-1 e2e+manual"]
  end
  subgraph P2["Phase 2 · Library or CLI with N/A items"]
    BE8["BE-8 N/A rules"]
    BE9["BE-9 layers+personal data"]
    T2["T-2 e2e"]
  end
  subgraph P3["Phase 3 · Size warning"]
    BE10["BE-10 size advisor"]
    FE2["FE-2 warning text"]
    T3["T-3 large repo"]
  end
  subgraph P4["Phase 4 · Tool-backed scores"]
    BE11["BE-11 adapter base"]
    BE12["BE-12 coverage+git"]
    BE13["BE-13 complexity etc"]
    FE3["FE-3 measure text"]
    T4["T-4 e2e"]
  end
  subgraph P5["Phase 5 · Optional evidence"]
    BE14["BE-14 evidence"]
    FE4["FE-4 evidence text"]
    T5["T-5 e2e+manual"]
  end
  subgraph P6["Phase 6 · Offline unless opted in"]
    BE15["BE-15 dependency audit"]
    FE5["FE-5 online switch"]
    T6["T-6 e2e"]
  end
  subgraph P7["Phase 7 · Core areas"]
    BE16["BE-16 code areas"]
    BE17["BE-17 design areas"]
    BE18["BE-18 test areas"]
    T7["T-7 e2e"]
  end
  subgraph P8["Phase 8 · Extra items"]
    BE19["BE-19 extras 1-7"]
    BE20["BE-20 extras 8-12"]
    BE21["BE-21 extras switch"]
    FE6["FE-6 extras option"]
    T8["T-8 e2e"]
  end
  subgraph P9["Phase 9 · Calibration"]
    BE22["BE-22 fixtures"]
    T9["T-9 calibration"]
  end
  subgraph P10["Phase 10 · Every harness"]
    FE7["FE-7 no-subagent text"]
    BE23["BE-23 manifest"]
    T10["T-10 five harnesses"]
    T11["T-11 /aaa review"]
  end
  T12([T-12 · close-out & acceptance])

  K1 --> BE1 & BE2
  BE1 --> BE3 & BE4 & BE5 & BE6
  BE2 --> BE3 & BE6
  BE4 --> BE5
  BE5 --> BE6
  BE6 --> BE7
  BE2 & BE3 & BE4 & BE5 --> BE7
  BE7 --> FE1
  BE7 --> T1
  FE1 --> T1
  BE2 & BE5 & BE6 --> BE8
  BE2 & BE7 & BE8 --> BE9
  BE7 & BE8 & BE9 --> T2
  BE2 & BE7 --> BE10
  BE10 & FE1 --> FE2
  BE10 & FE2 --> T3
  BE1 & BE5 & BE7 --> BE11
  BE2 & BE11 --> BE12
  BE11 --> BE13
  BE11 & FE1 --> FE3
  BE12 & BE13 & FE3 --> T4
  BE1 & BE7 --> BE14
  BE14 & FE1 --> FE4
  BE14 & FE4 --> T5
  BE11 --> BE15
  BE15 & FE1 --> FE5
  BE15 & FE5 --> T6
  BE1 & BE11 --> BE16
  BE8 & BE11 --> BE17
  BE12 & BE16 --> BE18
  BE16 & BE17 & BE18 --> T7
  BE11 & BE15 --> BE19
  BE9 & BE13 --> BE20
  BE5 & BE19 --> BE21
  BE21 & FE1 --> FE6
  BE16 & BE17 & BE18 & BE19 & BE20 & BE21 & FE6 --> T8
  BE17 & BE18 & BE19 & BE20 --> BE22
  BE22 --> T9
  FE1 --> FE7
  BE7 --> BE23
  FE7 & BE23 & T1 & T2 & T3 & T4 & T5 & T6 & T7 & T8 & T9 --> T10
  T10 --> T11
  T1 & T2 & T3 & T4 & T5 & T6 & T7 & T11 --> T12
```

### Phase 0 · Kickoff *(prerequisite; the one cross-cutting step)*

- [x] **K1** — Agree the Contracts C1–C6 and the Scenarios with the team #team
    - — · 1.0h
    - completes C1, C2, C3, C4, C5, C6
    - Tests

### Phase 1 · Score a project and open the workbook *(the walking skeleton: run the skill on a project and get a workbook of judged scores with evidence; carries the rubric format, the project profile and the workbook layout)*

- [x] **BE-1** — Rubric data file (a thin first item set: judged items plus one each of a UI, database, API, personal-data, coverage, complexity, git-history and dependency item; a version; 1/3/5 anchors; BE-16–BE-20 later extend and replace these items and keep their IDs) and its loader and validator `scoring/rubric.py`; the rubric file is JSON, load-checked like [store.py](../../../skills/estimate/estimation/store.py); the 85% bar is measured with the installed `coverage` command #backend-role
    - Entity · 6.0h
    - needs K1 · completes C1
    - Tests
        - #unit_test — `test_load_rejects_duplicate_item_id` — two items with one ID fail to load
        - #unit_test — `test_load_rejects_missing_anchor` — an item without a 1, 3 or 5 sentence fails to load
        - #unit_test — `test_load_rejects_measured_item_without_spec` — a measured item needs a measured spec
        - #unit_test — `test_load_rejects_unknown_area_and_wrong_version` — an unknown area or a wrong version fails to load
        - #unit_test — `test_thin_rubric_has_one_item_per_applicability_and_type` — the thin set holds every applicability and item type that Phases 2, 4 and 6 need
        - #integration_test — `test_shipped_rubric_loads_and_keeps_item_ids` — the shipped file loads and its IDs match a golden list
- [x] **BE-2** — Project detector `scoring/detector.py`: name from the folder, commit (absent outside git), languages, layers present, size; git read through an injected runner #backend-role
    - Interface Adapter · 4.0h
    - needs K1 · completes C2
    - Tests
        - #unit_test — `test_detect_names_project_from_folder` — the project name is the folder name
        - #unit_test — `test_detect_languages_and_layers_from_file_tree` — languages and the UI, database, API, test layers come from the files
        - #unit_test — `test_detect_size_counts_files_lines_and_tokens` — size is files, lines and estimated tokens
        - #integration_test — `test_detect_git_and_non_git_project` — a git project has a commit, a plain folder has none and does not fail
- [x] **BE-3** — Judge slicing and prompts `scoring/judge_prompts.py`: every file of the codebase goes to exactly one slice; prompts are generated from the rubric #backend-role
    - Use Case · 5.0h
    - needs BE-1, BE-2 · completes S16
    - Tests
        - #unit_test — `test_slices_cover_every_file_exactly_once` — no file is missed or read twice
        - #unit_test — `test_slices_are_deterministic` — the same tree gives the same slices
        - #unit_test — `test_prompt_lists_every_applicable_item_with_anchors` — a prompt holds each item and its 1/3/5 sentences
        - #integration_test — `test_slice_plan_on_fixture_tree` — a fixture tree yields a plan whose assigned files equal the tree
- [x] **BE-4** — Evidence validator and merge `scoring/validator.py`: a score needs a real `file:line` inside the project; invalid items are re-scored once; items still invalid become unscored; short slices are reported #backend-role
    - Use Case · 5.0h
    - needs BE-1 · completes C5, S13, S14, S15, S17
    - Tests
        - #unit_test — `test_validate_accepts_real_file_and_line` — a valid reference is accepted and the score keeps its matched anchor sentence
        - #unit_test — `test_validate_rejects_missing_file_out_of_range_line_and_no_evidence` — each defect returns the item for re-scoring
        - #unit_test — `test_merge_unscored_after_rescore` — a still-invalid item becomes an unscored row with the rationale "unscored: no valid evidence"
        - #integration_test — `test_merge_reports_slice_shortfall_and_failed_slice` — a slice that read fewer files than assigned, or failed, is reported and not scored over
        - #integration_test — `test_validate_against_real_tree_on_disk` — references are checked against files in a temp project
- [x] **BE-5** — Scoring and aggregation core `scoring/aggregate.py` (pure, no I/O): row status, area averages, equal-weight overall, "scored X of Y" #backend-role
    - Entity · 4.0h
    - needs BE-1, BE-4 · completes S23
    - Tests
        - #unit_test — `test_area_average_ignores_unscored_rows` — unscored and N/A rows are left out of the average
        - #unit_test — `test_overall_is_mean_of_area_averages` — areas with different item counts weigh the same
        - #unit_test — `test_scored_of_total_counts_unscored_as_not_scored` — the "scored X of Y" text matches the rows
- [x] **BE-6** — xlsx writer `scoring/xlsx_writer.py` and cached values `scoring/xlsx_cache.py` (extracted from `inject_cached_values` in [build_xlsx.py](../../../skills/clean-code-review/measurement/build_xlsx.py), extended to text results with XML escaping): sheets Summary, Scores, Rubric, Run Info with live formulas; file name with a time suffix on a clash #backend-role
    - Interface Adapter · 8.0h
    - needs BE-1, BE-2, BE-5 · completes C6, S25, S26
    - Tests
        - #unit_test — `test_file_name_adds_time_suffix_only_on_clash` — an existing name is never overwritten
        - #unit_test — `test_cache_escapes_xml_and_marks_text_results` — a text formula result is stored as an escaped string value
        - #unit_test — `test_cache_matches_formula_results` — cached numbers equal what the formulas compute
        - #integration_test — `test_workbook_has_four_fixed_sheets_and_one_row_per_item` — sheet names, column order and one Scores row per item
        - #integration_test — `test_workbook_every_formula_cell_has_cached_value` — reloading with values only shows no empty formula cell
        - #integration_test — `test_two_runs_share_item_ids_and_rubric_version` — two workbooks carry the same IDs and version in Run Info
- [x] **BE-7** — Entry script `quality_score.py` and `scoring/cli.py`: path default is the current folder; one-line stop when `openpyxl` is missing; judged flow wired end to end; workbook written to the current folder; project files untouched, working files outside the project; prints path and overall score #backend-role
    - Frameworks & Drivers · 5.0h
    - needs BE-2, BE-3, BE-4, BE-5, BE-6 · completes S1, S2, S27, S29
    - Tests
        - #unit_test — `test_args_default_path_is_current_folder` — no path argument audits the current folder
        - #integration_test — `test_missing_openpyxl_stops_with_one_line` — the entry script run with the import blocked prints one install line and exits non-zero
        - #integration_test — `test_run_writes_workbook_to_current_folder_and_prints_path_and_score` — a fixture run with no path argument and canned judge output writes the workbook to the current folder and reports its path and score
        - #integration_test — `test_run_leaves_project_unchanged_except_workbook` — a tree hash before and after matches, also when the current folder is inside the project
- [x] **FE-1** — `skills/quality-score/SKILL.md` first cut: portable frontmatter, `/quality-score` usage, the locator Step 0 copied from [clean-code-review](../../../skills/clean-code-review/SKILL.md) with its own override variable, the steps, the closing message, no wording that asks or waits #frontend-role
    - Presentation · 5.0h
    - needs BE-7 · completes S33, S35
    - Tests
        - #unit_test — `test_skill_doc_has_required_terms_and_no_question_wording` — command name, steps and closing message present; no "ask the user", "confirm" or "wait for approval" (pattern of [test_skill_doc.py](../../../skills/estimate/tests/test_skill_doc.py))
        - #unit_test — `test_skill_doc_frontmatter_is_portable_and_links_resolve` — only portable keys, every relative link resolves
        - #integration_test — `test_locator_finds_skill_in_five_harness_layouts` — the locator loop finds the skill in each fixture home (pattern of [test_locator.sh](../../../skills/estimate/tests/test_locator.sh))
- [x] **T-1** — Run the skill on a small fixture project and open the workbook: console output, workbook sheets, project unchanged, cached values in non-recalculating viewers, edit-and-recalculate in a spreadsheet app #tester-role
    - — · 4.0h
    - needs BE-7, FE-1 · completes S1, S2, S16, S25, S27, S33, S38
    - Tests
        - #e2e_test — `test_pipeline_run_writes_workbook_and_leaves_project_unchanged` — script pipeline with no path argument and canned judge output from a temp folder: tree hash compared, files-read count equals the tree's file count
        - #e2e_test — `test_workbook_cached_values_readable_without_recalculation` — reload with values only: no formula cell is empty
        - #manual_test — Real harness run (non-automatable: needs an agent, no LLM runner and no CI) — run `/quality-score` on a fixture project; every file is read by some agent, Run Info shows the files-read count, and the console shows no prompt, only warnings, notes, one-line errors, the path and the score
        - #manual_test — Preview and Quick Look show values — open the workbook in Preview and Quick Look and confirm no blank cell
        - #manual_test — Edit a score (non-automatable: no headless Excel or Numbers) — change a Scores cell in Excel or Numbers; the area average, overall and "scored X of Y" update

### Phase 2 · Score a library or CLI with non-applicable items left out *(items with no UI, database, API or personal data become N/A and drop out of the totals)*

- [x] **BE-8** — Applicability and N/A rules in rubric and aggregation: items declare when they apply; N/A rows are excluded; an all-N/A area leaves the mean; test items are never N/A #backend-role
    - Use Case · 4.0h
    - needs BE-2, BE-5, BE-6 · completes S18, S20
    - Tests
        - #unit_test — `test_library_profile_marks_ui_database_api_items_not_applicable` — no UI, database or API gives N/A rows
        - #unit_test — `test_all_not_applicable_area_is_left_out_of_overall` — no divide by zero
        - #unit_test — `test_test_items_are_never_not_applicable` — a project with no tests still scores its test items
        - #integration_test — `test_library_fixture_summary_shows_scored_xOf_y` — a library fixture shows the right counts in Summary
- [x] **BE-9** — Detector: multi-language and monorepo projects as one project, and the personal-data flag #backend-role
    - Interface Adapter · 3.0h
    - needs BE-2, BE-7, BE-8 · completes S3, S19
    - Tests
        - #integration_test — `test_monorepo_run_run_info_lists_languages_and_layers` — a monorepo fixture is scored as one project and Run Info lists all its languages and layers
        - #unit_test — `test_detect_personal_data_flag` — signals of personal data set the flag, otherwise it is off
        - #integration_test — `test_no_personal_data_marks_privacy_item_not_applicable` — the privacy item is N/A end to end
- [x] **T-2** — Library and monorepo fixtures through the whole pipeline #tester-role
    - — · 3.0h
    - needs BE-7, BE-8, BE-9 · completes S3, S18, S19, S20
    - Tests
        - #e2e_test — `test_library_fixture_not_applicable_rows_and_totals` — library fixture: UI, database, API and privacy items are N/A, an all-N/A area leaves the overall, "scored X of Y" correct
        - #e2e_test — `test_monorepo_fixture_run_info_lists_languages_and_layers` — monorepo is one project with all languages in Run Info
        - #manual_test — Real harness run on a monorepo (non-automatable: needs an agent) — Run Info lists the same languages and layers as the fixture run

### Phase 3 · Get a size and cost warning before a very large run *(the run warns and continues without asking)*

- [x] **BE-10** — Size advisor in `scoring/run_info.py`: named size and cost thresholds, advisory warning text, and the size and cost facts added to Run Info #backend-role
    - Use Case · 3.0h
    - needs BE-2, BE-7 · completes S4
    - Tests
        - #unit_test — `test_warn_below_threshold_is_silent` — a small project gets no warning
        - #unit_test — `test_warn_above_threshold_is_advisory_and_never_blocks` — a large project gets a warning and the run continues
        - #integration_test — `test_large_fixture_warns_then_completes` — a generated large tree warns, then writes the workbook
- [x] **FE-2** — SKILL.md prints the size and cost warning and continues without asking #frontend-role
    - Presentation · 1.0h
    - needs BE-10, FE-1 · completes S33
    - Tests
        - #unit_test — `test_skill_doc_warning_is_print_only` — the warning step contains no question or wait
- [x] **T-3** — Large repository run #tester-role
    - — · 2.0h
    - needs BE-10, FE-2 · completes S4
    - Tests
        - #e2e_test — `test_large_tree_prints_warning_and_writes_workbook` — script pipeline on a generated large tree
        - #manual_test — Real large repo (non-automatable: needs an agent and a large real repo) — warning visible, run continues without a prompt

### Phase 4 · Get tool-backed scores, with a labelled fallback *(measured items use available tools; a missing tool falls back to judged)*

- [x] **BE-11** — Measuring adapter base `scoring/adapters/base.py` (available, requires-network, measure; injected `which` and `run` as in [environment.py](../../../skills/estimate/estimation/environment.py)), threshold-to-score mapping from the rubric, "judged (tool unavailable)" fallback, Run Info tools list, measure step wired into the run #backend-role
    - Use Case · 5.0h
    - needs BE-1, BE-5, BE-7 · completes C3, S5, S6
    - Tests
        - #unit_test — `test_thresholds_map_to_score_bands` — a tool number maps to 1–5 through the rubric thresholds
        - #unit_test — `test_unavailable_tool_falls_back_to_judged_with_label` — the row is typed "judged (tool unavailable)"
        - #integration_test — `test_fake_tool_on_path_scores_item_as_measured` — a fake tool on a temp PATH gives a measured row and a Run Info entry
        - #integration_test — `test_no_project_code_executed` — adapters spawn no process that runs project code
- [x] **BE-12** — Adapters for an existing coverage report (never runs tests) and for git history #backend-role
    - Interface Adapter · 5.0h
    - needs BE-2, BE-11 · completes S7, S8, S28
    - Tests
        - #unit_test — `test_coverage_report_value_from_existing_file` — the value comes from an existing report
        - #unit_test — `test_no_coverage_report_unavailable` — no report means unavailable, not an error
        - #unit_test — `test_git_non_git_project_is_unavailable` — history items are unavailable outside git
        - #integration_test — `test_coverage_item_runs_no_tests` — scoring coverage spawns no test process
        - #integration_test — `test_no_coverage_report_row_typed_judged` — with no report the coverage row is judged and labelled
- [x] **BE-13** — Adapters for complexity, duplication and dependency cycles (tools found on `PATH`, unavailable otherwise) and scans for unresolvable imports and stub markers (signals for the AI slop item) #backend-role
    - Interface Adapter · 7.0h
    - needs BE-11 · completes S5
    - Tests
        - #unit_test — `test_complexity_adapter_parses_tool_output` — canned tool output becomes a measurement
        - #unit_test — `test_duplication_adapter_parses_tool_output` — canned output becomes a measurement
        - #unit_test — `test_cycle_adapter_parses_tool_output` — canned output becomes a measurement
        - #unit_test — `test_import_and_stub_scans_count_signals` — unresolvable imports and stub markers are counted
        - #integration_test — `test_missing_tools_every_item_falls_back_to_judged` — with no tools on PATH the run still completes
- [x] **FE-3** — SKILL.md describes the measure step and the fallback label #frontend-role
    - Presentation · 1.0h
    - needs BE-11, FE-1 · completes S6
    - Tests
        - #unit_test — `test_skill_doc_mentions_fallback_label_and_no_project_code` — the text names "judged (tool unavailable)" and states no project code runs
- [x] **T-4** — Measured, fallback and non-git fixtures through the pipeline #tester-role
    - — · 3.0h
    - needs BE-12, BE-13, FE-3 · completes S5, S6, S7, S8, S28
    - Tests
        - #e2e_test — `test_fixture_with_coverage_report_rows_measured` — a project with a report gets a measured coverage row
        - #e2e_test — `test_fixture_without_tools_rows_labelled_tool_unavailable` — no tools gives labelled judged rows
        - #e2e_test — `test_non_git_fixture_completes` — a plain folder completes with history items unavailable
        - #manual_test — Real project with tools installed (non-automatable: depends on the tools on the machine) — measured rows and Run Info tool list look right

### Phase 5 · Add findings from clean-code-review and open-code-review as evidence *(optional sources enrich the evidence; both run on the project's files, never on commits; the run is the same without them)*

- [x] **BE-14** — Evidence ingestion `scoring/evidence.py`: read clean-code-review findings (finding-line format of [synthesizer.md](../../../skills/clean-code-review/synthesizer.md)) and `ocr scan` output (`--format json`, whole project by default), map to rubric item IDs (the rule-to-item map lives in the rubric data and each rubric-content task, BE-16–BE-20, extends it for its items), report a failed or absent source #backend-role
    - Interface Adapter · 8.0h
    - needs BE-1, BE-7 · completes C4, S9, S10, S11, S12
    - Tests
        - #unit_test — `test_parse_finding_line_to_evidence_record` — a finding line becomes a record with file, line and rule
        - #unit_test — `test_map_rule_to_rubric_item` — a source rule maps to the right item ID
        - #integration_test — `test_absent_source_run_info_shows_not_run` — with a source absent the run completes and Run Info shows it as "not run"
        - #integration_test — `test_failing_ocr_stub_visible_note_run_continues` — a failing `ocr` stub adds a note and the run completes
        - #integration_test — `test_fixture_findings_add_evidence_to_items` — fixture clean-code-review finding files and fixture `ocr scan` output add evidence to the mapped rows
- [x] **FE-4** — SKILL.md says how each optional source is run on the project's files (clean-code-review on all files, `ocr scan` on the project), and that a failed source only adds a note #frontend-role
    - Presentation · 2.0h
    - needs BE-14, FE-1 · completes S12
    - Tests
        - #unit_test — `test_skill_doc_optional_sources_never_stop_the_run` — the text says a failed or absent source adds a note and never stops the run
- [x] **T-5** — Optional evidence sources #tester-role
    - — · 3.0h
    - needs BE-14, FE-4 · completes S9, S10, S11, S12
    - Tests
        - #e2e_test — `test_with_and_without_sources_run_info_shows_ran_or_not_run` — fixture findings versus none through the pipeline
        - #manual_test — Real run with both skills installed (non-automatable: needs agents and a configured `ocr` provider) — findings appear as evidence and Run Info lists both sources

### Phase 6 · Keep the package list private unless I opt in *(dependency checks stay offline by default; an opt-in switch allows online lookups)*

- [x] **BE-15** — Dependency-audit adapter: offline checks by default, online lookups only behind the opt-in switch, online checks recorded in Run Info, a failed lookup falls back to judged with a note #backend-role
    - Interface Adapter · 6.0h
    - needs BE-11 · completes S36, S37
    - Tests
        - #unit_test — `test_default_run_requires_no_network` — the adapter reports no network need by default
        - #unit_test — `test_opt_in_records_online_check_in_run_info` — an online check is listed in Run Info
        - #integration_test — `test_default_run_makes_no_network_call` — with connections patched to fail, a default run still completes
        - #integration_test — `test_online_lookup_fails_falls_back_with_note` — a failing stub falls back to judged and adds a note
- [x] **FE-5** — SKILL.md documents the opt-in online switch and the offline default #frontend-role
    - Presentation · 1.0h
    - needs BE-15, FE-1 · completes S37
    - Tests
        - #unit_test — `test_skill_doc_names_online_switch_and_offline_default` — the text names the switch and states the default
- [x] **T-6** — Offline default and opt-in lookup #tester-role
    - — · 2.0h
    - needs BE-15, FE-5 · completes S36, S37
    - Tests
        - #e2e_test — `test_default_run_run_info_lists_no_online_checks` — a default pipeline run has no online checks and the lookup items are typed "judged (tool unavailable)"
        - #e2e_test — `test_opt_in_with_stub_run_info_lists_online_check` — stubbed online tool is listed
        - #manual_test — Live lookup (non-automatable: depends on a live network and an external service) — opt-in run reaches the lookup and Run Info lists it

### Phase 7 · Score all 12 core areas *(the rubric content for the core areas, with anchors and measured specs; the data flows through the existing prompts, aggregation and workbook with no code change)*

- [x] **BE-16** — Rubric content, code-quality areas: SOLID, Clean Code, architecture design, code structure, readability, antipatterns and code smells #backend-role
    - Entity · 12.0h
    - needs BE-1, BE-11 · completes C1
    - Tests
        - #unit_test — `test_code_areas_every_item_has_permanent_id_and_three_anchors` — IDs unique, 1/3/5 sentences present
        - #unit_test — `test_code_areas_measured_items_have_thresholds` — each measured item has a tool and thresholds
        - #integration_test — `test_code_areas_prompts_build_for_every_item` — judge prompts build for every new item
- [x] **BE-17** — Rubric content, design areas: database design, interface and API design, UI design, UX design, each with its applicability #backend-role
    - Entity · 10.0h
    - needs BE-8, BE-11 · completes C1
    - Tests
        - #unit_test — `test_design_areas_every_item_has_permanent_id_and_three_anchors` — IDs unique, anchors present
        - #unit_test — `test_design_areas_applicability_declared` — each item names the layer it applies to
        - #integration_test — `test_design_areas_not_applicable_for_library_fixture` — UI, database and API items are N/A for a library
- [x] **BE-18** — Rubric content, test areas: test coverage (measured, judged fallback) and test quality (do tests check behaviour and features) #backend-role
    - Entity · 6.0h
    - needs BE-12, BE-16 · completes S22, C1
    - Tests
        - #unit_test — `test_test_areas_every_item_has_permanent_id_and_three_anchors` — IDs unique, anchors present
        - #integration_test — `test_no_tests_project_test_items_never_not_applicable` — the test items still appear in totals
- [x] **T-7** — Core areas on fixtures #tester-role
    - — · 3.0h
    - needs BE-16, BE-17, BE-18 · completes S22
    - Tests
        - #e2e_test — `test_no_tests_fixture_test_items_stay_in_totals` — a project without tests keeps its test items in the scored rows, never N/A
        - #manual_test — Real run on a project without tests (non-automatable: LLM judgment) — the test items score 2 or lower with evidence of the absence

### Phase 8 · Score the 12 extra items, and switch them off when not wanted *(the extra items are scored and tagged "extra")*

- [x] **BE-19** — Rubric content, extras: security hygiene, dependency health, error handling and resilience, observability, performance and scalability, documentation and onboarding, build, continuous integration and delivery, and reproducibility #backend-role
    - Entity · 10.0h
    - needs BE-11, BE-15 · completes C1
    - Tests
        - #unit_test — `test_extras1to7_every_item_tagged_extra_with_anchors` — each item is tagged "extra" and has three anchors
        - #unit_test — `test_security_and_dependency_items_declare_lookup_needs` — the lookup parts are typed for the offline fallback
        - #integration_test — `test_extras1to7_prompts_build` — judge prompts build for the new items
- [x] **BE-20** — Rubric content, extras: change-history health, dead code and bloat, data privacy, agent navigability, AI slop score (typed judged, with measured signals as evidence) #backend-role
    - Entity · 8.0h
    - needs BE-9, BE-13 · completes C1
    - Tests
        - #unit_test — `test_extras8to12_every_item_tagged_extra_with_anchors` — each item is tagged "extra" and has three anchors
        - #unit_test — `test_ai_slop_item_typed_judged_with_measured_signals` — the AI slop item is judged and receives duplication, unresolvable-import and stub signals
        - #integration_test — `test_privacy_item_not_applicable_without_personal_data` — N/A end to end
- [x] **BE-21** — Run option that switches the extra items off: not scored, not counted in "scored X of Y" #backend-role
    - Use Case · 3.0h
    - needs BE-5, BE-19 · completes S21
    - Tests
        - #unit_test — `test_extras_off_excluded_from_totals` — extras do not count in totals
        - #integration_test — `test_extras_off_workbook_totals_exclude_extras` — a run with the option writes a workbook whose "scored X of Y" excludes the extras
- [x] **FE-6** — SKILL.md names the option that switches extras off #frontend-role
    - Presentation · 1.0h
    - needs BE-21, FE-1 · completes S21
    - Tests
        - #unit_test — `test_skill_doc_names_extras_option` — the usage block names the option and what it does
- [x] **T-8** — Full rubric in the workbook and extras off #tester-role
    - — · 3.0h
    - needs BE-16, BE-17, BE-18, BE-19, BE-20, BE-21, FE-6 · completes S21, S22, S24
    - Tests
        - #e2e_test — `test_rubric_sheet_lists_core_areas_and_extras_with_anchors` — twelve core areas and twelve extras with 1/3/5 anchors
        - #e2e_test — `test_extras_off_run_totals_exclude_extras` — pipeline run with the option
        - #manual_test — Real harness run with extras on and off (non-automatable: needs an agent) — the Summary counts match
        - #manual_test — Real run on a project without build or CI (non-automatable: LLM judgment) — the build, CI and delivery item scores 2 or lower with evidence of the absence

### Phase 9 · Trust the judged scores *(calibration fixtures show that two runs agree and that human-written code is not marked down; anchors that make two runs disagree are rewritten in the rubric)*

- [x] **BE-22** — Calibration fixtures: a catalogue of planted cases (human-written clean code, a project with no tests, a library) in the style of the [clean-code-review benchmark](../../../skills/clean-code-review/benchmark/README.md), and the agreed tolerance #backend-role
    - Frameworks & Drivers · 6.0h
    - needs BE-17, BE-18, BE-19, BE-20 · completes S30, S31
    - Tests
        - #unit_test — `test_calibration_catalogue_every_case_has_expected_band` — each case has a file, an item and an expected score band
        - #integration_test — `test_fixtures_run_through_pipeline_with_canned_judges` — the fixtures run end to end with canned judge output
- [x] **T-9** — Calibration runs #tester-role
    - — · 5.0h
    - needs BE-22 · completes S30, S31
    - Tests
        - #manual_test — Two independent real runs on the fixtures (non-automatable: LLM judgment) — judged items agree within the tolerance; baselines recorded in the fixture README
        - #manual_test — Human-written clean code (non-automatable: LLM judgment) — the AI slop item scores 4 or higher and does not re-score dead code or smells

### Phase 10 · Run it on every harness, with or without subagents *(the finished skill is found and runs everywhere)*

- [x] **FE-7** — SKILL.md: slices run one after another when the harness has no subagent tool #frontend-role
    - Presentation · 2.0h
    - needs FE-1 · completes S34
    - Tests
        - #unit_test — `test_skill_doc_serial_fallback_without_subagents` — the text says every slice is still judged, one after another
- [x] **BE-23** — Register the skill as repo-only in the "not in ~/.claude" note of [sync-manifest.txt](../../../sync-manifest.txt) #backend-role
    - Frameworks & Drivers · 1.0h
    - needs BE-7 · completes (documentation checklist: sync-manifest.txt)
    - Tests
        - #unit_test — `test_manifest_lists_skill_as_repo_only` — the note names `skills/quality-score/` and the body list does not
- [x] **T-10** — Install and run from a local checkout in each of the five harnesses, with and without a subagent tool, following the swap, back up and restore procedure in [CLAUDE.md](../../../CLAUDE.md) #tester-role
    - — · 6.0h
    - needs FE-7, BE-23, T-1, T-2, T-3, T-4, T-5, T-6, T-7, T-8, T-9 · completes S34, S35
    - Tests
        - #e2e_test — `test_entry_script_runs_from_each_harness_layout` — the entry script runs from each fixture home layout
        - #manual_test — Five harnesses (non-automatable: needs real harness installs and logins) — the skill is found and a run completes in each (claude, omp, opencode, codex and cursor-agent run. Codex 0.177.4 `codex exec` in a throwaway CODEX_HOME: the skill installed from the checkout with `codex plugin marketplace add <checkout>` + `codex plugin add codex-goodies@user538295` was found as `$quality-score` and completed on the library fixture, the workbook landed in the start folder and the project files were unchanged; a project-level `.agents/skills/quality-score` link was found too; `ocr` could not run in codex's workspace-write sandbox and the run showed its note. cursor-agent 2026.10.16 `-p --trust --force` with its default model Composer 2.5, library fixture copied to /tmp with a separate start folder: Cursor found the skill as a project-level `.cursor/skills/quality-score` symlink to the checkout (it read that SKILL.md and used its folder as `$BASE`), the run completed (plan, judge, validate, build), the workbook landed in the start folder and the project's 7 files kept their sha1; `--plugin-dir <checkout>` also loaded the skill and completed (that run used Claude Sonnet 5, because an earlier `--model` flag had persisted it into `~/.cursor/cli-config.json`; the setting was restored to Composer 2.5 afterwards; no other part of the real `~/.cursor` was changed except Cursor's own chat and transcript storage); `ocr` did not run and the run showed its note)
        - #manual_test — No subagent tool (non-automatable: needs a real harness run) — the run completes with slices judged one after another and judged scores within the S31 tolerance of a normal run (claude 0 of 68 items disagree, omp 1 of 68; codex with `-c agents.enabled=false`, which a tool-list probe showed removes `spawn_agent`, and a transcript of 0 collab calls against 2 slice judges in the normal run, on a two-slice project of 43 files: 0 of 68 items disagree, 47 equal and 6 one point apart; cursor-agent, default model Composer 2.5, on a two-slice project of 42 files: Cursor has no switch that removes its subagent tool (`Task` comes from the server's tool list and the hidden `--exclude-tools` flag does not remove it), so a project `.cursor/hooks.json` with a `preToolUse` hook that denies the tool `Task` was used: the tool stays listed, every spawn fails with "blocked by preToolUse hook", the transcripts show 2 denied Task calls in each no-subagent run and 2 completed Task subagents in each normal run. Result: the runs completed but the scores are NOT within the usual residual of the other harnesses. Normal runs a, a2 against no-subagent runs b, b2 disagree on 6, 7, 10 and 9 of 68 judged items at tolerance 1; the two normal runs disagree with each other on 10 of 68 and the two no-subagent runs on 1 of 68, so the gap is as large as Composer's own run-to-run noise but far above the 0 to 1 of 68 seen in claude, omp and codex. All four runs completed and wrote the workbook, but in both no-subagent runs Composer 2.5 read no more than 17 and 14 of the 42 files and wrote one script that listed every file as read, against the skill's rule that every file is read; `validate` cannot tell, because reads are self-reported. Extra data, Claude Sonnet 5: its no-subagent run read all 42 files and disagrees with its normal run on 5 of 68 items; a second Sonnet normal run was stopped)
- [x] **T-11** — `/aaa` review of the finished skill #tester-role
    - — · 2.0h
    - needs T-10 · completes S32
    - Tests
        - #manual_test — `/aaa` review (non-automatable: an agent review) — rated "Potentially AAA" or "Already near AAA" with no blocker finding (accepted at "Strong" with no blocker at the user's explicit decision: six rounds all rated "Strong"; every defect confirmed in code was fixed)

### Phase 11 · Close-out

- [x] **T-12** — Project close-out & acceptance fact-check #tester-role
    - — · 6.0h
    - needs all prior tasks · completes (acceptance gate)
    - Tests
    - Duties
        - Update all documentation per [code-quality-scoring-team-plan.md](./code-quality-scoring-team-plan.md)'s "Documentation update" section — the README skill bullet, the handout pages and index entries in English and Hungarian, [sync-manifest.txt](../../../sync-manifest.txt), and the other listed files.
        - Fix all build / compiler warnings, if any.
        - Run the full test suite; fix every failing test, including any unrelated to this feature.
        - Validate every Acceptance criterion one-by-one (from the plan) with a fact check — no assumptions; confirm each is genuinely done.

**Critical path (77 h):** K1 → BE-1 → BE-4 → BE-5 → BE-6 → BE-7 → BE-11 → BE-16 → BE-18 → BE-22 → T-9 → T-10 → T-11 → T-12.

---

## Build-time checks (no user decision needed)

Surfaced by the grounding agents; each is resolved inside the named task, nothing blocks starting.

- BE-6: the original [build_xlsx.py](../../../skills/clean-code-review/measurement/build_xlsx.py) mentions `fullCalcOnLoad` only in its docstring and never sets it; the new writer sets it in code.
- BE-13: on this machine only `cloc` and `npm` are installed (no radon, lizard, jscpd, madge, pip-audit or osv-scanner), so many measured items fall back to "judged (tool unavailable)" here; the adapters must degrade that way.
- BE-14: `ocr scan` (not `ocr review`) is the file-based command: it scans entire files, whole repo by default, with `--path`, `--format json|sarif`; its output shape and the provider check are verified when the adapter is built. An earlier note that `ocr` reviews only git changes was wrong: that holds for `ocr review` only.
- T-10: a harness without a subagent tool is simulated by telling the agent to judge the slices inline, as the `estimate` skill already allows.
- BE-1: the 85% bar is measured with the installed `coverage` command (an earlier note saying it was missing was wrong); T-12 fact-checks it.
