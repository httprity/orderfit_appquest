# OrderFit Mobile for AppQuest 2.0

The OrderFit web app becomes a cross-platform React Native (Expo) app for iOS and Android,
integrated with Applink (Banglalink) telco APIs. **The product idea does not change.**

> A small business owner gets a large customer order. OrderFit's deterministic engine shows
> whether accepting it as offered would push cash below the safe reserve on any day, and which
> change (customer deposit, supplier terms, financing) makes it safe. AI only proposes facts and
> wording. A person confirms inputs and approves every action. Actions run in a sandbox and
> land in a tamper-evident audit trail.

| Doc | For |
|---|---|
| [../../TASKS.html](../../TASKS.html) | **Task tracker**: who does what, deadlines, done / not done |
| [ROLES.md](ROLES.md) | Who owns what, and the first tasks per role |
| [APPLINK-INTEGRATION.md](APPLINK-INTEGRATION.md) | How SMS, Subscription, CaaS, USSD and OTP fit OrderFit, and the rules |
| [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md) | Architecture, boundaries and the operational contract |
| [../../mobile/README.md](../../mobile/README.md) | Running the app |
| [../../backend/README.md](../../backend/README.md) | Running the standalone mobile API and database |
| [DEPLOYMENT-RUNBOOK.md](DEPLOYMENT-RUNBOOK.md) | Standalone mobile API & PostgreSQL deployment, recovery, and hosted checklist |
| [MOBILE-DESIGN-REVIEW.md](MOBILE-DESIGN-REVIEW.md) | Prototype verification and remaining frontend work |
| [INTEGRATION-GUIDE.md](INTEGRATION-GUIDE.md) | Current engine and AI integration guide |
| [archive](../archive/README.md) | Dated reports and superseded version handoffs |

## What the booklet requires (AppQuest 2.0 Delegate Booklet v0.0.3)

The dates below are the original booklet milestones and are now historical. Live status
and remaining work are tracked in `tasks.json` and `TASKS.html`.

| Requirement | Deadline / rule | Owner |
|---|---|---|
| Team of 2–4, Team Lead registers | 18 Nov 2026 (grace 20 Nov); team locks 20 Nov | Team Lead |
| Applink SP account + **email 1** (SP account approval) | Send ≥2 days before integrating | Sazid (SD-04) |
| Applink app + **email 2** (app approval) | Send ≥2 days before integrating; to start 24 Nov, send by 22 Nov | Sazid (SD-04) |
| At least one Applink API working end to end | Required for prize eligibility | Backend |
| Submission: proposal PDF (8 pages, English), GitHub link, ≤2 min English demo video showing Applink working, portal form | **30 Nov 2026, 11:59 PM BST** | All |
| If shortlisted: production-ready app on Applink with **live** APIs | 16 Dec 2026 | All |
| Declare earlier code, ideas or assets; disclose open-source and AI tools | In the submission | Sazid (SD-06) |
| Test data only during the build; no real subscriber data without consent | Always | QA |

Scoring: Innovation 25%, Applink integration 20%, Technical 20%, Business viability 20%,
Problem-solution fit 10%, Presentation 5%.

## Prior work declaration (must go in the submission)

OrderFit's backend, engine, AI boundary and web app were built before AppQuest 2.0 (the
`Order_Fit` repository, October 2026, for an earlier FinTechathon). Work done for AppQuest
starts at branch `appquest/scaffold` with the Expo app, Applink stubs and project docs.
The original web API and early Applink stubs are available in [Git history](https://github.com/httprity/orderfit_appquest/tree/ad3ab4634fd9d395dded84f931440855d8a17c09/backend_legacy). The mobile API, database and integration work live in `backend/`.

## Tools

- Applink's official AI skill (recommended by the booklet), for whoever uses Claude Code:
  `/plugin marketplace add hSenidMobileCPaaS/Applink-as-a-Skill`, then
  `/plugin install applink@applink`. It includes a local mock Applink server for testing.
  Its code is under a proprietary licence: use it as a tool, do not copy its files into this repo.
- Expo plugin for Claude Code is enabled in `mobile/.claude/settings.json`.
