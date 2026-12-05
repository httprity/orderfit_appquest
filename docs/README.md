# Documentation

Start with **[AppQuest 2.0](appquest/README.md)** and the task tracker **[TASKS.html](../TASKS.html)**.

| Guide | Purpose |
|---|---|
| [AppQuest 2.0](appquest/README.md) | Booklet requirements, deadlines, prior-work declaration |
| [Roles](appquest/ROLES.md) | Who owns what and how to update tasks |
| [Applink integration](appquest/APPLINK-INTEGRATION.md) | SMS, Subscription, CaaS, USSD and OTP in OrderFit, and the rules |
| [System design](appquest/SYSTEM-DESIGN.md) | Mobile + backend + Applink architecture and boundaries |
| [Mobile app](../mobile/README.md) | Running and checking the React Native app |
| [Development](development.md) | Native app and mobile API setup, configuration, and verification |
| [Mobile API contract](appquest/MOBILE-API.md) | Current endpoints, screen bindings, and contract generation |
| [Test cases](test-cases.md) | Synthetic financial cases, expected results, commands |
| [Mobile architecture](appquest/SYSTEM-DESIGN.md) | Mobile runtime and authority boundaries |
| [Financial semantics](architecture/orderfit/04-decision-engine-and-data-contracts.md) | Money, dates, ranking, bounds |
| [Deployment](deployment/README.md) | Hosting options for the backend |
| [AI evaluation](evaluation.md) | Mobile agent tests and evidence |

Do not move financial fixtures in `architecture/orderfit/fixtures/` or regenerate their
goldens: backend tests read them.
