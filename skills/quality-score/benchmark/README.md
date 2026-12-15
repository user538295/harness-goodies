# Calibration fixtures for /quality-score

This is an **evaluation fixture, not a CI test**. It measures how consistently the *judgment layer* of the skill (the parallel judge
agents) applies the 1/3/5 anchors of the rubric on projects whose right answer is known. Run it after changing an anchor, a judge
prompt, or when a new model version lands, and compare against the baselines below. The deterministic parts (catalogue format, fixtures
through the pipeline with canned judge output) are covered by `tests/test_calibration.py`.

**Never "fix" these files.** The weaknesses are planted. The project folders are copied by the tests; a calibration run on them
writes its workbook into the current folder, so run it from a scratch copy (`cp -R benchmark/library /tmp/library`), never inside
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

A case passes when the run's score lies inside its band. Bands are **provisional** until the first real calibration runs
record baselines here; a band that two good runs both miss is wrong either way, so move the band or rewrite the anchor, and note which.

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

| Date | Model | Effort | Catalogue | Cases in band | Runs agreeing within tolerance |
|---|---|---|---|---|---|
