# FEAT-001 — Estimate works with superpowers and mattpocock/skills

**Story Points:** 8 — estimated 2026-12-01 with /estimate
**Purpose**: `/estimate` sizes and collects features whose planning documents come from obra/superpowers or mattpocock/skills, not only from harness-goodies' own skills.
**Audience**: harness-goodies maintainers; developers who use `/estimate` next to another skill set.
**Status**: Done
**Estimate note**: re-sized after delivery: 8 SP (calculated from 55 h), equal to the original.

---

## Background

The scoring engine of [skills/estimate/SKILL.md](skills/estimate/SKILL.md) (scale, anchor, judges, report, `.harness-goodies/` store, session-log) does not depend on a toolkit. Five things do:

1. **Trigger**: only harness-goodies skills call `/estimate` ([skills/plan-maker/SKILL.md](skills/plan-maker/SKILL.md) step 5, [skills/create-tasks/SKILL.md](skills/create-tasks/SKILL.md) step 8, [skills/implement/SKILL.md](skills/implement/SKILL.md) step 6).
2. **Document discovery**: [skills/estimate/estimation/doc_sets.py](skills/estimate/estimation/doc_sets.py) `PLANNING_NAME` accepts only `…brief|team-plan|plan|tasks.md`, and the listing (`ls-files --cached --others --exclude-standard` inside git, a walk outside it) never reaches a git-ignored folder such as `.scratch`, or a hidden folder outside git.
3. **Task counting**: [skills/estimate/estimation/doc_stats.py](skills/estimate/estimation/doc_stats.py) shells out to [skills/implement/scripts/plan-progress.sh](skills/implement/scripts/plan-progress.sh) ([skills/estimate/estimation/cli.py](skills/estimate/estimation/cli.py) `PLAN_PROGRESS_FROM_SKILL`), which reads only a `## Task|Tasks|Task breakdown` section and counts only checkboxes at column 0 (`^- \[`).
4. **Commits**: [skills/estimate/estimation/evidence.py](skills/estimate/estimation/evidence.py) claims the commits that change a feature's docs. superpowers and mattpocock task commits change code, not the plan or ticket.
5. **Hours**: [skills/estimate/estimation/calculation.py](skills/estimate/estimation/calculation.py) and [skills/estimate/estimation/anchor.py](skills/estimate/estimation/anchor.py) turn planned hours into SP with no judge. Neither toolkit writes hours.

Facts about the toolkits (read 2026-12-01 from the upstream repositories):

