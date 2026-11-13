# Documentation

Start with **[AppQuest 2.0](appquest/README.md)** and the task tracker **[TASKS.html](../TASKS.html)**.

| Guide | Purpose |
|---|---|
| [AppQuest 2.0](appquest/README.md) | Booklet requirements, deadlines, prior-work declaration |
| [Roles](appquest/ROLES.md) | Who owns what and how to update tasks |
| [Applink integration](appquest/APPLINK-INTEGRATION.md) | SMS, Subscription, CaaS, USSD and OTP in OrderFit, and the rules |
| [System design](appquest/SYSTEM-DESIGN.md) | Mobile + backend + Applink architecture and boundaries |
| [Mobile app](../mobile/README.md) | Running and checking the React Native app |
| [Development](development.md) | Backend and web setup, configuration, verification |
| [Workflows](workflows.md) | Saved intake, review, evaluation, approval, recovery (the journey the app ports) |
| [Test cases](test-cases.md) | Synthetic financial cases, expected results, commands |
| [Architecture](architecture/orderfit/03-system-architecture.md) | Runtime and authority boundaries |
| [Financial semantics](architecture/orderfit/04-decision-engine-and-data-contracts.md) | Money, dates, ranking, bounds |
| [API contracts](contracts/README.md) | Types, generated artifacts, permissions |
| [Database](database/database.md) | Schema design |
| [Security](security/README.md) | Enforced controls and limits |
| [Deployment](deployment/README.md) | Hosting options for the backend |
| [AI evaluation](evaluation.md) | Synthetic corpus and replay/live distinctions |

Do not move financial fixtures in `architecture/orderfit/fixtures/` or regenerate their
goldens: backend tests and CI read them.
