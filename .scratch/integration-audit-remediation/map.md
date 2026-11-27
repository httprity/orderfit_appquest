# Integration Audit Remediation Map

Integration branch: `feat/integration-audit-remediation`
Base commit: `87ee3c6` (`backend/preintegration2`)
Spec: `.scratch/integration-audit-remediation/spec.md`

## Ticket Status

| Ticket | Title | Blocked by | Status | Branch | Commit |
| --- | --- | --- | --- | --- | --- |
| 01 | Mobile cash and verdict accuracy | - | resolved | ticket/remediation-01 | bffa9f6 |
| 02 | Mobile signup and session lifecycle | - | resolved | ticket/remediation-02 | dbd0954 |
| 03 | Order write and evaluation recovery | - | resolved | ticket/remediation-03 | e7551da |
| 04 | Approver handoff and receipt discovery | - | resolved | ticket/remediation-04 | 275efc2 |
| 05 | Legacy account access and administrator security | - | resolved | ticket/remediation-05 | a81ef7d |
| 06 | Legacy record lookup and read recovery | - | resolved | ticket/remediation-06 | 2f9ee9e |
| 07 | Legacy public form and release checks | - | resolved | ticket/remediation-07 | b35f27c |
| 08 | Mobile contract documentation | 01, 02, 03, 04 | resolved | ticket/remediation-08 | c631683 |
| 09 | Combined verification and audit disposition | 01–08 | ready-for-agent | - | - |

## Notes

- Exploration notes saved outside repo in `<appDataDir>/brain/5c7cdbdb-1e88-4561-b0e5-8db8bf8b5910/scratch/exploration/`.
- Commits are applied on `feat/integration-audit-remediation` after every checkpoint.

## Decisions so far

- Integration branch `feat/integration-audit-remediation` created from `backend/preintegration2` (`87ee3c6`).

## Resume Checkpoint

- Tickets 01–08 are all implemented, merged into `feat/integration-audit-remediation`, and marked `resolved`.
- Next steps on resume:
  1. Fix `mobile/src/app/sign-up.tsx(37,20)` `timezone` type mismatch against regenerated `mobile/src/lib/api/mobile-generated-api.d.ts` (either pass `timezone: 'Asia/Dhaka'` or make `SignUp.timezone: ... | None = None` in `backend/orderfit_mobile/contracts/identity.py` and regenerate).
  2. Claim and implement Ticket 09 (`09-combined-verification-and-audit-disposition`).
  3. Run `code-review` on `feat/integration-audit-remediation` and fix any raised issues.
  4. Clean up subagent worktrees (`ticket/remediation-01`..`08` worktrees).