- **superpowers**: spec ``docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md``, plan ``docs/superpowers/plans/YYYY-MM-DD-<feature>.md`` with a ``**Spec:** <path>`` header line (free text: a path, a markdown link or a placeholder). Tasks are ``### Task N: <name>`` headings, each with a ``Files:`` block (``- Create|Modify|Test: `path` ``) and ``- [ ] **Step N:`` checkboxes. Plans contain fenced code blocks, some with nested markdown samples. The plan's own boxes are not required to be ticked.
- **superpowers execution** (executing-plans, subagent-driven-development): runs in an isolated workspace when one is available (using-git-worktrees prefers the harness's native worktree tools, falls back to ``.worktrees/`` and works in place when the user declines), so the git-ignored ledger ``<worktree-root>/.superpowers/sdd/<workspace>/progress.md`` sits in the root of the worktree that ran the plan, which is the main checkout when the work runs in place. ``<workspace>`` is the plan's basename, suffixed ``-<parent>[-N]`` on a name clash; the owner is recorded in a ``plan-path`` marker file and in the ledger's first line ``# SDD ledger — plan: <plan file path>``. The marker is written by `sdd-workspace` as the `pwd -P`-normalized plan path (repository-relative for a plan inside the repository, absolute outside it); the first line is written by the controller or by `task-done` with the path as it was passed (absolute or relative, not normalized). Task lines are ``Task <N>: complete (commits <base7>..<head7>, tests: <command> → <result>)`` (executing-plans, appended by its `task-done` script), ``…, review clean)`` or ``…, <K> parked)`` (subagent-driven-development, where the controller appends the line by hand, so a bullet prefix or similar drift is possible). Executing-plans alone writes `Final: …` lines for its final-review fix waves (subagent-driven-development defines no such line); their commits fall outside every ``Task N`` range. The workspace is deleted after a clean final review. `base..head` excludes `base`; whether `<base7>` is the commit before the task is pinned by a fixture taken from the upstream skill (Task 2.4).
- **mattpocock/skills** (local tracker): ``.scratch/<slug>/spec.md`` and ``.scratch/<slug>/issues/<NN>-<slug>.md``; a ticket has a ``**Status:**`` line whose values are the triage roles (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`) and ``- [ ]`` acceptance criteria. Ticket bodies avoid file paths. Its [implement doc](https://github.com/mattpocock/skills/blob/main/docs/engineering/implement.md) says: "`implement` has no completion step. It ends at the commit and never touches the work item." and "does not … tick the `- [ ]` boxes on the originating issue. Close the ticket and reconcile the criteria yourself." `implement` commits to the current branch (often the default one). `to-tickets` can run from the conversation, so `spec.md` may not exist. `/wayfinder` writes ``.scratch/<effort>/map.md`` and ``issues/NN-*.md`` tickets with plain `Type:` and `Status: claimed|resolved` lines; it hands off to to-spec, which may write `spec.md` into the effort folder, so its tickets are told apart by the `Type:` line (`research`, `prototype`, `grilling`, `task`) that to-tickets tickets never carry, and a `spec.md` beside them still makes a feature. `implement-spec` runs the ready tickets in parallel worktrees, merges them onto an integration branch and resolves each ticket "the way the issue tracker closes work"; the local tracker defines no close value.

Decisions already made with the user:

- Option B: readers described in config, shipped as presets; code only where config cannot express it (the ledger). User profiles are kept so a team with a third toolkit or a customized tracker adds a reader without a code change.
- Estimator hours drive SP through the anchor, like plan-author hours do today (with the anchor off, SP comes from comparison and the hours only go on the judge card, as in [skills/estimate/SKILL.md](skills/estimate/SKILL.md)). One fresh sub-agent per feature estimates every task unit. Per-task hours live in the feature file. They freeze with `storyPoints` once work begins.
- Foreign documents are never edited; everything is stored in the feature file.
- Scope: superpowers and mattpocock local tickets. Tracker-only (GitHub/GitLab issue) sources are out.

## Goal

A project that plans with superpowers or mattpocock/skills can run `/estimate <plan-or-ticket>` and get the same kind of result as with harness-goodies documents: an SP from estimator hours (anchor on), status, commits, lines, sessions, usage, and the accuracy report. `estimate` no longer needs the `implement` skill installed. What differs, stated honestly:

- **superpowers**: commits come from the ledger (read while any worktree holds it; `/estimate <plan>` runs from the main checkout) and the plan's `Files:` lists; delivery from the ledger or ticked boxes.
- **mattpocock**: delivery needs a close: ticked boxes or a `Status:` of `resolved`, `closed` or `done` (plain `implement` never closes a ticket; `implement-spec` closes "the way the issue tracker closes work" and the local tracker defines no value, so the preset accepts these three and a profile can extend the list). Commits and lines are collected only for branch work that the commit judge accepts, since tickets name no files and name no id; on the default branch, where `implement` often commits, commits stay 0.
- **`/estimate init`** covers foreign features whose delivery is observable now: a superpowers plan with all boxes ticked or a ledger still held by a worktree, a mattpocock feature with every ticket closed. Others are skipped and `init` says so. Hours of such features are marked as hindsight.

---

## Scope

### In Scope

- Python task parser replacing the `plan-progress.sh` dependency (harness-goodies format).
- Adapter registry, a profile engine, presets `superpowers` and `mattpocock`, user profiles in `.harness-goodies/estimation.json`.
- `plan.taskHours`, `plan.deliveredHours`, `plan.hoursBasis` and `sources.adapter` in the feature file; save rules; collect integration.
- superpowers ledger commits (found through all worktrees), plan `Files:` lists as related files, branch commits as candidates.
- `/estimate` and `init` flow changes in SKILL.md; trigger snippets per toolkit.

### Out of Scope

- spec-kit, OpenSpec, BMAD.
- GitHub/GitLab issue sources (file-less; needs a snapshot step).
- Per-task view in the HTML report (the data is stored; the view is a follow-up).
- Changing `/implement` or `plan-progress.sh`.

---

## Acceptance criteria

> Acceptance criteria are verified in the final task. See [Task 4.4 — Final verification & documentation update](#task-44--final-verification--documentation-update).

---

## What does NOT change

- `.harness-goodies/estimations/` layout, the scale, the anchor, `neighbours`/`place`, the report statistics. The step-8 commit judge additionally receives branch candidates, and estimator sub-agents are added (one per feature for hours, one for the post-delivery re-size, and the `init` per-feature agent that also returns hours); nothing else about the judges changes.
- `/implement`'s use of [skills/implement/scripts/plan-progress.sh](skills/implement/scripts/plan-progress.sh).
- Features of harness-goodies documents keep reading hours from their `· <n>h` lines, ignore `taskHours`, keep their per-document `doc-stats` and get no branch candidates.
- Existing feature files stay valid (`plan.taskHours`, `plan.deliveredHours`, `plan.hoursBasis` and `sources.adapter` are optional). Reading never validates, so an older install reads files with the new keys; on `save` it refuses them only where `check-jsonschema` is installed (`additionalProperties: false` in the feature schema), otherwise it keeps them silently. The new `adapters` key of `.harness-goodies/estimation.json` is ignored by an older install: [skills/estimate/estimation/store.py](skills/estimate/estimation/store.py) writes that file only when it is missing and reads it without schema validation. The schema `version` stays 1 because the change is additive.

## Known limitations / accepted trade-offs

- mattpocock's `implement` "has no completion step … and never touches the work item". `delivered` therefore needs a close: tick the boxes or set `Status:` to one of `done.statuses` (`resolved`, `closed`, `done`; `implement-spec` closes "the way the issue tracker closes work" and the local tracker defines no value, so the list is a best guess a user profile can extend). The trigger snippet says so. Chosen: never guess delivery from commits. For features read through a profile, work counts as started (and `storyPoints`/`taskHours` freeze) at the first claimed commit that changes a file outside the feature's planning documents (commits that change only the plan, spec or tickets never count), or at a done unit; with neither the feature stays `estimated` and every `/estimate` re-sizes it. Own-format features keep today's rule.
- A superpowers ledger exists only until the final review, and only in the worktree that ran the plan. `/estimate <plan>` runs from the MAIN checkout (a run inside the worktree writes its feature file into the worktree, which is deleted with it); the ledger is found in any worktree of the repository. Delivery and commit ranges are captured only if `/estimate <plan>` runs before the workspace is deleted; the trigger snippet puts it there. Captured commits stay in the feature file while any worktree HEAD, local branch or remote-tracking ref still holds them, so an unmerged worktree branch does not lose them.
- Once no worktree HEAD, local branch or remote-tracking ref holds the ledger's commits (a squash or rebase merge followed by branch deletion), `collect` drops them from `sources.commits` and names them in `missing` (existing rule), and their lines leave `git`. Not snapshotted: line counts are recomputed from commits today, and a snapshot would add a second evidence store.
- Final-review fix commits (executing-plans `Final:` lines) are not in the ledger's task ranges; the commits after the last range head up to the worktree's HEAD are candidates, not claims.
- Task units differ between toolkits (superpowers task ≈ one test cycle, mattpocock ticket ≈ one context window). Hours, not task counts, carry the size; the estimator rates each unit as a whole.
- Branch candidates need a resolvable default branch (the `origin/HEAD` target, else `main`, `master`) and HEAD on another branch: "HEAD is the default branch" compares HEAD's symbolic ref name with the default branch's name, not HEAD's tip with `origin/HEAD`, so unpushed commits on a local `main` are never candidates (a detached HEAD counts as off the default branch); without a default branch there are no branch candidates and a `missing` line says so. On the default branch mattpocock commits stay 0: tickets name no files and no id, so nothing becomes a candidate, and `--accept` takes only candidates a checker judged (the "never assign by hand" rule stays).
- On a long-lived branch other than the default (for example `develop`), every commit since the feature began (newest `BRANCH_CANDIDATE_LIMIT` kept) is a branch candidate of each estimator-hours `collect`. The judge of step 8 rejects the ones that are not the feature's work; HEAD alone cannot tell which commits belong to it.
- `implement-spec` runs tickets in parallel worktrees: ticket files inside those worktrees are not read; run `/estimate` once on the integration branch after the merge. Concurrent `collect` runs on one feature file are last-writer-wins (no lock); the trigger snippets run `/estimate` once per merged batch.
- User-profile regexes run over project files with a length cap (`PATTERN_MAX_LENGTH`) and a per-line scan cap (`LINE_SCAN_LIMIT`); globs are capped at 200 characters and matched without backtracking, and a regex repeats no group that holds a quantifier or an alternative (refused with a warning). The profile name `harness-goodies` is reserved.
- A wayfinder ticket that lacks the `Type:` line counts as a unit; the preset recognizes wayfinder tickets only by that line, a profile can change the pattern.
- The report does not yet separate `hoursBasis: hindsight` features from planned ones; the flag is stored for it.

---

## Architecture

New package `skills/estimate/estimation/adapters/`:

```python
class HoursSource(Enum):
    DOC = "doc"                  # hours the document itself carries (harness-goodies format)
    ESTIMATE = "estimate"        # hours an estimator sub-agent supplies

@dataclass(frozen=True)
class Unit:                      # one task unit of a feature
    id: str                      # the toolkit's own id, used only for ledger matching and display: "BE-1"/"1.2" (own task heading), "3" (superpowers task), "03" (ticket prefix), file stem without a prefix
    key: str                     # the only identity of hours: the stored `taskHours` key. Own format: = id; others: normalized title (lowercase, single spaces, TITLE_KEY_LENGTH chars), duplicates numbered "-2", "-3"
    title: str
    done: bool
    hours: float | None          # only the document's own hours (own format: the task block's `HOURS_LINE`); None for estimate-hours adapters

@dataclass(frozen=True)
class Reading:                   # what an adapter knows about one feature
    adapter: str
    docs: tuple[str, ...]        # the feature's documents, project-relative, sorted
    units: tuple[Unit, ...] | None
    plan_docs: tuple[str, ...]   # the documents that hold the units (superpowers: the plan; mattpocock: the tickets; own format: the one document); never a `brief`
    phases: int | None
    completed: int | None        # done units (own format: ticked boxes, as today's doc-stats)
    doc_hours: float | None      # own format only: the sum of the document's `HOURS_LINE` values (today's doc-stats `estimatedHours`); None otherwise
    hours_source: HoursSource
    commits: tuple[str, ...]     # full hashes the toolkit's own records name (ledger ranges)
    candidates: tuple[str, ...]  # commits after the last ledger head up to the worktree HEAD
    files: tuple[str, ...]       # related files the documents name (plan `Files:` lists)
    missing: tuple[str, ...]

@dataclass(frozen=True)
class FeatureSet:
    docs: tuple[str, ...]        # the documents of one feature
    plan_docs: tuple[str, ...]   # the subset that holds the units
    missing: tuple[str, ...]     # this set's diagnostics (unresolvable links, claim conflicts), kept per set like `find-sets` reports them today

@dataclass(frozen=True)
class SetsResult:
    sets: tuple[FeatureSet, ...]
    missing: tuple[str, ...]     # lines that belong to no set

class Project(Protocol):         # what adapters need of `estimation/project.py`; Task 1.2 adds `read_text` there
    root: str
    in_git: bool
    def read_text(self, path: str) -> str: ...

class RangeResolver(Protocol):   # the only git access an adapter gets; `GitHistory` implements it
    def worktree_roots(self) -> list[str]: ...
    def range(self, base: str, head: str) -> list[str]: ...
    def head_of(self, root: str) -> str: ...
    def held(self, hashes: Sequence[str]) -> set[str]: ...   # the hashes contained in any worktree HEAD, local branch or remote-tracking ref (one `git rev-list`)

class Adapter(Protocol):
    name: str
    def matches(self, path: str) -> bool: ...
    def roots(self) -> tuple[str, ...]: ...              # folders to list for this adapter, hidden and git-ignored ones included
    def sets(self, project: Project, paths: Sequence[str]) -> SetsResult: ...
    def read(self, project: Project, ranges: RangeResolver, docs: tuple[str, ...]) -> Reading: ...
```

- `estimation/doc_text.py` (neutral: imports no other estimation module): `HOURS_LINE`, `HOURS_DECIMALS` (both moved out of [skills/estimate/estimation/doc_stats.py](skills/estimate/estimation/doc_stats.py)) and `link_target` (the old `doc_sets._target`), shared by `doc_stats`, `features` and the adapters without an import cycle.
- `harness_goodies.py` (code, the fallback adapter): owns the existing `doc_sets` grouping (moved from [skills/estimate/estimation/doc_sets.py](skills/estimate/estimation/doc_sets.py), which becomes an aggregator over adapters; no import cycle) and a Python port of `plan-progress.sh --counts` (`estimation/task_section.py`). Units: each checkbox line of the task section is a unit; id and title come from the nearest preceding `#### Task <id> — <title>` heading (id = its task ID, e.g. `1.2`), else from the first `[A-Z]+-\d+` token of the line, else the 1-based position (display only); hours attach through `HOURS_LINE` inside the task's block, which runs from the task's checkbox line to the next column-0 checkbox or heading (create-tasks has no per-task heading, so a heading-to-heading block would be a whole phase): plan-maker's `**Estimate** · <n>h` line and create-tasks' indented `- <Layer> · <n>h` child line (four spaces of indent) are both read, else `None`. Own-format ids are display-only because own features ignore `taskHours`. Any `.md` that no profile claims keeps today's behavior: the task-section fallback, per document.
- `ProfileAdapter` (code, data-driven): the `Profile` enums (`GroupBy`, `UnitKind`, `DoneRuleKind`) select small module-level functions of `profile_adapter.py` through dispatch tables: grouping (`group_by_path`, `group_by_header_link`), units (`units_from_headings`, `units_from_files`), done (`done_by_boxes`, `done_by_status`, `done_by_ledger`), plus `read_files`. Only what the two presets need exists; a new `kind` or `rule` costs one enum member, one schema value, one validation entry and one function, and a class is extracted only when a third toolkit needs state.
- Registry (`adapters/__init__.py`): `build_adapters(project, skill_dir, user_profiles) -> Registry` holds the profile adapters in order (presets sorted by name, then user profiles; a user profile with a preset's name replaces it in place) and `HarnessGoodiesAdapter` last as the fallback. `Registry.adapter_for(path)` is the first profile adapter that matches, else the harness-goodies adapter. Profiles go first so a specific glob beats `PLANNING_NAME` (which would claim `…-release-plan.md` or `issues/03-write-tasks.md`), and the fallback receives only the paths no profile adapter matches, so a "claimed by two adapters" line can arise only between profiles. Set reading (`doc-stats <any doc of the set>`) and branch candidates apply to profile adapters only; the harness-goodies format keeps per-document `doc-stats`.
- `adapters/reader.py`, `AdapterReader` (code): the collaborator [skills/estimate/estimation/commands.py](skills/estimate/estimation/commands.py) calls (`read_set(path)`, `sets()`), so `Commands` stays thin. It builds the registry and owns the warnings of bad profiles. The total of `plan.estimatedHours` is not computed here: `plan_total` lives only in [skills/estimate/estimation/features.py](skills/estimate/estimation/features.py).
- `adapters/globs.py`: `Glob`, a segment-aware matcher without regexes so that a hostile pattern cannot backtrack (`*` and `?` never cross `/`, `**` crosses folders; `GLOB_MAX_LENGTH`). `adapters/regex_check.py` refuses a user regex that repeats a group holding a quantifier. `adapters/markdown.py`: a line scanner that skips fenced code blocks (a fence opens on a line of at least three backticks or tildes and closes only on a line of the same character with at least as many; `FENCE_MARKERS`); every profile heading, checkbox, header-link and ledger scan uses it. The own-format parser `task_section.py` is exempt: it must match `plan-progress.sh`, which does not skip fences.

Profile (JSON; presets in `skills/estimate/adapters/<name>.json`; user profiles in `.harness-goodies/estimation.json` under `adapters`), parsed once into a frozen `Profile` dataclass with enums (`GroupBy`, `UnitKind`, `DoneRuleKind`):

```json
{
  "name": "superpowers",
  "docs":  [{"kind": "brief", "glob": "docs/superpowers/specs/*.md"},
            {"kind": "plan",  "glob": "docs/superpowers/plans/*.md"}],
  "group": {"by": "header-link", "pattern": "^\\*\\*Spec:\\*\\*\\s*(.+)$"},
  "units": {"kind": "headings", "doc": "plan", "pattern": "^### Task (\\S+?):\\s*(.*)$"},
  "done":  {"rule": "ledger",
            "ledger": {"glob": ".superpowers/sdd/*/progress.md", "owner": "plan-path",
                       "pattern": "^\\s*(?:[-*]\\s+)?Task (\\S+): complete \\(commits ([0-9a-f]{7,64})\\.\\.([0-9a-f]{7,64})"}},
  "files": {"pattern": "^- (?:Create|Modify|Test): `([^`:]+)"}
}
```

- `docs[].glob`: project-relative, no `..`, matched by `Glob`. The folder prefix before the first wildcard is the adapter's `roots()` entry; the adapter lists that folder itself (walking dot-folders, and including git-ignored files by reading the folder directly instead of `ls-files --exclude-standard`), so `.scratch` is found. Tracked or not, the file must still lie under the project root.
- `group.by`: `path` (regex capture of the path is the feature key, e.g. `^(\.scratch/[^/]+)/`; a group with tickets but no `brief` is still a feature, keyed by its folder; a group with no unit and no `brief` is not a set) or `header-link` (one set per `plan`: the plan plus the `brief` its line matching `pattern` names; the capture is a path or a markdown link `[text](path)`, whose target is used; placeholders and non-paths such as `none` are skipped; the target is resolved with `link_target` in the order of the old `doc_sets._target`, relative to the document's folder first, then the project root; a target outside the project root or missing adds a `missing` line and leaves the plan alone). A `brief` that several plans cite is attached to each of their sets and never merges them.
- `units.kind`: `headings` (a heading matching `pattern` is a unit: id = group 1, title = group 2, else the heading text; its boxes are the checkboxes before the next heading of the same or higher level, fenced code skipped) or `files` (each `plan` document is a unit: id from `^(\d+)-` of the file name, else the file stem; title from its first level-1 heading, else the stem; `units.exclude_status` lists the `Status:` values whose tickets are not units, default `wontfix`; `units.exclude_pattern` is a regex over the ticket's lines, and a ticket with a matching line is not a unit; mattpocock uses it for `/wayfinder` tickets, whose `Type: research|prototype|grilling|task` line to-tickets tickets never carry, so a wayfinder effort contributes no unit and a `spec.md` beside such tickets still forms a feature of the remaining tickets).
- `done.rule`: `boxes` (done when at least one box exists and all are ticked), `status` (`boxes`, or the `Status:` value is in `done.statuses`; `Status:` is read bold or plain) or `ledger` (`boxes`, or the ledger holds a `complete` line for the unit id). `done.ledger` is allowed only with `ledger`. A unit is never "started" by a status; started work is a done unit or a claimed commit that changes a non-document file.
- Ledger lookup: for every root of `RangeResolver.worktree_roots()` (all worktrees of the repository, the main checkout included, found with `git worktree list --porcelain`; outside git only the project root) the `glob` is expanded. A ledger belongs to the plan when its sibling `plan-path` file (`owner: "plan-path"`), or else its first line after the prefix `LEDGER_HEADER_PREFIX` (`# SDD ledger — plan:` followed by the path), names the plan. The owner value is normalized to a project-relative path and compared as a string with the plan's project-relative path; no real path of the worktree copy is taken, because it never equals the main-checkout file: a relative value is the path relative to the worktree root (a worktree is a checkout of the same repository, so it is project-relative too), an absolute value inside the worktree root or the project root is made relative to that root, and an absolute value outside both stays absolute and is compared with the plan's absolute path (`posixpath.normpath` first). Ledger lines may carry a bullet prefix. Hashes must match `LEDGER_HASH` before they reach git; git is called as `git rev-list --end-of-options <base>..<head>`.
- Safety: patterns are limited to `PATTERN_MAX_LENGTH` and scanned lines are cut at `LINE_SCAN_LIMIT`; globs and the ledger `glob` must be relative without `..`; resolved paths (symlinks followed) must lie under the project root, or under a worktree root for the ledger; a profile that fails validation is skipped with a warning (`adapters[<name>]: <reason>`) and only commands that use adapters report it, so `read`, `save` of plain features and `report` keep working.
- Presets are data: the mattpocock preset sets `done: {"rule": "status", "statuses": ["resolved", "closed", "done"]}`, `exclude_status: ["wontfix"]` and `exclude_pattern: "^\\s*(?:\\*\\*)?Type:(?:\\*\\*)?\\s*(research|prototype|grilling|task)\\b"`.

Named constants (each defined once, in the named module): `HOURS_DECIMALS = 2` (`doc_text.py`, imported by [skills/estimate/estimation/features.py](skills/estimate/estimation/features.py) and [skills/estimate/estimation/doc_stats.py](skills/estimate/estimation/doc_stats.py)), `DEFAULT_BRANCH_NAMES = ("main", "master")` and `BRANCH_CANDIDATE_LIMIT = 200` ([skills/estimate/estimation/git_history.py](skills/estimate/estimation/git_history.py)), `LEDGER_HASH = ^[0-9a-f]{7,64}$` (`adapters/ledger.py`; the preset pattern uses the same bounds, which also admit SHA-256 hashes), `PATTERN_MAX_LENGTH = 200` (`profiles.py`), `LINE_SCAN_LIMIT = 2000` and `FENCE_MARKERS = ("```", "~~~")` (`adapters/markdown.py`), `TITLE_KEY_LENGTH = 60` (`adapters/profile_adapter.py`). The preset status lists are preset data, not code constants.

Feature file additions ([skills/estimate/feature.schema.json](skills/estimate/feature.schema.json)): `plan.taskHours` (optional object, unit key → number > 0), `plan.deliveredHours` (optional number > 0: the estimator's total for the work as delivered, used by the post-delivery re-size), `plan.hoursBasis` (optional `"hindsight"` only; absent means planned; `init` writes `hindsight`) and `sources.adapter` (optional string or null, a single value kept out of `SOURCE_KEYS`, which fills lists).

One total for `plan.estimatedHours`: `plan_total(task_hours: Mapping[str, float], unit_keys: Sequence[str]) -> float | None` in [skills/estimate/estimation/features.py](skills/estimate/estimation/features.py) only (`HOURS_DECIMALS` rounding): the sum over the unit keys the adapter reads now, `None` when any current unit lacks hours (like `_total`). `save` and `collect` both call it; `save` takes the unit keys from the adapter reading of the entry's documents (stored `taskHours` keys when no adapter reads them). An entry that gives `taskHours` together with a non-null `estimatedHours` is refused; a null `estimatedHours` (what `find-sets` plans carry for foreign sets and `init` passes through) is dropped. A `None` total clears a stored `plan.estimatedHours` for estimate-hours features.

`save` freeze rules: `plan.taskHours` merges per key; with the feature `in-progress` or `delivered` a key already stored is ignored with a warning (dedicated helper, `_ignore` cannot name a nested key) and an unknown key is added. A key whose unit title changed counts as an unknown key (and the old key leaves the total), so a renamed or inserted unit is re-estimated while the others keep their hours. `plan.deliveredHours` is written at the re-size step and frozen (ignored with a warning) once `updatedStoryPoints` is set, so the hours never drift from the SP derived from them. The total follows `storyPoints`: once the feature is `in-progress` or `delivered`, `plan.estimatedHours` is frozen too, so a new or renamed key is recorded in `plan.taskHours` but the total is not recomputed (the report's hours stay the hours the frozen SP came from). `collect` sets `plan.estimatedHours` through `plan_total` while the feature is `estimated` and names units without hours in `missing`; after the freeze it leaves the total alone.

`doc-stats` output gains `adapter`, `set` (the documents of the set), `units` (each with `id`, `key`, `title`, `done`, `hours`), `hoursSource` and `started` (a unit is done; the claimed-commit part of the signal reaches the feature through the stored status that `collect` writes). `completed` and `estimatedHours` keep their meaning (`Reading.completed`, `Reading.doc_hours`). Each `find-sets` set keeps `docs`, `planDoc`, `plan`, `delivered` and `missing` per set and gains `adapter` and `unitKeys` (so `init` can ask the estimator for hours per key without `doc-stats`). For a profile set `planDoc` is the plan document (superpowers) or the lowest-numbered ticket (mattpocock), `plan` is `{"phases": null, "tasks": <units>, "completed": <done units>, "estimatedHours": null}`, and `delivered` is redefined as every unit done and at least one unit (own-format sets keep every task ticked).

Flow in SKILL.md for an `estimate`-hours feature: `doc-stats` → one fresh sub-agent returns `{unit key: hours}` for units without hours (decimal hours, no ranges/days/T-shirt sizes, the whole unit including its tests; same rule as [skills/plan-maker/SKILL.md](skills/plan-maker/SKILL.md) step 4) → `save` with `plan.taskHours` → `anchor <estimatedHours>` gives the SP. The step is skipped when `doc-stats` shows `started` or the stored status is `in-progress` or `delivered`, so a frozen feature is not re-sized by the run. Post-delivery re-size (step 9) for these features: a second fresh sub-agent estimates the delivered work from the code and the feature's commits (it never sees the stored `taskHours`), `save` stores `plan.deliveredHours`, and `anchor <deliveredHours>` gives `updatedStoryPoints`. Own-format features keep `anchor <estimatedHours>`. `init` sizes with hindsight hours the same way (Task 4.1: the hours are saved first so one `plan_total` rule feeds `calculate` and `place`).

Work-started signal (features read through a profile): `collect` sets `in-progress` when any unit is done (the same `started` signal `doc-stats` shows), or when a claimed commit changes at least one file that is not one of the feature's documents (a commit that changes only the plan, spec or tickets never counts), and `delivered` when every unit is done and there is at least one unit. A stored `delivered` is never lowered by `collect` (a deleted ledger leaves unticked boxes). `_needs_resize` for these features is true when the stored status is `delivered` and `updatedStoryPoints` is absent, not when the live units say so. Own-format features keep today's tick-based rules.

---

## Task breakdown

Every task is test-first: write the listed tests, see them fail for the right reason, then implement until they pass.

### Phase 1 — Own the task parser

> **Releasable**: after Task 1.2, `estimate` runs with no `implement` skill installed, no file in `skills/estimate` (code, docs, tests) mentions `plan-progress.sh` except the parity test and the docstring of `task_section.py` that names its source, and every existing behavior is unchanged except the removed `--plan-progress` option, the reworded `doc-stats` messages for a missing or empty task section and the added `doc-stats` keys.

#### Task 1.1 — Python port of the task-section parser

- [x] **File**: [skills/estimate/estimation/task_section.py](skills/estimate/estimation/task_section.py), [skills/estimate/tests/fixtures/task_sections](skills/estimate/tests/fixtures/task_sections) with matching `*.expected` files
- **Estimate** · 3.0h
- **Depends on**: nothing
- **Tests (TDD)** — write first — [skills/estimate/tests/test_task_section.py](skills/estimate/tests/test_task_section.py):
  - Fixtures (new, committed; the implement tests build theirs from heredocs): a flat list, a phased list, an empty section, no section, indented boxes, boxes outside the section, `task breakdown` heading, a fenced sample inside the section. Each `*.expected` holds `PHASES=<n|>`, `TASKS=<n>`, `COMPLETED=<n>`, or `EMPTY_SECTION`, or `NO_SECTION`.
  - Unit: `test_flat_list_has_no_phases`, `test_phases_count_only_headings_with_tasks`, `test_checked_and_unchecked_boxes_count`, `test_task_and_task_breakdown_headings_are_recognized`, `test_no_section_returns_none`, `test_empty_section_has_no_tasks`, `test_indented_boxes_are_not_tasks`, `test_boxes_outside_the_section_are_ignored`, `test_fenced_boxes_count_like_the_script_does` (the port is exempt from fence skipping).
  - Golden: `test_matches_golden_counts_for_every_fixture` — the port against each `*.expected`.
  - Parity: `test_matches_plan_progress_script_on_every_fixture` — runs `bash skills/implement/scripts/plan-progress.sh --counts` on each fixture and compares; skipped when `skills/implement` is absent (the only place `plan-progress.sh` stays named).
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_task_section.py -v`
- **Description**:
  - `read_task_section(text: str) -> TaskSection | None`; `TaskSection(phases: int | None, tasks: tuple[Task, ...])`, `Task(title: str, done: bool)`.
  - Same rules as [skills/implement/scripts/task_section.awk](skills/implement/scripts/task_section.awk) and [skills/implement/scripts/plan-progress.sh](skills/implement/scripts/plan-progress.sh) `--counts`: the section is the lines under a level-2 heading equal (case-insensitive, trailing space trimmed) to `## task`, `## tasks` or `## task breakdown`; a task is a `- [ ]` or `- [x]`/`- [X]` line at column 0 (indented boxes do not count); a phase is a level-3 heading that has tasks; `phases` is None when the section has no level-3 heading; None when no section is recognized; a recognized section with no boxes returns `TaskSection(None, ())` (the script's `EMPTY_SECTION`, exit 3).
  - Named constants for the heading names and checkbox patterns.
- **Releasable**: after this task the parser exists and matches the shell script on every committed fixture.

#### Task 1.2 — Adapter registry and the `harness-goodies` adapter; drop `plan-progress.sh`

- [x] **File**: [skills/estimate/estimation/adapters/base.py](skills/estimate/estimation/adapters/base.py), [skills/estimate/estimation/adapters/harness_goodies.py](skills/estimate/estimation/adapters/harness_goodies.py), [`skills/estimate/estimation/adapters/__init__.py`](skills/estimate/estimation/adapters/__init__.py) of the package, [skills/estimate/estimation/doc_text.py](skills/estimate/estimation/doc_text.py), [skills/estimate/estimation/project.py](skills/estimate/estimation/project.py), [skills/estimate/estimation/doc_stats.py](skills/estimate/estimation/doc_stats.py), [skills/estimate/estimation/doc_sets.py](skills/estimate/estimation/doc_sets.py), [skills/estimate/estimation/cli.py](skills/estimate/estimation/cli.py), [skills/estimate/estimation/arguments.py](skills/estimate/estimation/arguments.py), [skills/estimate/estimation/commands.py](skills/estimate/estimation/commands.py), [skills/estimate/estimation/environment.py](skills/estimate/estimation/environment.py), [skills/estimate/SKILL.md](skills/estimate/SKILL.md), [skills/estimate/tests/test_collect.py](skills/estimate/tests/test_collect.py)
- **Estimate** · 6.0h
- **Depends on**: Task 1.1
- **Tests (TDD)** — write first — [skills/estimate/tests/test_doc_stats.py](skills/estimate/tests/test_doc_stats.py), [skills/estimate/tests/test_find_sets.py](skills/estimate/tests/test_find_sets.py), [skills/estimate/tests/test_collect.py](skills/estimate/tests/test_collect.py), [skills/estimate/tests/test_adapters.py](skills/estimate/tests/test_adapters.py):
  - Unit: update the existing tests (they expect `plan-progress.sh` messages and `--plan-progress`; their docstrings name the script); add `test_units_carry_ids_titles_and_done`, `test_unit_id_comes_from_the_task_heading`, `test_unit_hours_come_from_the_estimate_line_else_none`, `test_hours_attach_from_the_plan_maker_and_the_create_tasks_forms`, `test_hours_source_is_doc`, `test_empty_section_is_reported`, `test_any_markdown_file_falls_back_to_the_task_section`, `test_grouping_lives_in_the_adapter_and_doc_sets_only_aggregates`, `test_project_read_text` (in `test_adapters.py`), `test_create_tasks_units_in_one_phase_each_get_their_own_hours`, `test_doc_stats_started_is_true_when_a_task_is_ticked`, `test_find_sets_keeps_missing_lines_per_set`.
  - Integration (in `test_collect.py`): `test_collect_and_find_sets_work_without_the_implement_skill` — run from a skill folder copy that has no `../implement`.
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_doc_stats.py skills/estimate/tests/test_find_sets.py skills/estimate/tests/test_collect.py skills/estimate/tests/test_adapters.py -v && ! grep -rIl "plan-progress" skills/estimate | grep -v -e tests/test_task_section.py -e estimation/task_section.py`
- **Description**:
  - `base.py`: `HoursSource`, `Unit`, `Reading`, `FeatureSet`, `SetsResult`, `Project`, `RangeResolver`, `Adapter` as in Architecture. `__init__.py`: `Registry` with `adapter_for(path)`; here it holds only the fallback (profile adapters and `build_adapters` arrive in Task 2.3).
  - `doc_text.py`: `HOURS_LINE`, `HOURS_DECIMALS` and `link_target` move here from [skills/estimate/estimation/doc_stats.py](skills/estimate/estimation/doc_stats.py)/[skills/estimate/estimation/doc_sets.py](skills/estimate/estimation/doc_sets.py) (no re-export; every caller imports from the new module). [skills/estimate/estimation/project.py](skills/estimate/estimation/project.py) gains `read_text(path)` (tracking stays in `GitHistory.files`, which `_read_docs` already uses).
  - `harness_goodies.py`: `HarnessGoodiesAdapter` owns the grouping moved out of [skills/estimate/estimation/doc_sets.py](skills/estimate/estimation/doc_sets.py) (which becomes an aggregator; no import cycle) and `read()` uses `read_task_section` and the `HOURS_LINE` sum: `Reading.completed` and `Reading.doc_hours` carry today's whole-document `completed` and `estimatedHours` (the sum over every `HOURS_LINE` of the document, not over the units); units as in Architecture, `hours_source = HoursSource.DOC`, `plan_docs` = the one document. `sets()` keeps the per-set `missing` lines of today's grouping inside each `FeatureSet`.
  - `doc_stats()` returns the old keys plus `adapter`, `set`, `units` (list of `{"id","key","title","done","hours"}`), `hoursSource` and `started`; null counts and `missing` lines keep today's wording except the `plan-progress.sh` ones, which become `no task section (## Tasks, ## Task breakdown)` and `task section holds no tasks`.
  - Remove `PLAN_PROGRESS_FROM_SKILL`, the `--plan-progress` option, `Commands.plan_progress` and its plumbing. Move every other mention out of `skills/estimate`: SKILL.md (the `doc-stats` usage line and table row, which also documents the five new keys), the [skills/estimate/estimation/environment.py](skills/estimate/estimation/environment.py) module docstring, the test docstrings.
- **Releasable**: after this task no file in `skills/estimate` except the parity test and the `task_section.py` docstring names `plan-progress.sh` (the grep in the checkpoint), SKILL.md documents the new `doc-stats` keys, and existing behavior is unchanged except the removed `--plan-progress` option and the reworded task-section messages.

---

### Phase 2 — Profiles for superpowers and mattpocock

> **Releasable**: after Task 2.6, `find-sets` and `doc-stats` read both toolkits' documents.

#### Task 2.1 — Profile model, loader and user config

- [x] **File**: [skills/estimate/estimation/adapters/profiles.py](skills/estimate/estimation/adapters/profiles.py), [skills/estimate/estimation.schema.json](skills/estimate/estimation.schema.json), [skills/estimate/estimation/store.py](skills/estimate/estimation/store.py)
- **Estimate** · 3.0h
- **Depends on**: Task 1.2
- **Tests (TDD)** — write first — [skills/estimate/tests/test_profiles.py](skills/estimate/tests/test_profiles.py):
  - Unit: `test_user_profile_replaces_preset_of_same_name_in_place`, `test_bad_regex_skips_the_profile_with_a_warning_naming_profile_and_field`, `test_unknown_key_skips_the_profile`, `test_unknown_kind_by_or_rule_is_skipped`, `test_pattern_longer_than_the_cap_is_skipped`, `test_glob_with_dotdot_or_absolute_path_is_skipped`, `test_hours_key_is_refused`, `test_ledger_allowed_only_with_the_ledger_rule`, `test_exclude_status_and_exclude_pattern_are_accepted`, `test_missing_adapters_key_means_presets_only`, `test_profile_is_a_frozen_dataclass`, `test_store_load_returns_the_raw_adapters_without_validating_them`.
  - Integration: `test_estimation_json_with_adapters_passes_the_schema` (skipped when `check-jsonschema` is absent, like [skills/estimate/tests/test_schema.py](skills/estimate/tests/test_schema.py)).
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_profiles.py -v`
- **Description**:
  - `Profile` and its parts are frozen dataclasses with enums (`GroupBy`, `UnitKind`, `DoneRuleKind`); `load_profiles(preset_folder: str, user: list | None) -> LoadedProfiles(profiles: tuple[Profile, ...], warnings: tuple[str, ...])`: presets from `skills/estimate/adapters/*.json` sorted by name, user profiles after them; a user profile with a preset's `name` replaces it in place. A profile with unknown keys (including `hours`), bad regexes, over-long patterns, unknown `kind`/`by`/`rule` values or unsafe globs is skipped and adds the warning `adapters[<name>]: <reason>`; it never raises.
  - `estimation.schema.json`: optional `adapters` array of profile objects (`additionalProperties: false`, the keys of Architecture).
  - `store.load` returns the document's raw `adapters` (default none) without validating them; `empty_document` unchanged.
- **Releasable**: after this task a project can declare its own profile; nothing reads it yet.

#### Task 2.2 — Segment-aware globs, fence-aware scanner, adapter listing

- [x] **File**: [skills/estimate/estimation/adapters/globs.py](skills/estimate/estimation/adapters/globs.py), [skills/estimate/estimation/adapters/markdown.py](skills/estimate/estimation/adapters/markdown.py), [skills/estimate/estimation/doc_sets.py](skills/estimate/estimation/doc_sets.py)
- **Estimate** · 3.0h
- **Depends on**: Task 1.2
- **Tests (TDD)** — write first — [skills/estimate/tests/test_globs.py](skills/estimate/tests/test_globs.py), [skills/estimate/tests/test_markdown_scan.py](skills/estimate/tests/test_markdown_scan.py), [skills/estimate/tests/test_find_sets.py](skills/estimate/tests/test_find_sets.py):
  - Unit: `test_star_does_not_cross_a_slash`, `test_double_star_crosses_folders`, `test_dot_folders_match_literally`, `test_fenced_heading_and_box_lines_are_skipped`, `test_tilde_and_backtick_fences_are_skipped`, `test_unclosed_fence_skips_to_the_end`, `test_longer_outer_fence_is_not_closed_by_a_nested_shorter_one` (a four-backtick markdown block holding a three-backtick sample), `test_a_tilde_fence_is_not_closed_by_backticks`, `test_lines_longer_than_the_limit_are_cut`.
  - Integration (in `test_find_sets.py`, with a stub adapter that exposes only `roots()` and a trivial `sets`, passed through the `adapters` argument of the `doc_sets` listing function (Task 2.6 passes the registry's adapters there), since profile adapters arrive in Task 2.3; the presets are exercised in Task 2.6): `test_adapter_root_in_a_gitignored_folder_is_listed`, `test_adapter_root_in_a_hidden_folder_is_listed_outside_git`, `test_listing_never_leaves_the_project_root`.
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_globs.py skills/estimate/tests/test_markdown_scan.py skills/estimate/tests/test_find_sets.py -v`
- **Description**:
  - `Glob(glob: str)` with `fullmatch(path)`: segment-aware, `*`/`?` never match `/`, `**` matches any folders, no regex backtracking.
  - `markdown.py`: `scan(text) -> Scan` holding only lines outside fenced code blocks, with the line number, the `LINE_SCAN_LIMIT` cut and the line of an unclosed fence (reported as a `missing` line); a fence closes only on the same character with at least the opening length (`FENCE_MARKERS`, defined here). `task_section.py` does not use it.
  - The listing function of `doc_sets` gets an `adapters` argument (a sequence of objects with `roots()`, empty by default) and lists the `roots()` of each by reading the folder directly (dot-folders and git-ignored files included, paths confined to the project root) next to the existing `_listed`/`_walked` list used by the fallback.
- **Releasable**: after this task the helpers exist and the listing can reach hidden or ignored roots; no profile uses them yet.

#### Task 2.3 — Profile engine and registry: matching, grouping, units, done rules

- [x] **File**: [skills/estimate/estimation/adapters/profile_adapter.py](skills/estimate/estimation/adapters/profile_adapter.py), [`skills/estimate/estimation/adapters/__init__.py`](skills/estimate/estimation/adapters/__init__.py) of the package
- **Estimate** · 5.0h
- **Depends on**: Tasks 2.1, 2.2
- **Tests (TDD)** — write first — [skills/estimate/tests/test_profile_adapter.py](skills/estimate/tests/test_profile_adapter.py), [skills/estimate/tests/test_adapters.py](skills/estimate/tests/test_adapters.py) (synthetic profiles; the presets arrive in Task 2.5):
  - Unit (engine): `test_headings_units_done_only_when_all_boxes_ticked`, `test_heading_without_boxes_is_not_done`, `test_fenced_boxes_and_headings_are_ignored`, `test_files_units_id_from_number_prefix`, `test_ticket_without_number_prefix_uses_the_file_stem`, `test_status_resolved_closed_or_done_counts_as_done_bold_or_plain`, `test_wontfix_ticket_is_not_a_unit`, `test_path_grouping_joins_spec_and_tickets`, `test_group_without_a_spec_is_a_set_keyed_by_its_folder`, `test_tickets_matching_the_exclude_pattern_are_not_units_and_an_empty_group_is_dropped`, `test_a_spec_beside_excluded_tickets_still_forms_a_set`, `test_a_brief_cited_by_two_plans_is_not_a_plan_doc`, `test_header_link_joins_plan_to_spec`, `test_header_link_accepts_a_markdown_link`, `test_header_link_placeholder_or_none_is_skipped`, `test_header_link_resolves_relative_to_the_document_first`, `test_header_link_to_missing_spec_is_reported`, `test_header_link_target_outside_the_project_is_refused_with_a_missing_line`, `test_two_plans_citing_one_spec_give_two_sets_each_with_the_spec`, `test_glob_does_not_match_other_or_nested_folders`, `test_unit_key_is_the_normalized_title_and_survives_an_inserted_task`, `test_duplicate_titles_get_numbered_keys`, `test_line_scan_limit_cuts_long_lines`, `test_unreadable_document_is_a_missing_line_not_an_exception`, `test_hours_are_none_and_source_is_estimate`.
  - Unit (registry, in `test_adapters.py`): `test_registry_orders_presets_by_name_then_user_profiles`, `test_registry_falls_back_to_the_harness_goodies_adapter_for_unmatched_paths`, `test_a_profile_adapter_beats_the_harness_goodies_name_pattern` (`…-release-plan.md` and `issues/03-write-tasks.md` under synthetic globs), `test_path_matched_by_two_profiles_goes_to_the_first_and_is_reported`.
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_profile_adapter.py skills/estimate/tests/test_adapters.py -v`
- **Description**:
  - `ProfileAdapter(profile)` implements `Adapter` through the dispatch tables of Architecture (grouping, units, done: `boxes` and `status` here; Task 2.4 adds `ledger`), built from the `Profile` at load time. `matches(path)` uses `Glob` on the docs globs; `roots()` is the folder before the first wildcard of each glob.
  - `build_adapters` and `Registry` as in Architecture: presets sorted by name, user profiles after them, the fallback last.
  - `sets()` returns a `SetsResult` of `FeatureSet`s (grouping, header-link resolution with `link_target`; each set carries its own `missing` lines, the lines of no set stay in `SetsResult.missing`). `read()` returns the `Reading` with unit keys (normalized titles, duplicates numbered); every scan goes through `markdown.scan`.
  - `phases` None. Anything unreadable becomes a `missing` line, never an exception.
- **Releasable**: after this task the engine reads a profile's documents into a `Reading` and the registry orders profile adapters before the fallback (reachable from tests only).

#### Task 2.4 — Ledger progress and commit ranges across worktrees

- [x] **File**: [skills/estimate/estimation/adapters/ledger.py](skills/estimate/estimation/adapters/ledger.py), [skills/estimate/estimation/git_history.py](skills/estimate/estimation/git_history.py), [skills/estimate/estimation/adapters/profile_adapter.py](skills/estimate/estimation/adapters/profile_adapter.py), [skills/estimate/tests/fixtures/ledger/progress.md](skills/estimate/tests/fixtures/ledger/progress.md)
- **Estimate** · 5.0h
- **Depends on**: Task 2.3
- **Tests (TDD)** — write first — [skills/estimate/tests/test_ledger.py](skills/estimate/tests/test_ledger.py):
  - Unit: `test_ledger_line_gives_unit_and_range`, `test_review_clean_and_parked_suffixes_match`, `test_a_bullet_prefix_on_a_ledger_line_still_matches`, `test_non_complete_lines_are_ignored`, `test_non_hex_or_overlong_hash_is_rejected`, `test_sha256_length_hashes_are_accepted`, `test_fenced_lines_in_a_ledger_are_ignored`, `test_ledger_of_another_plan_is_not_used` (collision-suffixed folder), `test_plan_path_marker_and_first_line_match_in_absolute_and_relative_forms` (marker relative to the worktree root, absolute inside the project or worktree root, first line after `# SDD ledger — plan:`; compared as project-relative strings, the worktree copy is never realpath'ed), `test_ledger_symlink_pointing_outside_the_worktree_is_ignored`, `test_missing_ledger_is_silent`, `test_unreadable_range_is_a_missing_line_not_an_exception`, `test_id_matches_the_ledger_and_key_matches_the_hours`.
  - Integration (temp repo): `test_range_expands_to_full_hashes_and_excludes_the_base`, `test_base_in_the_fixture_is_the_commit_before_the_task` (pins the upstream meaning), `test_unknown_hash_is_reported_not_raised_by_the_adapter`, `test_ledger_in_another_worktree_is_found_from_the_main_checkout`, `test_ledger_complete_marks_unit_done_even_with_unticked_plan`, `test_commits_after_the_last_head_are_candidates_not_claims`, `test_range_call_uses_end_of_options`, `test_held_keeps_hashes_of_an_unmerged_worktree_branch_and_a_remote_tracking_ref_and_rejects_unreferenced_ones`, `test_held_runs_one_rev_list_for_any_number_of_hashes`, `test_in_place_ledger_in_the_main_checkout_is_found`, `test_outside_git_the_ledger_marks_units_done_and_skips_ranges_without_crashing`.
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_ledger.py -v`
- **Description**:
  - `read_ledger(text: str, pattern: str) -> dict[str, tuple[str, str]]`: unit id → (base, head) from lines matching the profile's ledger pattern, hashes validated against `LEDGER_HASH`.
  - `GitHistory.worktree_roots() -> list[str]` (`git worktree list --porcelain`), `GitHistory.range(base, head) -> list[str]` (full hashes of `git rev-list --reverse --end-of-options <base>..<head>`; an unknown hash raises `EstimateError`), `GitHistory.head_of(root) -> str`, `GitHistory.held(hashes) -> set[str]` (one `git rev-list --branches --remotes --end-of-options <every worktree HEAD>` whose output is intersected with the hashes: the hashes contained in any worktree HEAD, local branch or remote-tracking ref, no subprocess per hash or ref); `GitHistory` satisfies `RangeResolver`.
  - `done_by_ledger` in the dispatch table: for each worktree root expand the ledger glob (real paths under the worktree root), keep the ledger whose `plan-path` marker or first line names this plan (Architecture: normalized to project-relative, compared as strings); outside git (`project.in_git` false) the ledger still marks units done but the ranges are skipped, never resolved; a unit with a ledger line is `done`; `Reading.commits` is the union of the ranges; `Reading.candidates` are the commits from the last range head to the HEAD of the ledger's worktree; a missing ledger is silent (it is deleted by design), an unreadable range is a `missing` line. Ledger matching uses the unit `id`, hours use the `key`.
- **Releasable**: after this task superpowers delivery and commit ranges are read from the ledger while any worktree holds it (reachable from tests; wired in Task 2.6).

#### Task 2.5 — Presets `superpowers` and `mattpocock`

- [x] **File**: [skills/estimate/adapters/superpowers.json](skills/estimate/adapters/superpowers.json), [skills/estimate/adapters/mattpocock.json](skills/estimate/adapters/mattpocock.json), [skills/estimate/tests/fixtures/superpowers](skills/estimate/tests/fixtures/superpowers), [skills/estimate/tests/fixtures/mattpocock](skills/estimate/tests/fixtures/mattpocock)
- **Estimate** · 3.0h
- **Depends on**: Tasks 2.3, 2.4
- **Tests (TDD)** — write first — [skills/estimate/tests/test_presets.py](skills/estimate/tests/test_presets.py):
  - Unit: `test_superpowers_plan_yields_one_unit_per_task_heading`, `test_superpowers_fenced_markdown_sample_adds_no_unit`, `test_superpowers_spec_and_plan_form_one_set`, `test_superpowers_files_lists_become_related_files`, `test_mattpocock_folder_forms_one_set_with_a_unit_per_ticket`, `test_mattpocock_spec_less_folder_is_still_a_feature`, `test_mattpocock_wayfinder_tickets_are_not_units_and_a_spec_beside_them_still_forms_a_feature`, `test_mattpocock_resolved_closed_and_done_tickets_count_as_closed`, `test_presets_never_claim_each_others_paths`, `test_presets_win_over_the_harness_goodies_name_pattern` (`…-release-plan.md` in the superpowers folder and `issues/03-write-tasks.md` in a `.scratch` folder), `test_every_preset_loads_and_builds_its_adapter`.
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_presets.py -v`
- **Description**:
  - superpowers preset exactly as in Architecture; mattpocock: docs `{"kind":"brief","glob":".scratch/*/spec.md"}`, `{"kind":"plan","glob":".scratch/*/issues/*.md"}`, `group` `{"by":"path","pattern":"^(\\.scratch/[^/]+)/"}`, `units` `{"kind":"files","doc":"plan","exclude_status":["wontfix"],"exclude_pattern":"<the wayfinder pattern of Architecture>"}`, `done` `{"rule":"status","statuses":["resolved","closed","done"]}`.
  - Fixtures are copies of the documented formats ([writing-plans](https://github.com/obra/superpowers/blob/main/skills/writing-plans/SKILL.md), [to-tickets](https://github.com/mattpocock/skills/blob/main/skills/engineering/to-tickets/SKILL.md) local template, the wayfinder ticket shape of [issue-tracker-local](https://github.com/mattpocock/skills/blob/main/skills/engineering/setup-matt-pocock-skills/issue-tracker-local.md)), not invented shapes, including a plan with a fenced markdown sample.
- **Releasable**: after this task the presets exist, load and read their fixtures through the engine and the ledger; they reach `find-sets`/`doc-stats` in Task 2.6.

#### Task 2.6 — Command wiring: `find-sets` and `doc-stats` through all adapters

- [x] **File**: [skills/estimate/estimation/adapters/reader.py](skills/estimate/estimation/adapters/reader.py), [skills/estimate/estimation/doc_sets.py](skills/estimate/estimation/doc_sets.py), [skills/estimate/estimation/doc_stats.py](skills/estimate/estimation/doc_stats.py), [skills/estimate/estimation/commands.py](skills/estimate/estimation/commands.py), [skills/estimate/estimation/cli.py](skills/estimate/estimation/cli.py)
- **Estimate** · 3.0h
- **Depends on**: Task 2.5
- **Tests (TDD)** — write first — [skills/estimate/tests/test_find_sets.py](skills/estimate/tests/test_find_sets.py), [skills/estimate/tests/test_doc_stats.py](skills/estimate/tests/test_doc_stats.py), [skills/estimate/tests/test_profiles.py](skills/estimate/tests/test_profiles.py):
  - Unit: `test_find_sets_lists_superpowers_and_mattpocock_and_own_sets_together`, `test_each_set_names_its_adapter_delivered_and_unit_keys`, `test_profile_set_plan_doc_and_plan_counts`, `test_find_sets_keeps_missing_lines_per_set_for_profile_sets`, `test_started_flag_follows_done_units`, `test_delivered_when_every_unit_is_done_and_there_is_one`, `test_gitignored_scratch_is_listed_through_the_mattpocock_preset`, `test_doc_stats_of_a_ticket_reads_the_whole_set`, `test_doc_stats_of_an_own_format_brief_still_reads_only_that_document`, `test_fallback_never_receives_a_path_a_profile_matches`, `test_user_profile_in_estimation_json_changes_find_sets`, `test_user_profile_wins_over_the_harness_goodies_pattern`, `test_bad_user_profile_warns_and_presets_still_work`, `test_read_save_of_a_plain_feature_and_report_work_with_a_bad_profile`, `test_no_command_writes_a_foreign_document` (byte-compare the fixtures before and after `find-sets`, `doc-stats`).
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_find_sets.py skills/estimate/tests/test_doc_stats.py skills/estimate/tests/test_profiles.py -v`
- **Description**:
  - `AdapterReader` loads the user profiles from the store, builds the `Registry` with `build_adapters` (Task 2.3) and carries the profile warnings into the output of adapter-using commands; [skills/estimate/estimation/cli.py](skills/estimate/estimation/cli.py) passes it the skill folder and the project.
  - `doc_sets` hands each path to the first profile adapter that matches and only the rest to the fallback, aggregates the `SetsResult`s; each set also gets `adapter`, `delivered` (every unit done and at least one unit) and `unitKeys`. A path matched by two profiles goes to the first in registry order and adds a `missing` line.
  - `AdapterReader.read_set(path) -> (adapter name, Reading)` is the one way to read a set: it picks the adapter by `Registry.adapter_for` (harness-goodies fallback for any `.md`) and, for a profile adapter, reads the whole set whichever document of it is given, for the harness-goodies format the one document. `doc_stats` calls `read_set` (replacing its Task 1.2 direct `adapter_for` call) and returns the extended output including `started`.
- **Releasable**: after this task `find-sets` and `doc-stats` list and read superpowers and mattpocock work and honor user profiles; a bad profile only warns.

---

### Phase 3 — Hours and evidence in the feature file

> **Releasable**: after Task 3.3, `collect` runs end to end on a superpowers or mattpocock feature.

#### Task 3.1 — `plan.taskHours`, `plan.deliveredHours`, `plan.hoursBasis` and `sources.adapter`: schema and save rules

- [x] **File**: [skills/estimate/feature.schema.json](skills/estimate/feature.schema.json), [skills/estimate/estimation/features.py](skills/estimate/estimation/features.py), [skills/estimate/estimation/store.py](skills/estimate/estimation/store.py), [skills/estimate/estimation/commands.py](skills/estimate/estimation/commands.py)
- **Estimate** · 4.0h
- **Depends on**: Tasks 1.2, 2.6 (`save` takes the unit keys through `AdapterReader.read_set`; [skills/estimate/estimation/store.py](skills/estimate/estimation/store.py) was last edited by Task 2.1, which Task 2.6 follows, so the edits are ordered)
- **Tests (TDD)** — write first — [skills/estimate/tests/test_save.py](skills/estimate/tests/test_save.py), [skills/estimate/tests/test_schema.py](skills/estimate/tests/test_schema.py):
  - Unit: `test_task_hours_merge_per_key`, `test_total_is_the_sum_over_the_current_unit_keys`, `test_save_totals_over_the_unit_keys_the_adapter_reads`, `test_total_is_none_when_a_current_unit_has_no_hours_and_clears_the_stored_value`, `test_removed_unit_hours_leave_the_total`, `test_in_progress_feature_keeps_stored_hours_and_takes_new_keys`, `test_delivered_feature_ignores_stored_keys_with_a_named_warning`, `test_mixed_batch_of_stored_and_new_keys_applies_only_the_new`, `test_renamed_unit_is_a_new_key_and_the_old_key_leaves_the_total`, `test_entry_with_a_non_null_estimated_hours_and_task_hours_is_refused`, `test_null_estimated_hours_with_task_hours_is_dropped`, `test_zero_negative_or_non_numeric_hours_are_refused`, `test_estimated_hours_stays_frozen_but_new_keys_are_recorded_after_the_freeze`, `test_empty_key_or_non_object_task_hours_is_refused`, `test_delivered_hours_can_be_rewritten_before_the_resize`, `test_delivered_hours_is_ignored_with_a_warning_once_updated_story_points_is_set`, `test_hours_basis_accepts_only_hindsight`, `test_adapter_is_not_in_source_lists_and_load_does_not_write_an_empty_list`, `test_feature_without_the_new_keys_still_validates`.
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_save.py skills/estimate/tests/test_schema.py -v`
- **Description**:
  - Schema: `plan.taskHours` object (`additionalProperties`: number > 0), `plan.deliveredHours` number > 0, `plan.hoursBasis` enum (`hindsight`), `sources.adapter` string or null; all optional.
  - [skills/estimate/estimation/features.py](skills/estimate/estimation/features.py): `PLAN_KEYS` unchanged; new `TASK_HOURS_KEY`, `DELIVERED_HOURS_KEY`, `HOURS_BASIS_KEY`; `HOURS_DECIMALS` imported from `doc_text.py`; `plan_total(task_hours, unit_keys)` as in Architecture (its only home); `check_entry_shape` refuses non-object `taskHours`, non-positive or non-numeric values, empty keys and an entry with `taskHours` and a non-null `estimatedHours`. `merge_plan` merges `taskHours` per key and drops a null `estimatedHours` that comes with `taskHours`. In `Upsert.apply`, when the feature is in `FROZEN_STATUSES` a stored key is ignored through a dedicated helper `_warn_frozen_hours` (`_ignore` prints `feature[key]` and cannot name a nested key) with `taskHours <key> ignored for '<name>': frozen since the feature is <status>`; a new key is added; `deliveredHours` is ignored with a warning once `updatedStoryPoints` is set. `plan.estimatedHours` = `plan_total` over the unit keys the adapter reads (stored keys when no adapter reads the entry's documents) while the feature is `estimated`; once it is `in-progress` or `delivered` the total is frozen with `storyPoints`. `sources.adapter` is replaced when given and is handled as a single value, outside `SOURCE_KEYS` (which fills lists in [skills/estimate/estimation/store.py](skills/estimate/estimation/store.py) and `features.py`); `new_feature` leaves it absent. [skills/estimate/estimation/commands.py](skills/estimate/estimation/commands.py) passes the unit keys from `AdapterReader.read_set` to `save`.
- **Releasable**: after this task `save` stores estimator hours, freezes them and keeps one total rule.

#### Task 3.2 — `collect` reads through adapters

- [x] **File**: [skills/estimate/estimation/commands.py](skills/estimate/estimation/commands.py), [skills/estimate/estimation/progress.py](skills/estimate/estimation/progress.py), [skills/estimate/estimation/adapters/reader.py](skills/estimate/estimation/adapters/reader.py)
- **Estimate** · 5.0h
- **Depends on**: Tasks 2.6, 3.1
- **Tests (TDD)** — write first — [skills/estimate/tests/test_collect.py](skills/estimate/tests/test_collect.py), [skills/estimate/tests/test_progress.py](skills/estimate/tests/test_progress.py):
  - Integration (`test_collect.py`): `test_superpowers_feature_goes_in_progress_then_delivered_from_ledger_lines`, `test_mattpocock_feature_stays_delivered_only_after_tickets_are_closed`, `test_mattpocock_new_ticket_joins_the_feature`, `test_collect_finds_the_feature_through_a_sibling_document` (a new ticket not yet listed in `sources.docs` finds the feature through `_plan_owner`'s set lookup, no duplicate feature), `test_removed_unit_hours_leave_the_total`, `test_units_without_hours_are_named_in_missing_and_the_total_is_null`, `test_own_format_feature_is_unchanged`, `test_collect_save_collect_gives_one_total`, `test_stored_delivered_status_survives_the_ledger_deletion`, `test_collect_leaves_estimated_hours_alone_after_the_freeze`, `test_a_spec_shared_by_two_plans_does_not_make_the_owner_ambiguous`, `test_a_brief_only_argument_matching_two_features_is_reported_not_guessed`.
  - Unit (`test_progress.py`, pure functions): `test_a_done_unit_moves_a_profile_feature_to_in_progress`, `test_every_unit_done_gives_delivered`, `test_stored_delivered_is_not_lowered`, `test_resize_is_needed_when_stored_status_is_delivered_and_no_updated_story_points`, `test_resize_is_not_asked_again_once_updated_story_points_is_set`, `test_resize_still_fires_when_the_ledger_is_gone_and_boxes_are_unticked`, `test_own_format_status_and_resize_rules_are_unchanged`.
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_collect.py skills/estimate/tests/test_progress.py -v`
- **Description**:
  - `collect(doc, …)` replaces its `doc_stats` call with `AdapterReader.read_set(doc)`, so `Commands` stays thin. `sources.docs` gains the set's documents (union, new tickets appear); `sources.adapter` is saved. `_plan_owner` matches the feature by the set's plan documents (`Reading.plan_docs`) first and never by a `brief`, because a header-link brief can be shared by several features; a brief-only argument finds the feature only when exactly one lists it, else the run names the ambiguity. A new ticket thus joins its feature instead of creating one.
  - `merge_plan` gets `phases`, `tasks = len(units)`, and for `HoursSource.DOC` `Reading.doc_hours`. For `ESTIMATE` while the feature is `estimated`: `plan.estimatedHours = plan_total(stored taskHours, current unit keys)` (null when any current unit lacks hours, which clears the stored value); each unit without hours adds `unit <key> has no hours` to `missing`.
  - `progress.py` (new, pure functions; [skills/estimate/estimation/commands.py](skills/estimate/estimation/commands.py) keeps its wiring): `next_status` and `needs_resize` implement the signals of Architecture. This task wires the done-unit part; Task 3.3 adds the claimed-commit part. Own-format features keep the existing tick-based `_set_status`/`_needs_resize` behavior.
- **Releasable**: after this task counts and hours follow the adapter for all three toolkits, and status follows the done-unit signal; the claimed-commit start signal (and so the freeze for branch work without a done unit) arrives in Task 3.3.

#### Task 3.3 — Commit and file evidence from adapters

- [x] **File**: [skills/estimate/estimation/commands.py](skills/estimate/estimation/commands.py), [skills/estimate/estimation/evidence.py](skills/estimate/estimation/evidence.py), [skills/estimate/estimation/git_history.py](skills/estimate/estimation/git_history.py), [skills/estimate/estimation/progress.py](skills/estimate/estimation/progress.py), [skills/estimate/estimation/adapters/reader.py](skills/estimate/estimation/adapters/reader.py)
- **Estimate** · 5.0h
- **Depends on**: Task 3.2
- **Tests (TDD)** — write first — [skills/estimate/tests/test_collect.py](skills/estimate/tests/test_collect.py), [skills/estimate/tests/test_git_stats.py](skills/estimate/tests/test_git_stats.py), [skills/estimate/tests/test_progress.py](skills/estimate/tests/test_progress.py):
  - Integration: `test_ledger_commits_are_claimed_and_stay_after_ledger_deleted`, `test_unmerged_worktree_branch_commits_are_kept_when_collecting_from_the_main_checkout`, `test_ledger_commits_of_a_squash_merged_deleted_branch_are_dropped_and_named_in_missing`, `test_final_review_commits_after_the_last_range_are_candidates`, `test_plan_files_become_related_files_and_candidates`, `test_branch_commits_are_candidates_until_claimed`, `test_commits_on_the_default_branch_are_not_branch_candidates`, `test_head_on_the_default_branch_gives_no_branch_candidates`, `test_no_default_branch_is_reported`, `test_candidate_limit_keeps_the_newest`, `test_branch_candidates_only_for_estimate_hours_features_and_only_in_collect`, `test_git_stats_drops_and_names_unreachable_ledger_hashes_instead_of_raising`, `test_git_stats_takes_ledger_commits_but_no_files_and_no_branch_flood`, `test_own_format_collect_and_git_stats_are_unchanged`, `test_held_commits_appear_in_found_lines_authored_times_and_candidates`, `test_unpushed_commits_on_the_default_branch_are_not_candidates`, `test_commit_held_only_by_a_remote_tracking_ref_is_kept`.
  - Unit (`test_progress.py`): `test_planning_only_commits_do_not_start_a_profile_feature`, `test_a_claimed_commit_outside_the_documents_marks_a_profile_feature_in_progress`.
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_collect.py skills/estimate/tests/test_git_stats.py skills/estimate/tests/test_progress.py -v`
- **Description**:
  - Ledger commits (`Reading.commits`) join the feature's recorded commits: `FeatureClaim` gets a `ledger` tuple (given by an adapter, never an argument error) next to `commits`. `feature_commits` counts a given or ledger hash when it is reachable from HEAD or `GitHistory.held` finds it in any worktree HEAD, local branch or remote-tracking ref, and loads the `Commit` records of the held hashes through `GitHistory.changes(hashes)` (the existing per-hash loader), so `found`, lines, authored times and the candidate window include them: a ledger of an unmerged worktree branch survives a run from the main checkout and stays in `sources.commits` after the ledger's deletion. When the project is not in git the ledger ranges are skipped and nothing is loaded. A hash no ref holds is dropped and named (existing `DROPPED_COMMITS` line, see Known limitations) in `collect` and in `git-stats`; only a hash passed as an argument still raises. `Reading.candidates` (final-review window) join the candidates.
  - `Reading.files` (plan `Files:` lists; `:123-145` suffix stripped) are merged into `sources.files` by `_read_docs` when `GitHistory.files` lists them and they are not a document, and become candidates in `collect` only, with `files_since` = the feature's start; `git-stats` takes the adapter's `commits` only (no `files`, so no `files_since` is needed there).
  - `GitHistory.branch_commits(since) -> list[Commit]`: commits reachable from HEAD and not from the default branch (the `refs/remotes/origin/HEAD` target, else the first of `DEFAULT_BRANCH_NAMES` that exists), authored at or after `since`, newest `BRANCH_CANDIDATE_LIMIT` kept; empty when HEAD is on the default branch, decided by comparing HEAD's symbolic ref name (`git symbolic-ref --short HEAD`) with the default branch's name, so unpushed commits on a local `main` ahead of `origin/main` are not candidates; a detached HEAD is off the default branch. Only `collect` for its target estimate-hours feature passes `branch_since` to `feature_commits` (the shared function `git-stats`/`init` also use); the others never get branch candidates. The existing judge accepts or rejects them (SKILL step 8). No default branch resolvable: no candidates and `missing` gets `no default branch: branch commits are not candidates`.
  - `progress.py` gets the claimed-commit part of the work-started signal: a claimed commit counts only when it changes a file outside the feature's documents (`GitHistory` already lists the files of a commit).
  - Candidate rules otherwise unchanged; "never assign by hand" stays: an adapter or a checker's `--accept` is the only source.
- **Releasable**: after this task superpowers commits, lines and sessions are collected; mattpocock commits when the work is on a branch and the judge accepts them.

---

### Phase 4 — Flow, triggers, verification

#### Task 4.1 — SKILL.md flow for estimator hours

- [x] **File**: [skills/estimate/SKILL.md](skills/estimate/SKILL.md), [skills/estimate/tests/test_skill_doc.py](skills/estimate/tests/test_skill_doc.py)
- **Estimate** · 3.0h
- **Depends on**: Task 3.3
- **Tests (TDD)** — write first, like Task 4.2 — [skills/estimate/tests/test_skill_doc.py](skills/estimate/tests/test_skill_doc.py): `test_skill_md_documents_the_estimator_hours_flow` fails until SKILL.md names `taskHours`, `deliveredHours`, `hoursBasis`, `unitKeys`, `started`, `adapters` and the hours sub-agent step, and `test_skill_md_links_resolve` checks that every relative link of SKILL.md exists. It proves the text, not that an agent follows it; the scripted behavior is covered by Tasks 1.1–3.3 and 4.3.
- **Description**:
  - Document `save`'s `plan.taskHours`, `plan.deliveredHours`, `plan.hoursBasis` and `sources.adapter`, `find-sets` `adapter`/`delivered`/`unitKeys`, `collect`'s adapter behavior, the work-started signal and the `adapters` key of `estimation.json` (the `doc-stats` keys were documented in Task 1.2).
  - `/estimate <file.md>`: step 3 finds an existing feature through any document of the set (so a new ticket joins its feature). New step after `doc-stats`: when `hoursSource` is `estimate` and units lack hours, start one fresh sub-agent that reads the set's documents and the code and returns `{unit key: hours}` for those units (decimal hours, no ranges, days or T-shirt sizes; the whole unit including tests); it never saves. Then `save` with `plan.taskHours`, then "Find the size" step 1 uses `plan.estimatedHours`. The sub-agent step is skipped when `doc-stats` shows `started` or the stored status is `in-progress` or `delivered`; frozen features only get hours for new unit keys, and their total stays frozen. When the run happens inside a linked worktree (`git rev-parse --git-dir` differs from `--git-common-dir`), the commands run from the main checkout (the first entry of `git worktree list --porcelain`) because the project root comes from the current directory, while `--session-dir` stays the folder the agent ran in.
  - Post-delivery re-size (step 9) for `estimate`-hours features: a second fresh sub-agent estimates the delivered work (it does not see the stored `taskHours`), `save` stores `plan.deliveredHours`, `anchor <deliveredHours>` gives `updatedStoryPoints`.
  - `init`: there is no `init` command; the flow is `find-sets` (a set with `delivered` true is covered, the others are named as skipped in the output) → `git-stats` → per-feature sub-agent, which also returns `taskHours` keyed by the set's `unitKeys` for `estimate`-hours features → a hours save per such feature, `{name, description, effort, plan: {taskHours, hoursBasis: "hindsight"}, sources.docs}` with no SP, so `save` computes `plan.estimatedHours` through `plan_total` (the one rule) and `read` shows it → the existing `calculate`/`place` steps take that stored `plan.estimatedHours` as the card's hours (anchor on: `anchor <estimatedHours>`) → the final `save` with the `find-sets` plan minus its null `estimatedHours`, the sized `updatedStoryPoints` and `plan.hoursBasis: "hindsight"`.
  - mattpocock: a feature without `spec.md` is still a set; the trigger and the flow use any ticket path of the feature.
  - SKILL.md frontmatter description keeps its trigger words and adds "also for documents of superpowers and mattpocock/skills".
- **Releasable**: after this task SKILL.md describes the flow for both toolkits; the behavior it drives is proven by Tasks 1.1–3.3 and 4.3.
- **Checkpoint**: `python3 -m pytest skills/estimate/tests/test_skill_doc.py -v` (written first; a presence and link check, see Tests)

#### Task 4.2 — Trigger snippets per toolkit

- [x] **File**: [skills/estimate/integrations/superpowers.md](skills/estimate/integrations/superpowers.md), [skills/estimate/integrations/mattpocock.md](skills/estimate/integrations/mattpocock.md), [skills/estimate/tests/test_presets.py](skills/estimate/tests/test_presets.py)
- **Estimate** · 2.0h
- **Depends on**: Task 4.1
- **Tests (TDD)**: only the path check is a test — documentation otherwise. The checkpoint test is written first and fails until the files exist.
- **Description**:
  - Each file: what is recognized, an AGENTS.md/CLAUDE.md snippet to paste, and when `/estimate` runs.
  - superpowers: after the plan is saved (`/estimate <plan>`), and when execution ends, before the SDD workspace is deleted (`/estimate <plan>` again so the ledger is captured), always from the main checkout, never from inside the worktree (the ledger is found through the worktree list): the snippet tells the agent to `cd` to the first entry of `git worktree list --porcelain` before running `/estimate`, because the project root comes from the current directory, and to keep `--session-dir` at the folder the agent ran in so its sessions still match. Uses superpowers' documented rule that user preferences override defaults.
  - mattpocock: after `/to-tickets` (`/estimate .scratch/<slug>/spec.md`, or any ticket path when the tickets came from the conversation and there is no `spec.md`), and after each ticket's `implement` plus the close (tick the boxes or set `Status:` to `resolved`, `closed` or `done`; plain `implement` never does) (`/estimate .scratch/<slug>/issues/<NN>-<slug>.md`). With `implement-spec`: once on the integration branch after the merge.
  - SKILL.md links them under a short "Other skill sets" section.
- **Releasable**: after this task users know how to wire the trigger.
- **Checkpoint**: `python3 -m pytest skills/estimate/tests/test_presets.py -k integration_snippet -v` — `test_integration_snippet_paths_match_the_presets` (added to `test_presets.py`, written first) reads each snippet's quoted paths and fails when one matches none of the preset globs (`Glob`); it proves the paths only, not the prose.

#### Task 4.3 — Scripted end-to-end dry run

- [x] **File**: [skills/estimate/tests/test_toolkit_dry_run.py](skills/estimate/tests/test_toolkit_dry_run.py)
- **Estimate** · 2.0h
- **Depends on**: Task 3.3
- **Tests (TDD)** — write first — the test file is the task:
  - Integration: `test_superpowers_layout_with_a_worktree_ledger_runs_doc_stats_save_anchor_collect_find_sets_report` (temp repo, plan + spec, a worktree holding a ledger, run from the main checkout), `test_mattpocock_scratch_feature_runs_the_same_commands`, `test_init_flow_find_sets_git_stats_save_covers_a_delivered_foreign_feature_and_flags_the_undelivered_ones` (the `init` agent flow, scripted: delivered sets are saved with `hoursBasis: "hindsight"`, a set with `delivered` false is only flagged), `test_sessions_and_usage_are_collected_for_a_foreign_feature`, `test_report_includes_a_foreign_feature_and_its_accuracy_row`, `test_init_flow_saves_hours_first_so_calculate_and_place_see_them` (scripted: the hours save stores `plan.estimatedHours`, `read` shows it, the anchor gives `updatedStoryPoints`), `test_resize_flow_saves_delivered_hours_then_anchor_gives_updated_story_points` (scripted: `save` `deliveredHours` → `anchor <deliveredHours>` → `save` `updatedStoryPoints`), `test_no_command_writes_a_foreign_document_after_collect_save_git_stats_and_report` (byte-compare the fixtures after every command of the dry run, not only `find-sets`/`doc-stats`).
  - Checkpoint: `python3 -m pytest skills/estimate/tests/test_toolkit_dry_run.py -v`
- **Description**:
  - Build the layouts in a temp git repo (no network) from the Task 2.4/2.5 fixtures and drive the real commands with the real adapters: `doc-stats`, `save` with `taskHours`, `anchor`, `collect`, `find-sets`, `git-stats`, `report`.
- **Releasable**: after this task the whole flow is proven by a repeatable test.

#### Task 4.4 — Final verification & documentation update

- [x] **File**: N/A (agent task)
- **Estimate** · 3.0h
- **Depends on**: all prior tasks
- **Tests (TDD)**: N/A — a verification and documentation task: its checkpoints (the coverage run, the link check and the acceptance criteria below) are the verification, and the behavior it documents is tested first in Tasks 1.1–4.3.
- **Description**:
  - Spawn an agent to discover all documentation (README, handouts [handout/skill-estimate.html](handout/skill-estimate.html) and [handout/skill-estimate-hu.html](handout/skill-estimate-hu.html), release notes) and update every file the delivered changes affect.
  - Run the whole `skills/estimate` suite with coverage of the touched modules. The repo has no coverage tooling and no development-dependency file, so `pytest-cov` is a development dependency documented here (`python3 -m pip install pytest-cov`). `--cov-fail-under` checks the aggregate only; the per-module reading is the `Cover` column of `--cov-report=term-missing`, every touched module at least 85%.
  - Verify every file reference in this plan is a markdown link to an existing path (new files exempt). Links are written and checked relative to the repository root (the plan-maker convention for this plan's own links), not relative to `docs/plans/`.
- **Releasable**: after this task the feature is verified and documented.
- **Acceptance criteria** (must all pass):
  - Runtime code and docs of `skills/estimate` have no reference to `plan-progress.sh` or `--plan-progress` (the parity test and the `task_section.py` docstring are the allowed mentions, checked by the grep of Task 1.2) and the skill runs with no `implement` skill installed.
  - `find-sets` lists superpowers and mattpocock features (including a git-ignored `.scratch`); `doc-stats` returns units with ids, keys and done flags for both; wayfinder tickets (a `Type:` line) are not units, a `spec.md` beside them still forms a feature of the remaining tickets, and a spec-less ticket folder is a feature.
  - A user profile in `estimation.json` changes `find-sets`; a bad profile is skipped with a warning and does not block `read`, `save` or `report` (Task 2.6).
  - A superpowers feature with a ledger in any worktree, collected from the main checkout, shows `delivered` after the last `Task N: complete`, keeps its commits in `sources.commits` after the ledger is deleted and `collect` runs again (while any worktree or branch holds them, including an unmerged worktree branch), and lists final-review commits as candidates.
  - A profile feature stays `estimated` until work starts (a done unit, or a claimed commit that changes a file outside the planning documents; planning-only commits never start it), then freezes; a mattpocock feature is `delivered` only after every ticket is closed (`Status:` `resolved`, `closed` or `done`) or has all its boxes ticked.
  - Estimator hours saved as `plan.taskHours` give `plan.estimatedHours` (one rule, `plan_total` in [skills/estimate/estimation/features.py](skills/estimate/estimation/features.py), used by `save` and `collect`) and an SP through `anchor`; stored hours ignore edits once the feature is `in-progress`, and `plan.estimatedHours` is frozen with `storyPoints` (new or renamed keys are recorded without changing the total); the re-size (asked once the stored status is `delivered` and `updatedStoryPoints` is absent) stores `plan.deliveredHours` and `updatedStoryPoints` comes from it; `deliveredHours` is frozen after that.
  - The `init` flow (`find-sets` → `git-stats` → hours `save` → `calculate`/`place` → `save`) sizes delivered foreign features from the saved hours, stores `plan.hoursBasis: "hindsight"` and flags the undelivered ones for the output (Task 4.3).
  - sessions, usage and the accuracy report include foreign features (Task 4.3).
  - Existing feature files validate and own-format features (including `collect`, `git-stats`, per-document `doc-stats`) behave as before.
  - No foreign document is modified by any command: `find-sets`, `doc-stats`, `collect`, `save`, `git-stats` and `report` (byte-compare tests in Tasks 2.6 and 4.3).
  - All tests under `skills/estimate/tests` pass without warnings, and the touched estimation modules (`features` including `plan_total`, `commands`, `git_history`, `doc_sets`, `evidence`, `doc_text`, `progress`, `adapters/*`, `task_section`, `doc_stats`, `project`, `store`, `cli`, `arguments`) have at least 85% test coverage each (read per module from the `Cover` column).
- **Checkpoint**: `python3 -m pytest skills/estimate/tests -q -W error --cov=estimation.features --cov=estimation.commands --cov=estimation.git_history --cov=estimation.doc_sets --cov=estimation.evidence --cov=estimation.doc_text --cov=estimation.progress --cov=estimation.adapters --cov=estimation.task_section --cov=estimation.doc_stats --cov=estimation.project --cov=estimation.store --cov=estimation.cli --cov=estimation.arguments --cov-report=term-missing --cov-fail-under=85` (needs `pytest-cov`; the aggregate gate is `--cov-fail-under`, the per-module 85% is read from the report; the tests import the package as `estimation`, because `tests/__init__.py` makes pytest put `skills/estimate` on `sys.path`) `&& ([ ! -d skills/implement ] || bash skills/implement/tests/test_plan_progress.sh)` (the second part only confirms the untouched `implement` skill still passes where it is installed).

---

## References

- [skills/estimate/SKILL.md](skills/estimate/SKILL.md) `[source]` — current flow
- [skills/estimate/estimation/doc_sets.py](skills/estimate/estimation/doc_sets.py) `[source]` — current discovery
- [skills/estimate/estimation/doc_stats.py](skills/estimate/estimation/doc_stats.py) `[source]` — current counting and hours
- [skills/estimate/estimation/evidence.py](skills/estimate/estimation/evidence.py) `[source]` — commit and prompt evidence rule
- [skills/estimate/estimation/commands.py](skills/estimate/estimation/commands.py) `[source]` — `collect`
- [skills/estimate/estimation/features.py](skills/estimate/estimation/features.py) `[source]` — `save` rules
- [skills/implement/scripts/task_section.awk](skills/implement/scripts/task_section.awk) `[source]` — parser being ported
- [obra/superpowers writing-plans](https://github.com/obra/superpowers/blob/main/skills/writing-plans/SKILL.md) `[external]` — plan format
- [obra/superpowers executing-plans](https://github.com/obra/superpowers/blob/main/skills/executing-plans/SKILL.md) `[external]` — ledger format and deletion
- [obra/superpowers subagent-driven-development](https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/SKILL.md) `[external]` — ledger line suffixes, worktree
- [mattpocock/skills to-tickets](https://github.com/mattpocock/skills/blob/main/skills/engineering/to-tickets/SKILL.md) `[external]` — local ticket template
- [mattpocock/skills implement doc](https://github.com/mattpocock/skills/blob/main/docs/engineering/implement.md) `[external]` — no completion step, `implement-spec`
- [mattpocock/skills issue-tracker-local](https://github.com/mattpocock/skills/blob/main/skills/engineering/setup-matt-pocock-skills/issue-tracker-local.md) `[external]` — `.scratch` layout, wayfinder tickets
- [mattpocock/skills triage-labels](https://github.com/mattpocock/skills/blob/main/skills/engineering/setup-matt-pocock-skills/triage-labels.md) `[external]` — `Status:` roles
