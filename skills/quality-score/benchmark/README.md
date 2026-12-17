# Calibration fixtures for /quality-score

This is an **evaluation fixture, not a CI test**. It measures how consistently the *judgment layer* of the skill (the parallel judge
agents) applies the 1/3/5 anchors of the rubric on projects whose right answer is known. Run it after changing an anchor, a judge
prompt, or when a new model version lands, and compare against the baselines below. The deterministic parts (catalogue format, fixtures
through the pipeline with canned judge output) are covered by `tests/test_calibration.py`.

**Never "fix" these files.** The weaknesses are planted. The project folders are copied by the tests; a calibration run on them
writes its workbook and HTML report into the current folder, so run it from a scratch copy (`cp -R benchmark/library /tmp/library`), never inside
this folder.

## Contents

- `calibration.json`: the catalogue. A case is one planted expectation: `project`, `file`, a judged rubric `item`, the `band` of
  scores a reviewer should give it (or `notApplicable`) and a `why`. The `tolerance` at the top is the agreed agreement bound.
- `human-clean/`: a small, well-written human Python project (clear names, small functions, comments that explain why, real imports,
  nothing stubbed, tests that assert behaviour). The AI slop item must score it **4 or higher** (S30), and must not re-score dead code
  or classic smells.
- `no-tests/`: a small Python project with no tests, no build file and no pipeline. Every test item stays scored (never not
  applicable) and low, with the evidence of the absence (S22).
- `library/`: a small Python library with documentation and tests. UI, database, API and personal-data items are not applicable; one
  planted weakness (swallowed failures in `textkit/durations.py`) and a few items a good reviewer scores high.

## The tolerance

Two independent runs **agree** on a judged item when their scores differ by **at most 1 point** (`tolerance` in `calibration.json`),
and both runs say not applicable, or both score it. `scoring.calibration.disagreements(first, second, tolerance)` lists the items on
which two runs disagree. One point is the smallest difference the 1/3/5 anchors can leave open (the in-between 2 and 4 have no sentence
of their own); a bigger gap means the anchors are ambiguous and the item's sentences get rewritten in `rubric.json`.

## Bands

A case passes when the run's score lies inside its band. The bands were confirmed by the first real calibration runs (see Baselines): in
the last two rounds (four runs per project) every case of the catalogue landed inside its band; no band had to move.

## How to run

From a scratch copy of one project, run `/quality-score` and read the `Scores` sheet of the workbook. Run each project twice,
independently, then compare the two runs' scores for the catalogued items with `disagreements`.

## Precision probes (planted traps that should NOT cost points)

- `human-clean/recipes/scaling.py` has a docstring that spells out why fewer than one serving is refused, and the guard clause
  itself: the docstring gives a reason, so neither is a restating comment nor needless defensive code.
- `human-clean/recipes/units.py` has a comment above `LARGEST_DENOMINATOR`: it explains why, it does not restate.
- `library/textkit/slugs.py` is a one-line function: small is not "too little".
- `no-tests/inventory/stock.py` has an old-style loop in `total_items` (a smell, not generated code): the AI slop item must not
  charge it, only the antipatterns and clean-code items may.

## Baselines

Real runs of `claude -p "/quality-score ../<project>" --permission-mode bypassPermissions` (Claude Code 2.1.323, model `claude-sonnet-5-5`
via the `sonnet` alias, effort medium), each on its own copy of the fixture outside the repo, all three projects in parallel, two
independent runs per project and round. Each project has 68 judged items (53 scored, 15 not applicable). "Disagreeing items" are the
judged items on which the two runs differ by more than the tolerance of 1 (or one says not applicable and the other scores it).

| Date | Model | Effort | Catalogue | Cases in band | Runs agreeing within tolerance |
| --- | --- | --- | --- | --- | --- |
| 2026-12-15 | claude-sonnet-5-5 | medium | 23 cases, round 11 | 23 of 23 in both runs | human-clean 68 of 68, no-tests 67 of 68, library 67 of 68 |
| 2026-12-15 | claude-sonnet-5-5 | medium | 23 cases, round 12 | 23 of 23 in both runs | human-clean 67 of 68, no-tests 68 of 68, library 66 of 68 |

Every catalogued item agreed within tolerance in both rounds. The AI slop item scored the human-written `human-clean` project **5** in
every one of the 24 runs of the calibration (never below the required 4), and none of the rationales charged dead code or a smell. On
`no-tests`, the old-style loop in `total_items` was never charged by the AI slop item (5 in every run of rounds 8 to 12).

### What the calibration changed

Twelve rounds of six runs were made. Round 1 ran against the rubric as first written: 2 disagreeing items on `human-clean`/`library`
(`performance-02` and `observability-01`, scored by one run and "not applicable" by the other). Each disagreement was traced to an
ambiguity and removed, then the fixtures were run again:

- **Judge prompt** (`scoring/judge_prompts.py`): a listed item applies to the project; a missing practice or a thing the project does
  not have (no dependencies, no logging, no tests) is scored against the anchors, never "not applicable". This ended the score versus
  not-applicable flips on items every project can answer (`dependencies-02`, `observability-01/02`, `architecture-01`, `clean-code-05`,
  `performance-02`).
- **Anchors rewritten in `rubric.json`** where "nothing to break" left a run free to pick 3 or 5: `solid-03`, `solid-04`,
  `error-handling-02`, `clean-code-05` (nothing to violate sits at 5); `performance-02` (no data store, or a small input file read
  whole, is bounded); `observability-01` (a library without logging hook sits at 1); `dependencies-02` and `observability-02` kept as
  they are after the prompt rule; `architecture-05` (a project with few, plain rules sits at 3); `readability-04` (one style, enforced
  or plainly kept); `coverage-04` (tests that are never measured sit at 1).
- **Fixtures made honest** (not planted weaknesses): `library/textkit/durations.py` and its README claimed `None` for text with no
  duration while the code returns `0`, and a run rightly marked the comment stale; `no-tests/inventory/stock.py` opened a file without
  closing it, which one run scored as a leak and another did not.

### Residual disagreement (inherent, not an ambiguity)

After the last rewrite, one to three of 68 judged items per pair still differ by 2 points, and the item moves from round to round
(`solid-02`, `dependencies-02`, `clean-code-02`, `architecture-03` in rounds 11 and 12; `coverage-03`, `readability-01` and others
earlier). No item disagreed twice in a row on the same project after its rewrite, so these are the 1/3/5 anchors leaving 2 and 4 open on a judgment call
(for example a licence that is not stated, or one module without a test file of its own), not an anchor to rewrite. Rerun this
benchmark after any anchor or prompt change; more than the three or so disagreeing items per project is the sign of a new ambiguity.
