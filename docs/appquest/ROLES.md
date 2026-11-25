# Roles and ownership

**The task list lives in [`tasks.json`](tasks.json) and is shown in [`TASKS.html`](../../TASKS.html)**
(open it in a browser after pulling the latest `main`). This file covers who owns what and how to work.

Four roles, updated 2026-11-25. Full responsibilities, dependencies, Definition of Done and Git
workflow: [`TEAM_ASSIGNMENT.md`](../../TEAM_ASSIGNMENT.md). Task IDs appear in the code
(`TODO(BE-03)`, screen placeholders); the task's `owner` in `tasks.json` names who owns it now.

| Role | Who | Owns | Does not touch without asking |
|---|---|---|---|
| **Mobile Frontend** | Tayeb | `mobile/` | backend code, migrations |
| **Backend & Database** | Pantha | API routes, services, store, worker, contracts, migrations | `mobile/` screens, `engine/` |
| **Financial Engine & AI** | Samprity | `backend/orderfit_mobile/engine/`, `backend/orderfit_mobile/agent/`, reference fixtures | API routes, migrations |
| **DevOps, Testing & Applink** | Sazid | `backend/orderfit_mobile/applink/`, deployment, CI, integration tests, `docs/appquest/evidence/` | production code outside Applink, except to fix a test harness |

Contract files changed by two roles together:
`mobile/src/lib/api/applink.ts`, `mobile/src/lib/api/orderfit.ts`, `docs/appquest/APPLINK-INTEGRATION.md`,
`backend/orderfit_mobile/contracts/`.

## Order of work

1. **SD-04** gets Applink approval moving first, because approval takes 2+ days.
2. **BE-01** unblocks every live write from the app. Until then, the app runs in mock mode.
3. Then the roles work in parallel. Prove one Applink API end to end early (OTP → subscription
   is the natural first), then add the others.

## Updating your tasks

```bash
python scripts/tasks.py mine Tayeb                 # your tasks, in order, with blockers
python scripts/tasks.py start FE-02
python scripts/tasks.py done FE-02 --evidence "what proves it: test name, screenshot, PR link"
python scripts/tasks.py block BE-05 --note "waiting for Applink approval"
python scripts/tasks.py review QA-02               # ready for someone to check
python scripts/tasks.py status                     # team summary
```

Each command updates `tasks.json` and regenerates `TASKS.html` and the README progress section; commit all three with your work.
Or put a tag in a commit message: `[start FE-02]`, `[review FE-02]`, `[block FE-02]`,
`[done FE-02]`. The tracker replays tags from git history, so the page updates on the next
render or push without anyone editing JSON.

Rules:
- Mark a task done only when its "Done when" is true and you can name the evidence.
- Change only your own tasks. To add, split or reassign a task, edit `tasks.json` and tell the
  team.
- Never edit `TASKS.html` by hand: it is generated.
