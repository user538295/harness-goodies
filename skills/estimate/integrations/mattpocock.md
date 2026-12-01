# /estimate with mattpocock/skills

[mattpocock/skills](https://github.com/mattpocock/skills) local tickets are read by the `mattpocock` preset ([mattpocock.json](../adapters/mattpocock.json)).

## What is recognized

- A feature is the folder `.scratch/<slug>` with its `spec.md` and its tickets `.scratch/<slug>/issues/<NN>-<slug>.md`. A folder with tickets and no `spec.md` is still a feature (tickets from the conversation).
- Units: one per ticket. `Status: wontfix` tickets and wayfinder tickets (a `Type: research|prototype|grilling|task` line) are no units.
- A ticket is done when all its `- [ ]` boxes are ticked or its `Status:` is `resolved`, `closed` or `done`. Plain `implement` never closes a ticket, so close it yourself, or the feature never becomes `delivered`.
- Tickets name no files and no id: commits and lines are collected only for branch work the commit judge accepts. On the default branch, where `implement` often commits, commits stay 0.
- mattpocock writes no hours: `/estimate` starts a sub-agent that estimates each ticket.

## Snippet for AGENTS.md / CLAUDE.md

```markdown
## Estimation

- After `/to-tickets`, run `/estimate .scratch/<slug>/spec.md`; when the tickets came from the conversation and there is no `spec.md`, pass any ticket path, e.g. `/estimate .scratch/<slug>/issues/<NN>-<slug>.md`.
- After each ticket's `implement`, close the ticket (tick its boxes or set `Status:` to `resolved`, `closed` or `done`), then run `/estimate .scratch/<slug>/issues/<NN>-<slug>.md`.
- With `implement-spec`, run `/estimate .scratch/<slug>/spec.md` once on the integration branch after the merge; ticket files inside its parallel worktrees are not read.
```

## When `/estimate` runs

1. After `/to-tickets`: it sizes the tickets from the estimator's hours.
2. After each ticket is implemented and closed: it refreshes the units, status and (for branch work) commits.
3. With `implement-spec`: once after the merge.
