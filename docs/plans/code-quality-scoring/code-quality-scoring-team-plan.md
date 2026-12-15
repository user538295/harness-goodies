---
id: CQS
feature: Code Quality Scoring Skill
brief: code-quality-scoring-brief.md
purpose: Audit any local project with one command and get an xlsx workbook that scores it 1–5 on every quality criterion, with evidence, so projects and runs can be compared later.
audience: Developers, tech leads and reviewers who want an objective quality baseline for a project in any language or stack, run unattended on a local checkout.
status: planned      # draft (open questions remain) → planned → in-progress → done
roles: [frontend, backend, tester]
architecture: Clean Architecture
---

# CQS · Code Quality Scoring Skill — Team Plan

**Story Points:** 20 — estimated 2026-12-15 with /estimate

**How to read this file**

- **Architecture approach:** Clean Architecture — the default; no override skill was requested. **Layers:** Presentation · Use Cases · Interface Adapters · Entities · Frameworks & Drivers. This feature is a **skill** (agent workflow + scripts + a rubric data file), not an app: single-tier, local, no UI framework, no database, no HTTP API. The layers are mapped to their closest skill equivalents (see the Layer map).
- The **Frontend, Backend, and Tester** sections are the **depth view** — each role's scope, grouped by layer. Frontend is reduced to the skill's user-facing surface (instructions and console output); the workbook itself is built by Backend.
- **Contracts** are logical: **TypeSpec** is available, so each seam is a linked core-construct `.tsp` file (compiled clean with `tsp compile <file> --no-emit`). All seams are internal; there is **no HTTP/API seam, so no OpenAPI** is emitted.
- **Role tags** (`#frontend-role`, `#backend-role`, `#tester-role`) mark each role-owned section.
- IDs (`S#` scenarios, `C#` contracts, `Q#` questions) are the traceability thread.
- **Tasks** are not in this file — task breakdown is a separate downstream step that consumes this plan.
- **Rule:** change a contract only by team agreement.
- **Target project:** all linked files live in this repo, the skill-authoring repo `harness-goodies` (the plan files sit in `docs/plans/code-quality-scoring/`). Planned, not-yet-created files appear as code spans, not links.

---

## Background

There is no repeatable, comparable way to say how good a codebase is: reviews are ad hoc, scores are opinions, and two reviews of the same code disagree. The repo already has a review skill ([clean-code-review](../../../skills/clean-code-review/SKILL.md), 132 checks) and a one-off measurement script that builds a workbook ([build_xlsx.py](../../../skills/clean-code-review/measurement/build_xlsx.py)), but nothing that scores a whole project on a fixed scale.

---

## Goal

After this feature ships: one command (`/quality-score`) audits a project and writes `quality-score-<project>-<date>.xlsx` that scores it 1–5 on 12 core areas plus 12 switchable extra items. Every score has a one-sentence anchor for 1, 3 and 5, plus evidence. Two workbooks (different projects, or the same project over time) share permanent item IDs and a rubric version, so they can be compared later. The skill itself passes an `/aaa` review ([aaa skill](../../../skills/aaa/SKILL.md)).

---

## Scope

### In Scope

- 12 core areas with scored items: SOLID, Clean Code, architecture design, database design, interface and API design, UI design, UX design, code structure, test coverage, test quality, readability, antipatterns and code smells.
- 12 extra items tagged "extra" so they can be switched off: security hygiene, dependency health, error handling and resilience, observability, performance and scalability, documentation and onboarding, build, continuous integration and delivery, and reproducibility, change-history health, dead code and bloat, data privacy, agent navigability, AI slop score.
- Every item: stable ID, 1–5 scale, one sentence each for 1, 3 and 5 (2 and 4 sit between), type measured or judged, and a 5 that describes best-in-class.
- Hybrid scoring: measured items from available tools; judged items from a whole-codebase read split across parallel agents, each score citing `file:line` evidence.
- Items that do not apply are N/A and excluded from totals ("scored X of Y").
- Overall score = average of the per-area averages, equal weight per area.
- Rubric stored as a single data file that is the source of truth for the skill and the workbook.
- Workbook sheets: Summary, Scores, Rubric, Run Info (fixed layout).
- Optional evidence from clean-code-review and open-code-review, both run on the project's files (never on commits); the skill works without them.
- Measured item with no tool falls back to judged, labelled "judged (tool unavailable)". Coverage is read from an existing report only; with none, it falls back to judged.
- Project detection (languages, layers) with a non-blocking size and cost warning.
- Workbook totals and averages are live formulas, written with the `openpyxl` library; the library must be installed, and a missing one stops the run with one clear line.
- The dependency audit makes no network call by default; an opt-in switch allows online lookups, and Run Info lists any check that went online.
- The skill is `/quality-score`, lives in `harness-goodies/skills/quality-score/` and is repo-only (not synced from `~/.claude`), like estimate.

### Out of Scope

- Comparing two workbooks (built to be comparable; no compare feature now).
- Weighted area scores.
- An `/aaa` verdict in the output workbook.
- Running the project's own code or tests.
- A standalone CLI or CI program (the rubric file lets one follow later).
- Accessibility and localization items.
- Editing or fixing the audited project.

---

## Acceptance criteria

