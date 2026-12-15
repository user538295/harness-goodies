# Feature Brief: Code Quality Scoring Skill

**Story Points:** 13 — estimated 2026-12-15 with /estimate

## Problem

There is no repeatable, comparable way to say how good a project or codebase is: reviews are ad-hoc, scores are opinions, and two reviews of the same code disagree.

## Goal

One command audits any project and produces an xlsx workbook that scores it 1–5 on every quality criterion. Each score has a one-sentence anchor for the values 1, 3 and 5, and evidence. Two workbooks (different projects, or the same project over time) can be compared later. The skill itself is built to AAA quality: it passes an `/aaa` review.

## Users & Context

Developers, tech leads and reviewers who want an objective quality baseline for a project, in any language or stack. They run the skill on a local checkout, usually unattended, and read the result in Excel, Numbers or similar.

## Core Flow

1. The user runs the skill with a project path (default: the current folder).
2. The skill detects the project (languages, layers present: UI, database, API, tests) and shows a warning with the size estimate. Large repos are never blocked.
3. It runs the measured items with available tools (coverage report if one exists, complexity, duplication, dependency cycles, dependency audit, git history) and feeds in `clean-code-review` and `open-code-review` findings when those are installed.
4. It reads the whole codebase, split across parallel agents, to score the judged items. Each judged score must cite `file:line` evidence.
5. Items that do not apply (for example UI items in a library) are marked N/A and excluded from the totals.
6. It writes `quality-score-<project>-<date>.xlsx` in the current folder, even when that folder is inside the project, and prints the path and the overall score.
7. The project's own files are never modified; the workbook is the only file added, and the closing message says where it went.

## In Scope

- 12 core areas, each with scored items: SOLID, Clean Code, architecture design, database design, interface and API design, UI design, UX design, code structure, test coverage, test quality (do tests check behavior and features, or only implementation), readability, antipatterns and code smells.
- 12 extra items (below), tagged "extra" so they can be switched off.
- Every item: stable ID, a 1–5 scale, one clear sentence each for the values 1, 3 and 5 (2 and 4 sit between them), type "measured" or "judged", and a 5 that describes best-in-class rather than merely good.
- Workbook sheets: Summary (per-area averages, overall score, "scored X of Y items"), Scores (one row per item: ID, area, type, score, the anchor sentence that matched, evidence, rationale), Rubric (all items and anchors), Run Info (date, project, commit, rubric version, tools that ran, files read).
- Overall score is the average of the per-area averages, equal weight per area.
- Rubric stored as a single data file that is the source of truth for the skill and the workbook.
- Optional evidence from `clean-code-review` and `open-code-review`. The skill works without them.
- Measured item with no available tool: falls back to judged, labelled "judged (tool unavailable)", with evidence required.
- Coverage: read an existing coverage report only. If none exists, the item falls back to judged.

### The 12 extra items (approved)

1. Security hygiene: secrets in code, input validation, authorization checks, known-vulnerable dependencies.
2. Dependency health: outdated or unmaintained packages, licence compatibility, dependency count.
3. Error handling and resilience: failure paths, timeouts, retries, graceful degradation.
4. Observability: structured logs, metrics, tracing, error reporting.
5. Performance and scalability: hot paths, N+1 queries, algorithmic complexity, resource use.
6. Documentation and onboarding: README, time for a newcomer to run it, ADRs, API docs.
7. Build, CI/CD and reproducibility: one-command build, lockfiles, pipeline quality gates.
8. Change-history health: churn hotspots, bus factor, commit size and hygiene (from git).
9. Dead code and bloat: unused code, unused dependencies, speculative features (YAGNI).
10. Data privacy: personal data handling, retention and deletion, logging of personal data, consent and GDPR basics (N/A when the project handles no personal data).
11. Agent navigability: can a new developer or an AI agent find things and change them safely (`AGENTS.md` or equivalent, naming, clear entry points, small and discoverable modules).
12. AI slop score: signs of low-quality generated code, such as comments that restate the code, needless abstraction layers, hallucinated imports or APIs, near-identical copied blocks, placeholder stubs, generic names and inconsistent style. Measured signals (duplication, unresolvable imports, stub markers) plus judged review. It does not re-score dead code (item 9) or classic smells; it covers only generation-specific patterns.

## Out of Scope

