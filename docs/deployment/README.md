# Deployment

| Target | Guide |
|---|---|
| Local FastAPI, PostgreSQL and Metro | [Compose setup](../../backend/README.md#start-and-stop-the-mobile-stack) |
| Hosted mobile API | [Render](render.md) and [deployment runbook](../appquest/DEPLOYMENT-RUNBOOK.md) |
| Dedicated PostgreSQL database | [Neon](neon.md) |
| iOS and Android | [Expo app guide](../../mobile/README.md) |

Use a restricted runtime login and a separate migration login. Hosted readiness,
provider calls, and native device acceptance require separate verification.