- One run on a local project path (default: current folder) writes `quality-score-<project>-<date>.xlsx` in the current folder, even when that folder is inside the audited project, and prints its path and the overall score. If that file name already exists, a time suffix is added so no earlier workbook is overwritten.
- The workbook has Summary, Scores, Rubric and Run Info sheets in a fixed layout; Scores has one row per item (ID, area, type, score, matched anchor sentence, evidence, rationale).
- The rubric has 12 core areas and 12 extra items; every item has a permanent ID, 1/3/5 anchors and a type; extras are tagged "extra".
- Every judged score cites `file:line` evidence; a judged score without valid evidence is rejected and re-scored.
- N/A items are excluded from totals; Summary shows "scored X of Y"; overall = mean of area averages, equal weight per area.
- A measured item with no tool becomes "judged (tool unavailable)" with evidence; coverage never comes from running tests.
- A large repo shows a size and cost warning and the run continues without asking.
- The whole codebase is read; no sampling; work is split across parallel agents.
- Optional sources (clean-code-review, open-code-review) add evidence when present; the run works identically without them.
- Totals and averages are live formulas: editing a score in Excel or Numbers updates them. Every formula cell, text results such as "scored X of Y" included, also carries a cached value for viewers that do not recalculate (Preview, Quick Look).
- The dependency audit makes no network call by default; with the opt-in switch it may, and Run Info lists the checks that went online.
- Run Info records date, project, commit, rubric version, tools that ran, files read, languages and layers.
- The audited project's own files are never modified; the workbook is the only file a run adds, and the closing message says where it went.
- The skill passes an `/aaa` review.
- Scripts ship with tests at the repo's 85%+ coverage bar and zero warnings ([AGENTS.md](../../../AGENTS.md) coding standards).

---

## What does NOT change

- The audited project's own files: never edited (the workbook is the single file added).
- [clean-code-review](../../../skills/clean-code-review/SKILL.md) and its finding-line format: read as an evidence source only.
- [estimate](../../../skills/estimate/SKILL.md): style precedent only; no code dependency.
- [build_xlsx.py](../../../skills/clean-code-review/measurement/build_xlsx.py) stays as it is; the new writer takes its cached-value approach by extraction and extends it to text results.
- The rubric version and item IDs of any workbook already written.

---

## Known limitations / accepted trade-offs

- Judged scores depend on how consistently two reviewers apply the 1/3/5 sentences; calibration on a few real projects is required before trusting totals.
- Users must install `openpyxl`; the skill stops with one clear line when it is missing.
- Offline by default: items that need an online lookup (known-vulnerable packages under security hygiene, outdated or unmaintained packages under dependency health) are judged unless the online switch is used.
- No compare feature, no weights, no `/aaa` verdict in the workbook; all deliberately deferred.
- Large repos run without confirmation; cost is warned about, not capped.
- Missing tests or tooling lowers the score; it is never a hidden gap.
- Workbooks from different rubric versions can be compared only on the shared item IDs.

---

## Approach & architecture

The skill is structured as **Clean Architecture** in skill terms: the instructions the agent follows are Presentation; orchestration rules (judge, validate, aggregate) are Use Cases; detectors, tool adapters and the workbook writer are Interface Adapters; the rubric data and scoring rules are Entities; the filesystem, git, openpyxl and external tools are Frameworks & Drivers. Dependencies point inward, so scoring math never touches a tool or a file format.

### Architecture

```mermaid
flowchart TD
  classDef newNode fill:#a8d5a2;
  classDef modNode fill:#f9e4a1;
  classDef rmNode fill:#f4a4a4;

  SKILL["skill instructions *(new)*"]
  DET["project detector *(new)*"]
  RUN["run-info and size warning *(new)*"]
  AGG["scoring and aggregation *(new)*"]
  LOAD["rubric loader and validator *(new)*"]
  RUB["rubric data file *(new)*"]
  THR["measured-to-score thresholds *(new)*"]
  MEAS["measuring-tool adapters *(new)*"]
  ING["evidence ingestion *(new)*"]
  JUDGE["judge agent prompts *(new)*"]
  VAL["evidence validator *(new)*"]
  XW["xlsx writer *(new)*"]
  TESTS["skill tests *(new)*"]
  SYNC["sync-manifest.txt repo-only note *(mod)*"]

  SKILL --> DET
  SKILL --> JUDGE
  SKILL --> AGG
  SKILL --> MEAS
  SKILL --> ING
  SKILL --> VAL
  SKILL --> XW
  DET --> RUN
  LOAD --> AGG
  LOAD --> RUB
  AGG --> THR
  MEAS --> LOAD
  ING --> RUB
  JUDGE --> RUB
  JUDGE --> VAL
  VAL --> AGG
  MEAS --> AGG
  ING --> AGG
  XW --> AGG
  XW --> RUB
  XW --> RUN
  SYNC --> SKILL

  class SKILL newNode;
  class DET newNode;
  class RUN newNode;
  class AGG newNode;
  class LOAD newNode;
  class RUB newNode;
  class THR newNode;
  class MEAS newNode;
  class ING newNode;
  class JUDGE newNode;
  class VAL newNode;
  class XW newNode;
  class TESTS newNode;
  class SYNC modNode;
```

_Scope limited to changed nodes only: 1-hop expansion exceeded the node limit. Arrows show dependencies: adapters (rubric loader, measuring-tool adapters, evidence ingestion) implement ports owned by scoring and aggregation, so they point at it, never the reverse._ (Unchanged neighbours not drawn: [collect.sh](../../../skills/clean-code-review/scripts/collect.sh) used by evidence ingestion, [build_xlsx.py](../../../skills/clean-code-review/measurement/build_xlsx.py) as the extraction source for the writer, and openpyxl under the writer.)

