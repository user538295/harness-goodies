# /estimate with superpowers

[obra/superpowers](https://github.com/obra/superpowers) plans are read by the `superpowers` preset ([superpowers.json](../adapters/superpowers.json)).

## What is recognized

- Specs: `docs/superpowers/specs/*.md`; plans: `docs/superpowers/plans/*.md`. A plan joins the spec its `**Spec:**` header line names (a path or a markdown link).
- Units: the `### Task N: <name>` headings of the plan. A unit is done when all its boxes are ticked or the ledger holds `Task N: complete (commits <base>..<head>)` for it.
- The ledger `.superpowers/sdd/<workspace>/progress.md` is git-ignored and sits in the worktree that ran the plan. It is found through `git worktree list`, and its commit ranges are claimed for the feature. The `Files:` lists of the plan become related files.
- superpowers writes no hours: `/estimate` starts a sub-agent that estimates each task unit.

## Snippet for AGENTS.md / CLAUDE.md

superpowers lets user preferences override its defaults, so paste this into the project's `AGENTS.md` or `CLAUDE.md`:

```markdown
## Estimation

- After a plan is saved as `docs/superpowers/plans/<plan>.md`, run `/estimate docs/superpowers/plans/<plan>.md`.
- When plan execution ends, before the SDD workspace (`.superpowers/sdd/<workspace>/`) is deleted, run `/estimate docs/superpowers/plans/<plan>.md` again so the ledger's commits are captured.
- Run `/estimate` from the main checkout, never from inside a worktree: `cd` to the first entry of `git worktree list --porcelain` first, because the project root comes from the current directory. Keep `--session-dir` at the folder you ran in, so its sessions still match.
```

## When `/estimate` runs

1. Once the plan is saved: it sizes the plan from the estimator's hours and collects the feature.
2. At the end of execution, before the workspace is deleted: it reads the ledger (status `delivered`, the commits and lines) and re-sizes the delivered work. The ledger exists only until the final review and only in the worktree that ran the plan; run this from the main checkout, because a run inside the worktree writes its feature file into the worktree, which is deleted with it.
