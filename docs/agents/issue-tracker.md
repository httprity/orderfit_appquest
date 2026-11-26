# Local Markdown issue tracker

The engineering skills publish specs and implementation tickets under `.scratch/`.
Use [AppQuest's task tracker](../appquest/README.md) for AppQuest assignments,
acceptance evidence, and progress. Update `docs/appquest/tasks.json` through
`scripts/tasks.py` and use the generated `TASKS.html` to view progress.

## Conventions

- Create one directory per feature at `.scratch/<feature-slug>/`.
- Publish the spec at `.scratch/<feature-slug>/spec.md`. For `/to-spec`, record `Status: ready-for-agent`.
- Publish one file per ticket at `.scratch/<feature-slug>/issues/<NN>-<slug>.md`.
  Number tickets from `01` in dependency order.
- Record triage state near the top as `Status:` using the [triage roles](triage-labels.md).
  For triaged issues, record `Category:` as `bug` or `enhancement`.
- Record ticket dependencies as `Blocked by:` with the ticket numbers within the feature.
- Append discussion under `## Comments`.
- Fetch an issue by its file path, or identify it by feature and ticket number.

## Wayfinding

- Keep the map at `.scratch/<effort>/map.md` with Notes, Decisions so far, and Fog.
- Put child tickets in `.scratch/<effort>/issues/` using the same numbering convention.
  Record `Type:` as `research`, `prototype`, `grilling`, or `task`.
- Pick the first unclaimed, unresolved ticket whose `Blocked by:` entries are all
  resolved. Save `Status: claimed` before starting work.
- To resolve a ticket, append the result under `## Answer`, set `Status: resolved`,
  and add a short summary and ticket link to Decisions so far in the map.