| Component | Change | Why |
|-----------|--------|-----|
| skill instructions | new | The skill's entry: usage, steps, printed output; the only user-facing text |
| project detector | new | Finds languages, layers (UI, database, API, tests, personal data) and size; drives N/A (never for test items) and the warning |
| run-info and size warning | new | Holds the size and cost warning and the Run Info facts |
| scoring and aggregation | new | Merges measured and judged scores, applies N/A exclusion, area averages, overall, "scored X of Y" |
| rubric loader and validator | new | Loads the single rubric file and rejects duplicate IDs or missing anchors |
| rubric data file | new | The source of truth: items, IDs, anchors, applicability, measured specs, version |
| measured-to-score thresholds | new | Maps a tool number to 1–5; lives in the rubric data, not in code |
| measuring-tool adapters | new | One per tool (coverage report, complexity, duplication, cycles, dependency audit, git); unavailable means fall back to judged |
| evidence ingestion | new | Normalizes clean-code-review and open-code-review findings to rubric IDs; absence is normal |
| judge agent prompts | new | Per-slice prompts for the parallel whole-codebase read; fed from the rubric |
| evidence validator | new | Rejects a judged score without a real `file:line`, triggering re-score |
| xlsx writer | new | Writes the four fixed sheets with cached formula values |
| skill tests | new | Unit, integration and fixture tests for the scripts |
| sync-manifest.txt | modified | Adds the new skill to the repo-only note (it is not synced from `~/.claude`, like estimate) |

**Layer map (and role mapping)**

| Layer | Role | Components |
|-------|------|-----------|
| Presentation | **Frontend** | skill instructions, console warning, final path and score line |
| Use Cases | Backend | judge agent prompts, evidence validator, scoring and aggregation, run-info and size warning |
| Interface Adapters | Backend | project detector, measuring-tool adapters, evidence ingestion, rubric loader and validator, xlsx writer |
| Entities | Backend | rubric data file, measured-to-score thresholds, score and area rules |
| Frameworks & Drivers | Backend | openpyxl (required; a missing library is reported), git, external tools, filesystem, skill tests, [sync-manifest.txt](../../../sync-manifest.txt) |

Single-tier local: no client/server boundary, so there is no client↔server API contract. Roles split by layer only.

**What changes**

- A new skill directory `skills/quality-score/` is added to `harness-goodies` (command `/quality-score`, repo-only) with instructions, scripts, one rubric data file and tests.
- The rubric file feeds three consumers: the judge prompts, the aggregation and the workbook's Rubric sheet; nothing is duplicated by hand.
- Optional evidence from [clean-code-review](../../../skills/clean-code-review/SKILL.md) and open-code-review is mapped to rubric item IDs.
- The workbook writer reuses the cached-values approach of [build_xlsx.py](../../../skills/clean-code-review/measurement/build_xlsx.py) (extract, not edit).
- The skill is recorded as repo-only in [sync-manifest.txt](../../../sync-manifest.txt).

**Key decisions (from the brief, fixed for v1)**

- Hybrid scoring (measured plus judged with mandatory evidence): pure AI judgment drifts and cannot be compared.
- Rubric data file plus a skill: usable now, extendable to a CLI later.
- N/A items are excluded from totals; the sheet shows "scored X of Y".
- Equal weight per area.
- Judged items read everything, no sampling; work split across parallel agents.
- Large repos run without asking, with a visible size and cost warning.
- clean-code-review and open-code-review are optional; both run on the project's files (clean-code-review on explicit file paths, `ocr scan` on entire files), never on commits.
- Never run project code; coverage from an existing report or judged fallback.
- Permanent item IDs, fixed sheet layout and a rubric version in Run Info.
- Live formulas with `openpyxl`: totals update when a score is edited; the cost is one library to install.
- The workbook always goes to the current folder, even inside the audited project; the project's own files are never touched, and the closing message says where the file went.
- Offline dependency audit by default; online lookups only with an opt-in switch.
- Name `/quality-score`; home `harness-goodies/skills/quality-score/`; repo-only.

### Actors & Use Cases

```mermaid
flowchart LR
  classDef newNode fill:#a8d5a2;
  classDef modNode fill:#f9e4a1;
  classDef rmNode fill:#f4a4a4;

  DEV["Developer or reviewer"]
  JA["Parallel judging agents"]
  CCR["clean-code-review"]
  OCR["open-code-review"]
  TOOLS["Measuring tools and reports"]
  VIEW["Excel or Numbers viewer"]

  UC1(["Run skill on a project path *(new)*"])
  UC2(["Detect project and show size warning *(new)*"])
  UC3(["Run measured items, with fallback *(new)*"])
  UC4(["Ingest optional evidence *(new)*"])
  UC5(["Judge items with file:line evidence *(new)*"])
  UC6(["Mark N/A items, exclude from totals *(new)*"])
  UC7(["Write workbook and print overall score *(new)*"])
  UC8(["Switch off extra items *(new)*"])
  UC9(["Read workbook *(new)*"])

  DEV --> UC1
  DEV --> UC2
  DEV --> UC8
  DEV --> UC9
  TOOLS --> UC3
  CCR --> UC4
  OCR --> UC4
  JA --> UC5
  JA --> UC6
  VIEW --> UC9
  UC1 --> UC7

  class UC1 newNode;
  class UC2 newNode;
  class UC3 newNode;
  class UC4 newNode;
  class UC5 newNode;
  class UC6 newNode;
  class UC7 newNode;
  class UC8 newNode;
  class UC9 newNode;
```

