# Roles and ownership

**The task list lives in [`tasks.json`](tasks.json) and is shown in [`TASKS.html`](../../TASKS.html)**
(open it in a browser; the always-current copy is published to GitHub Pages on every push to
`main`). This file covers who owns what and how to work.

Four roles. Each owns directories, so two people rarely edit the same files. Task IDs appear
in the code (`TODO(BE-03)`, screen placeholders) so anyone can find the owner.

| Role | Who | Tasks | Owns | Does not touch without asking |
|---|---|---|---|---|
| **Frontend** | Tayeb | FE-01 … FE-10 | `mobile/src/app/`, `mobile/src/components/`, `mobile/src/lib/` | backend code, migrations |
| **Backend + AI/ML** | Pantha | BE-01 … BE-09 | `backend/orderfit/applink/`, new API routes, migrations, worker jobs, `backend/orderfit/agent/` | `mobile/` screens |
| **QA** | Sazid | QA-01 … QA-06 | `backend/tests/` (new Applink tests), `mobile` test setup, `docs/appquest/evidence/` | production code, except to fix a test harness |
| **System Design** | Samprity | SD-00 … SD-06 | `docs/appquest/`, Applink provisioning, contracts, the proposal PDF | implementation, except contract files |

Contract files changed by two roles together (System Design + the implementing role):
`mobile/src/lib/api/applink.ts`, `mobile/src/lib/api/orderfit.ts`, `docs/appquest/APPLINK-INTEGRATION.md`.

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

Each command updates `tasks.json` and regenerates `TASKS.html`; commit both with your work.
Or put a tag in a commit message: `[start FE-02]`, `[review FE-02]`, `[block FE-02]`,
`[done FE-02]`. The tracker replays tags from git history, so the page updates on the next
render or push without anyone editing JSON.

Rules:
- Mark a task done only when its "Done when" is true and you can name the evidence.
- Change only your own tasks. To add, split or reassign a task, edit `tasks.json` and tell the
  team (System Design keeps the list tidy).
- Never edit `TASKS.html` by hand: it is generated.