- Comparing two workbooks: the workbook is built to be comparable, but no compare feature ships now.
- Weighted area scores: weights are arguable and would make projects less comparable; revisit once real score data exists.
- An `/aaa` verdict in the output: the skill itself is held to AAA quality, but the workbook carries no AAA classification.
- Running the project's own code or tests: side effects (databases, network) and unattended runs do not mix.
- A standalone CLI or CI program: the skill comes first, the rubric file lets a CLI follow later.
- Accessibility and localization items: dropped by the user from the extra items; may return later.
- Editing or fixing the audited project: this is a measurement tool.

## Key Decisions

- Hybrid scoring (measured plus judged with mandatory evidence): pure AI judgment drifts between runs and cannot be compared.
- Rubric data file plus a skill, not a bare workbook or a CLI: usable now and extendable later.
- N/A items are excluded from totals: a good library must not lose points for having no UI. The sheet shows "scored X of Y".
- Equal weight per area: no area wins by having more items.
- Judged items read everything: no sampling. The work is split across parallel agents so large repos stay feasible.
- Large repos run without asking, with a visible size and cost warning: unattended runs matter more than a confirmation step.
- `clean-code-review` and `open-code-review` are optional: `ocr` needs a configured LLM provider and would break fresh machines. Both are run on the project's files, never on commits: `clean-code-review` accepts explicit file paths, and `ocr scan` scans entire files (the whole repo by default).
- Never run project code: coverage comes from an existing report or falls back to judged.
- Live formulas written with the `openpyxl` library: totals update when a score is edited; the cost is one library to install, and a missing library stops the run with one clear line.
- Workbook always goes to the current folder, even inside the audited project: predictable and easy to find; "never modified" covers the project's own files.
- Dependency audit offline by default, online lookups only with an opt-in switch: a private project's package list never leaves the machine unasked.
- Name `/quality-score`; lives in `harness-goodies/skills/quality-score/`; repo-only like estimate.
- Permanent item IDs, a fixed sheet layout and a rubric version in the run info: required for later comparison.

## Edge Cases & Constraints

- Library, CLI or script without UI, database or API: those items are N/A. The same holds for data privacy when no personal data is handled.
- Monorepo or multi-language project: scored as one project; the Run Info sheet lists the languages and layers detected.
- Missing tests or tooling: itself a low score, never a hidden gap.
- Very large repo: warning with size and cost estimate, then the full run continues.
- A judged score without `file:line` evidence is rejected and re-scored.
- Workbooks from different rubric versions: the Run Info sheet shows the version, so a later compare can use only the shared item IDs.
- Excel formulas: viewers that don't recalculate (Preview, Quick Look) must still show values. `clean-code-review/measurement/build_xlsx.py` solves this by caching formula results.

## Open Questions

- Item count per area and the exact ID scheme (about 5 items per area is the starting guess).
- Rubric file format (YAML or JSON) and the rule for bumping its version.
- Measurement tools per language, and the thresholds that map tool numbers to 1–5.
- Spreadsheet library and whether to reuse the `build_xlsx.py` approach.
- How judged items are split across agents, and how disagreement or missing evidence is resolved.
- Warning thresholds for the size and cost estimate.
- Mapping of `clean-code-review` groups and `ocr` categories to rubric items.
- Exact definition and calibration of the AI slop score: which signals are reliable, how to avoid false positives on human-written code, and where it stops and the antipatterns area starts.
- How the skill checks that an item's 1/3/5 sentences are unambiguous (calibration on a few known projects).

## Future Iterations

- Compare two workbooks and show deltas and trends.
- Weighted area scores per project type.
- Opt-in test run to produce coverage.
- Standalone CLI or CI gate built on the rubric file.
- Extra items: accessibility and localization, operational readiness (deploy, rollback, backups), domain-language fidelity, test flakiness and speed.
- Optional `/aaa` upgrade options per area.

## Recommendation

Build it now: a shared rubric and evidence-backed scores are the base for everything you want to do later. The hardest part is writing 1/3/5 sentences that two different reviewers would apply the same way, so calibrate them on a few real projects before trusting the totals. Do not compromise on mandatory evidence per score and permanent item IDs.

---

## References

- **Team plan:** [code-quality-scoring-team-plan.md](./code-quality-scoring-team-plan.md)