_Compare two workbooks is a future use case and is not drawn (out of scope). Reject-and-re-score sits inside "Judge items"; the fallback to judged sits inside "Run measured items"._

### Flows

#### User Flow

```mermaid
flowchart TD
  classDef newNode fill:#a8d5a2;

  A["Run skill with project path *(new)*"]
  B["Detect languages, layers, size; print warning if large *(new)*"]
  C["Run measured items with available tools *(new)*"]
  D["Add clean-code-review and open-code-review findings if installed *(new)*"]
  E["Parallel agents read whole codebase and judge items *(new)*"]
  F{"Every judged score has file:line?"}
  G["Mark non-applicable items N/A *(new)*"]
  H["Write quality-score workbook *(new)*"]
  I["Print path and overall score *(new)*"]

  A --> B
  B --> C
  C --> D
  D --> E
  E --> F
  F -- "no: re-score" --> E
  F -- "still no after re-scoring: mark unscored" --> G
  F -- yes --> G
  G --> H
  H --> I

  class A newNode;
  class B newNode;
  class C newNode;
  class D newNode;
  class E newNode;
  class G newNode;
  class H newNode;
  class I newNode;
```

#### Data Flow

```mermaid
flowchart LR
  classDef newNode fill:#a8d5a2;

  AP["Audited project (read-only)"]
  TOOLS["Measuring tools and coverage reports"]
  EXT["clean-code-review and open-code-review findings"]
  DET["project detector *(new)*"]
  MEAS["measuring-tool adapters *(new)*"]
  ING["evidence ingestion *(new)*"]
  JUDGE["judge agents *(new)*"]
  VAL["evidence validator *(new)*"]
  AGG["scoring and aggregation *(new)*"]
  RUB["rubric data file *(new)*"]
  XW["xlsx writer *(new)*"]
  OUT["quality-score workbook in current folder"]

  AP -- "files, git history" --> DET
  DET -- "project profile" --> AGG
  TOOLS -- "numbers, reports" --> MEAS
  MEAS -- "measurements" --> AGG
  EXT -- "findings" --> ING
  ING -- "evidence records" --> AGG
  AP -- "file slices" --> JUDGE
  RUB -- "items and anchors" --> JUDGE
  JUDGE -- "scores with file:line" --> VAL
  VAL -- "accepted scores" --> AGG
  RUB -- "items, thresholds" --> AGG
  AGG -- "scored rows and summary" --> XW
  RUB -- "rubric sheet" --> XW
  XW -- "xlsx with cached values" --> OUT

  class DET newNode;
  class MEAS newNode;
  class ING newNode;
  class JUDGE newNode;
  class VAL newNode;
  class AGG newNode;
  class RUB newNode;
  class XW newNode;
```

#### Sequence

```mermaid
sequenceDiagram
  participant DEV as Developer
  participant SK as Skill instructions
  participant DET as Project detector
  participant MEAS as Measuring adapters and evidence ingestion
  participant JA as Judging agents
  participant VAL as Evidence validator
  participant AGG as Aggregation
  participant XW as xlsx writer

  DEV->>SK: run with project path
  SK->>DET: detect project
  DET-->>SK: project profile
  SK->>SK: size and cost warning from the profile
  SK->>MEAS: measure and ingest evidence
  MEAS-->>SK: measurements and evidence records
  SK->>JA: judge item slices in parallel
  JA-->>SK: scores with file:line evidence
  SK->>VAL: validate evidence
  VAL-->>SK: accepted, or rejected items to re-score
  SK->>AGG: aggregate scores
  AGG-->>SK: rows, area averages, overall
  SK->>XW: write workbook
  XW-->>DEV: path and overall score
```

### Prior decisions

The repo has no ADR directory ([CLAUDE.md](../../../CLAUDE.md) says "there are no ADRs"); these binding conventions from [AGENTS.md](../../../AGENTS.md), [CLAUDE.md](../../../CLAUDE.md) and [release-guide.md](../../../release-guide.md) act as decisions.

| Decision | Rationale | Constraint |
|---|---|---|
| Clean Architecture, dependencies point inward, constructor injection | House coding standard | Rubric loader, measurement and writer keep inward dependencies; I/O (openpyxl, git, tools) sits at the edge, injected |
| TDD, 85%+ coverage, fix failing tests found | Repo quality bar | Rubric loader, scoring math, N/A exclusion and workbook writer ship with tests at 85%+ |
| Warning-free code, no magic numbers | Zero tech debt | Score scale, size and cost thresholds and tool thresholds are named constants or rubric data |
| YAGNI, surgical changes | Avoid speculative features | No compare feature, weights or CLI; no unused configurability |
| Never use built-in question tools; decisions go through the `options` skill | Uniform decision UX across harnesses | The skill instructions must not tell the agent to ask questions; the size warning is print-only |
| Never use `rm`; use trash | Safe deletion | Scripts and docs do not delete with `rm`; the audited project is never touched |
| Replies stay under 24 lines of 250 characters | Concise communication | Printed output is terse: path and overall score, plus warnings |
| New skill directories are listed in [sync-manifest.txt](../../../sync-manifest.txt), unless repo-only | The manifest is the single source for synced paths | Decided repo-only: add the skill to the repo-only header note, as for estimate |
| One skill tree ships to five install paths; a new skill is a MINOR bump | One tree serves all harnesses | The skill lives under `skills/<name>/`, works in all five harnesses, needs no files outside its directory |
| Python standard library only, Python 3.14+ (stated for session-log; estimate requires 3.14+) | No install step for users | Decided: this skill requires openpyxl (live formulas); the policy text is scoped to session-log; a missing library is reported in one line |
| Locator and path-dependent code are covered by fixture tests | Local cache paths differ from GitHub installs | Finding sibling skills (clean-code-review, open-code-review) reuses the fixture-tested locator pattern; optional dependencies degrade gracefully |
| E2E runs real harnesses from the local checkout with config backup and restore | No API keys; user's real home | Tester e2e follows the swap, back up and restore procedure in [CLAUDE.md](../../../CLAUDE.md) |

### Contradictions

**Code vs. docs**

| Contradiction | Code says | Doc says | Owner |
|---|---|---|---|
| Python policy | [build_xlsx.py](../../../skills/clean-code-review/measurement/build_xlsx.py) imports third-party openpyxl (documented as a prerequisite in [README.md](../../../skills/clean-code-review/measurement/README.md)); nothing declares it | [CLAUDE.md](../../../CLAUDE.md) states a standard-library Python 3.14+ rule (scoped to session-log); [package.json](../../../package.json) lists only `yaml` | decided |

_Resolved:_ openpyxl is a required dependency of this skill (live formulas). The policy text is scoped to one skill, so it does not forbid this; the skill reports a missing library in one line.

**Brief vs. reality**

| Contradiction | Brief assumes | Reality | Owner |
|---|---|---|---|
| Reusing the cached-values solution | [build_xlsx.py](../../../skills/clean-code-review/measurement/build_xlsx.py) "solves" cached formula values | It is a project-specific script (hard-wired paths and project list), not importable, caches numbers only (not text results like "scored 40 of 52"), depends on openpyxl's exact XML, and has no tests; reuse means extraction | build-time |
| open-code-review is a skill to read evidence from | `open-code-review` is an optional evidence source | It is not in this repo's skills folder; only the external `ocr` command exists. `ocr scan` scans entire files (whole repo by default, `--path` to limit, `--format json` or `sarif`), so it fits | build-time (output shape and provider check are verified when the adapter is built) |
| clean-code-review findings are ingestible | Findings can feed rubric items | Output is plain text lines and a rendered report; no machine-readable file; it accepts explicit whole files and has caps ([collect.sh](../../../skills/clean-code-review/scripts/collect.sh) HIT_CAP, large-diff notice) | build-time |
| Output in the current folder vs project never modified | Both hold | When the current folder is the audited project, the workbook is a new file in it | decided: current folder always; "never modified" means the project's own files, and the closing message names the added file |

_Action:_ the build-time rows are checked while the adapters are written; the decided row is reflected in the acceptance criteria and S27.

---

## Contracts / seams

Boundaries where roles must agree. **Logical, not code.** **TypeSpec 1.17.0 is used** (core constructs only; each file validated with `tsp compile <file> --no-emit`). All seams are internal; there is no HTTP/API seam, so **no OpenAPI** is produced. Changing one requires team agreement.

**C1 — Rubric data file**  _(Entities ↔ Use Cases and Interface Adapters)_
One file holds a version and every item: permanent ID, area, measured or judged, extra flag, which layer it applies to (always, UI, database, API, personal data; test items are never N/A, a missing test layer scores low), the 1/3/5 sentences, and for measured items the tool and the threshold map. The loader rejects duplicate IDs, missing anchors, a measured item without a spec and unknown areas. The AI slop item is typed judged, with measured signals (duplication, unresolvable imports, stub markers) given to the judge as evidence. Consumers: judge prompts, aggregation, workbook Rubric sheet, Run Info version. See [code-quality-scoring-rubric-contract.tsp](./code-quality-scoring-rubric-contract.tsp).

**C2 — Project profile**  _(Interface Adapters ↔ Use Cases)_
The detector hands over name, commit (absent outside git), languages, layers present, personal-data flag and size (files, lines, estimated tokens). It drives N/A resolution, the non-blocking warning and Run Info. See [code-quality-scoring-project-profile-contract.tsp](./code-quality-scoring-project-profile-contract.tsp).

**C3 — Measuring-tool adapter**  _(Interface Adapters ↔ Use Cases)_
Each adapter says whether its tool is available and returns a measurement per item: raw value, tool, version, optional evidence, status ok or unavailable. It never executes project code. An adapter that needs the network runs only on the opt-in switch. Unavailable means the item falls back to judged. See [code-quality-scoring-measurement-contract.tsp](./code-quality-scoring-measurement-contract.tsp).

**C4 — Evidence record**  _(Interface Adapters ↔ Use Cases)_
Findings from clean-code-review and open-code-review are normalized to one record (source, source rule, rubric item, severity, file, line range, text). An absent source yields no records and is recorded as "not run"; a source that fails yields a visible note. See [code-quality-scoring-evidence-contract.tsp](./code-quality-scoring-evidence-contract.tsp).

**C5 — Judged-item result**  _(parallel agents ↔ evidence validator and aggregation)_
Each agent slice returns, per item, a score 1–5 or N/A, the matched anchor, at least one file and line, a rationale, and the files it read. The validator checks each reference exists and is in range and returns the items to re-score; a merge step combines slices and reports any slice that read fewer files than it was assigned. See [code-quality-scoring-judgment-contract.tsp](./code-quality-scoring-judgment-contract.tsp).

**C6 — Scored results to workbook**  _(Use Cases ↔ Interface Adapters)_
One row per item (ID, area, type including "judged (tool unavailable)", status (scored, not applicable or unscored), score, anchor, evidence, rationale), the summary (area averages, overall — absent when nothing is scored — and scored X of Y), Run Info and the rubric for the Rubric sheet. The sheet names, column order and IDs are the comparison contract; formula cells carry cached values. See [code-quality-scoring-workbook-contract.tsp](./code-quality-scoring-workbook-contract.tsp).

---

## Data

_This project has no database — Data section skipped. The skill's data is file-based: the rubric data file (C1), judged and measured result records (C3, C5) and the workbook (C6). Repo precedent for versioned data files is a JSON Schema with a `version` constant and strict rejection on mismatch ([estimation.schema.json](../../../skills/estimate/estimation.schema.json), [store.py](../../../skills/estimate/estimation/store.py)); the rubric file is JSON, the repo's data-file format, and a version bump never changes an existing item ID._

---

## Scenarios #tester-role

Behavioural only. Covers happy, unhappy, edge and non-functional paths.

| id | Scenario (Given / When / Then) |
|----|--------------------------------|
| **S1** | **Given** a project path · **When** the skill runs · **Then** it writes `quality-score-<project>-<date>.xlsx` in the current folder and prints the path and overall score |
| **S2** | **Given** no project path · **When** the skill runs · **Then** the current folder is audited |
| **S3** | **Given** a multi-language or monorepo project · **When** it is detected · **Then** it is scored as one project and Run Info lists the languages and layers found |
| **S4** | **Given** a very large repo · **When** the skill runs · **Then** a size and cost warning is shown and the run continues without asking |
| **S5** | **Given** a measuring tool is available · **When** a measured item runs · **Then** its score comes from the tool number through the rubric thresholds, typed "measured", and Run Info lists the tool |
| **S6** | **Given** a measured item's tool is missing · **When** the item runs · **Then** it is judged with evidence and labelled "judged (tool unavailable)" |
| **S7** | **Given** an existing coverage report · **When** test coverage is scored · **Then** the value comes from the report and no project code or test is executed |
| **S8** | **Given** no coverage report · **When** test coverage is scored · **Then** the item falls back to judged with evidence |
| **S9** | **Given** clean-code-review is installed · **When** the skill runs · **Then** its findings add evidence to the rubric items they map to and Run Info records it ran |
| **S10** | **Given** open-code-review is installed and configured · **When** the skill runs · **Then** its `ocr scan` findings on the project's files add evidence the same way |
| **S11** | **Given** neither optional source is installed · **When** the skill runs · **Then** it completes normally and Run Info shows them as not run |
| **S12** | **Given** an optional source is installed but fails or has no provider · **When** the skill runs · **Then** the source is skipped with a visible note and the run continues |
| **S13** | **Given** a judged score with a valid `file:line` · **When** it is validated · **Then** it is accepted and the row shows the matched anchor sentence |
| **S14** | **Given** a judged score with no evidence, a missing file or an out-of-range line · **When** it is validated · **Then** it is rejected and the item is re-scored |
| **S15** | **Given** an item still lacking valid evidence after re-scoring · **When** results are merged · **Then** it is never silently scored: its Scores row has an empty score and the rationale "unscored: no valid evidence", and it counts as not scored in "scored X of Y" |
| **S16** | **Given** a project of any size · **When** judged items run · **Then** every file of the codebase is read by some agent, no sampling, and Run Info shows the files-read count |
| **S17** | **Given** a judging agent fails or covers fewer files than assigned · **When** results are merged · **Then** the shortfall is detected and reported, not scored over |
| **S18** | **Given** a library or CLI without UI, database or API · **When** scored · **Then** those items are N/A, excluded from totals, and Summary shows "scored X of Y" |
| **S19** | **Given** a project that handles no personal data · **When** scored · **Then** the data privacy item is N/A |
| **S20** | **Given** an area whose items are all N/A · **When** the overall is computed · **Then** that area is left out of the mean and nothing divides by zero |
| **S21** | **Given** extra items switched off · **When** scored · **Then** they are not scored and not counted in "scored X of Y" (switched off by a run option) |
| **S22** | **Given** a project with no tests or no tooling · **When** scored · **Then** the related items score 2 or lower with evidence of the absence, never a hidden gap; "no tooling" means the audited project has no tests, build or CI configuration of its own |
| **S23** | **Given** areas with different item counts · **When** the overall is computed · **Then** it is the mean of the area averages, equal weight per area |
| **S24** | **Given** a finished run · **When** the workbook is opened · **Then** it has Summary, Scores, Rubric and Run Info in the fixed layout, with one Scores row per item and the Rubric sheet listing all items (12 core areas, 12 extra items) with their 1/3/5 anchors |
| **S25** | **Given** a viewer that does not recalculate (Preview, Quick Look) · **When** the workbook is opened · **Then** every formula cell shows its value |
| **S26** | **Given** two runs on the same rubric version · **When** their workbooks are compared · **Then** they share item IDs and the same version in Run Info; items present in both versions keep the same IDs |
| **S27** | **Given** any run · **When** it ends · **Then** the audited project's existing files are unchanged, the only file added is the workbook in the current folder (also when that is inside the project), the closing message names it, and working files were kept outside the project |
| **S28** | **Given** a project that is not a git repository · **When** the skill runs · **Then** the run completes with the commit and history items handled as unavailable, not as an error |
| **S29** | **Given** a missing required dependency (for example `openpyxl`) · **When** the skill runs · **Then** it stops early with one clear line saying what to install |
| **S30** | **Given** well-written human code · **When** the AI slop item is scored · **Then** the item scores 4 or higher, and it does not re-score dead code or classic smells |
| **S31** | **Given** a few known calibration projects · **When** two independent runs score them · **Then** the judged items agree within the tolerance set when the fixtures are built |
| **S32** | **Given** the finished skill · **When** an `/aaa` review runs · **Then** the review rates it "Potentially AAA" or "Already near AAA" with no blocker finding |
| **S33** | **Given** an unattended run · **When** it runs · **Then** it never prompts, and the printed output is only warnings, visible notes, one-line errors, the workbook path and the overall score |
| **S34** | **Given** a harness with no subagent tool · **When** the skill runs · **Then** the judged slices run one after another, every slice is still judged and the run completes (judged scores within the S31 tolerance) |
| **S35** | **Given** each of the five supported harnesses · **When** the skill is installed from a local checkout · **Then** the skill is found and runs |
| **S36** | **Given** a default run · **When** the dependency check runs · **Then** no network call is made, and the items that need a lookup (security hygiene, dependency health) are judged and typed "judged (tool unavailable)" |
| **S37** | **Given** the opt-in online switch · **When** the dependency check runs · **Then** the online lookup is used and Run Info lists the checks that went online; if the lookup fails the item falls back to judged with a visible note |
| **S38** | **Given** a finished workbook opened in Excel or Numbers · **When** a score cell is edited · **Then** the area average, overall score and "scored X of Y" update |

---

## Frontend — Presentation #frontend-role

**Scope:** the skill's user-facing surface only: the instructions the agent follows (usage, steps, harness-neutral locator), and what the user sees in the console (size and cost warning, final path and overall score, one-line errors). There is no GUI. The workbook is built by Backend and read in a spreadsheet viewer.
**Owns layer:** Presentation.

**Done when**

- [ ] A run with a path, and a run with no path, both work as the instructions describe — S1, S2
- [ ] A large repo shows a visible warning and continues without any confirmation — S4, S33
- [ ] Printed output is only warnings, visible notes, one-line errors, the workbook path and the overall score — S1, S33
- [ ] The instructions never tell the agent to ask a question or wait for approval — S33
- [ ] The instructions say what to do with no subagent tool — S34
- [ ] A missing dependency gives one clear line — S29
- [ ] A failing optional source shows a visible note, not a stop — S12
- [ ] The skill is found in all five harnesses by the locator — S35
- [ ] The instructions name the command `/quality-score`, the option that switches off the extra items, the opt-in switch for online dependency lookups, and the closing message that names the workbook and says when it was added inside the project — S1, S21, S27, S36, S37
- [ ] The skill passes an `/aaa` review — S32

---

## Backend — Entities · Use Cases · Adapters · Frameworks #backend-role

**Scope:** everything behind the instructions: the rubric data file and loader, project detection, measuring adapters, evidence ingestion, judge prompts and the evidence validator, scoring and aggregation, the xlsx writer, and registration of the skill. Writes both unit and integration tests for its tasks. Follows the repo patterns: pure scoring rules inward, I/O behind injected adapters, thresholds and constants as data or named constants ([estimate](../../../skills/estimate/SKILL.md) is the precedent; its adapter shape is in [base.py](../../../skills/estimate/estimation/adapters/base.py)).
**Owns layers:** Entities, Use Cases, Interface Adapters, Frameworks & Drivers.

**Done when**

- [ ] The rubric file has the 12 core areas and 12 tagged extras, permanent IDs, 1/3/5 anchors and a version; the loader rejects invalid files — S24, S26
- [ ] The detector reports languages, layers, size and personal-data presence; a non-git project does not fail — S3, S28
- [ ] The size and cost warning is produced from named thresholds and never blocks — S4
- [ ] Measured items score through the rubric thresholds; unavailable tools fall back to judged with the label; coverage is read from an existing report only; no project code runs — S5, S6, S7, S8
- [ ] Clean-code-review and open-code-review findings map to rubric IDs; absent or failing sources are normal — S9, S10, S11, S12
- [ ] Judge prompts are generated from the rubric; every file of the codebase is read once by some agent; failed or short slices are detected — S16, S17, S34
- [ ] The validator rejects a score without a real `file:line`; unresolved items are never silently scored — S13, S14, S15
- [ ] Aggregation excludes N/A, drops an all-N/A area, computes equal-weight overall and "scored X of Y"; extras can be switched off — S18, S19, S20, S21, S22, S23
- [ ] The AI slop item scores well-written human code 4 or higher; calibration fixtures exist and two runs on them agree within the tolerance — S30, S31
- [ ] The workbook has the four fixed sheets, Run Info facts, live formulas and cached values for every formula cell (text results included) — S24, S25, S26, S38
- [ ] The audited project's existing files are never modified; the workbook is the only file added; working files live outside the project — S27
- [ ] Dependency checks make no network call by default; the opt-in switch enables online lookups and records them in Run Info — S36, S37
- [ ] A missing dependency is reported before any work — S29
- [ ] The skill is recorded as repo-only in the manifest and scripts reach 85%+ coverage with zero warnings

---

## Tester #tester-role

**Scope:** the tester owns **e2e and manual** tests plus the project close-out. **Unit and integration** tests belong to the implementing dev, in each implementation task's `Tests` block. The agent-driven half cannot run in CI (no LLM test runner, no CI in the repo), so full runs are manual in a real harness on a small fixture project, following the e2e procedure in [CLAUDE.md](../../../CLAUDE.md); opening the workbook in Preview, Quick Look or Numbers is manual (no headless spreadsheet app on the machine). The model for a calibration fixture set is the planted-violation benchmark under the clean-code-review skill (manual, not CI).

**Allocation** — each scenario at the cheapest level that proves it _(unit + integration are dev-written; e2e + manual are the tester's tasks)_

| Scenario | Cheapest level |
|----------|----------------|
| S13, S15, S19, S20, S21, S23 | unit |
| S14 | unit + integration |
| S3, S5, S6, S7, S8, S10, S11, S12, S17, S24, S26, S28, S29 | integration |
| S2, S9, S16 | integration + e2e (they depend on the agent's behaviour) |
| S1 | integration + e2e |
| S4 | unit + manual (run continues) |
| S18 | unit + e2e (library fixture) |
| S25 | integration + manual (Quick Look, Preview) |
| S27 | integration + e2e (project tree unchanged except the added workbook after a real run) |
| S36 | integration (network blocked) |
| S37 | integration (stubbed online tool) + manual |
| S38 | manual (edit a score in Excel or Numbers) |
| S33 | unit (instructions text check) + manual |
| S35 | integration (locator fixture) + manual (five harnesses) |
| S22, S30, S31, S32, S34 | manual |

---

## Documentation update

Docs the feature touches — the tasks file's close-out task works through this list. All files below exist.

- [ ] [code-quality-scoring-brief.md](./code-quality-scoring-brief.md) — _no change needed_ (source brief; the team-plan back-link is already present)
- [ ] [code-quality-scoring-team-plan.md](./code-quality-scoring-team-plan.md) — _new feature_ (this file)
- [ ] [README.md](../../../README.md) — _new feature_ — add a skill bullet with its handout link
- [ ] [index.html](../../../handout/index.html) and [index-hu.html](../../../handout/index-hu.html) — _new feature_ — add the skill's handout entry (the handout pages themselves are new files, English and Hungarian, following the existing `index.html` / `index-hu.html` pair)
- [ ] [sync-manifest.txt](../../../sync-manifest.txt) — _new feature_ — add the new skill to the repo-only note (not synced from `~/.claude`)
- [ ] [README.md](../../../skills/clean-code-review/measurement/README.md) (measurement) — _no change needed_ — documents `build_xlsx.py`, which is not edited

**Consulted (read-only)**

- [AGENTS.md](../../../AGENTS.md) — binding coding and tooling rules
- [CLAUDE.md](../../../CLAUDE.md) — e2e procedure, Python policy, fixture-test convention
- [release-guide.md](../../../release-guide.md) — new-skill and MINOR-bump flow
- [_template.html](../../../handout/_template.html) — handout page template
- [FEAT-001-estimate-toolkit-adapters.md](../../../docs/plans/FEAT-001-estimate-toolkit-adapters.md) — plan-format precedent
- [SKILL.md](../../../skills/aaa/SKILL.md) — the `/aaa` review the skill must pass
- [SKILL.md](../../../skills/clean-code-review/SKILL.md) and [synthesizer.md](../../../skills/clean-code-review/synthesizer.md) — finding format and agent fan-out precedent

---

## Open questions

**No open questions remain** (status `planned`). The 20 earlier questions were reviewed; IDs stay stable for traceability.

**Resolved by your decision in this revision**

| id | Decision |
|----|----------|
| **Q4, Q11, Q20** | Live formulas written with the `openpyxl` library; it must be installed, and a missing library stops the run with one clear line. Text results such as "scored X of Y" also get cached values. |
| **Q13** | The workbook always goes to the current folder, even inside the audited project. "Never modified" means the project's own files; the closing message names the added file. Same-day re-run, non-git projects and project name take plain defaults (a time suffix only when the file name already exists, "n/a", folder name). |
| **Q14** | Offline by default; online lookups only with an opt-in switch, recorded in Run Info. Installed static analyzers on source are allowed: the brief says "available tools" and forbids only running project code. |
| **Q10, Q12** | Name `/quality-score`, home `harness-goodies/skills/quality-score/`, repo-only (the skill is added to the repo-only note in `sync-manifest.txt`, as estimate is). |

**Settled by repo evidence**

| id | Settled by |
|----|-----------|
| **Q2** | JSON: the repo's data files are JSON ([estimation.schema.json](../../../skills/estimate/estimation.schema.json)); the Python standard library has no YAML reader. A version bump never changes an existing item ID. |
| **Q15** | clean-code-review accepts explicit whole files and applies the reviewed project's deny list ([SKILL.md](../../../skills/clean-code-review/SKILL.md)); `open-code-review` runs as `ocr scan` on the project's files (whole repo by default); how it is detected is checked when its adapter is built. |
| **Q18** | `unittest` as in estimate (`skills/estimate/tests`); coverage measured with what the repo offers at build time. |

**Build-time work, not decisions**

| id | Where it is settled |
|----|---------------------|
| **Q1, Q3, Q5, Q6, Q7, Q8, Q9** | Rubric authoring and calibration tasks, inside the rules the brief already fixes (about five items per area, evidence on every judged score, a warning that never blocks, fallback to judged). |
| **Q16, Q17, Q19** | Switch-off option, doc pages and fixture location follow the existing skill patterns (README entry, `index.html` / `index-hu.html`, benchmark folder pattern). |

---

## References

- **Brief:** [code-quality-scoring-brief.md](./code-quality-scoring-brief.md)
- **Tasks:** [code-quality-scoring-tasks.md](./code-quality-scoring-tasks.md)
