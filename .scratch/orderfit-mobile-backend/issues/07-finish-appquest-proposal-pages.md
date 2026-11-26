# 07: Finish proposal pages P5 and P6

Status: resolved
Category: enhancement
AppQuest: SD-03
Blocked by: 16 for final review. The existing drafts can be refined now.

Complete the technical architecture and Applink flows for proposal readers. Use the existing P5 and P6 drafts and align them with Sazid's agreed app-facing contract.

## Acceptance criteria

- [ ] P5 contains a legible diagram of Expo, standalone FastAPI and PostgreSQL, durable work, the compute boundary and the server-only Applink integration. Describe user approval and the sandbox execution boundary.
- [ ] P6 explains the consented OTP-to-subscription flow and includes an operational-contract table for OTP, SMS, USSD and CaaS covering allowed actions, observable results, verification and recovery.
- [ ] Describe provider evidence for entitlement and settlements, callback handling and reconciliation, and the boundaries between OrderFit sign-in, Applink linking and simulated order actions.
- [ ] Review the final pages with Sazid against SD-02. Distinguish proposed behavior, mock evidence and Limited Production evidence. Record both pages as SD-03 evidence when its gate is met.

## Answer

Merged `ticket/07-finish-appquest-proposal-pages` (commits `8c2ea20`, `a4c3995`) into `backend/integration-mobile`.

- **What changed (`8c2ea20`):** Aligned P5 and P6 in `docs/appquest/SYSTEM-DESIGN.md` with the `SD-02` app-facing contract (`APPLINK-INTEGRATION.md` and `mobile/src/lib/api/applink.ts`), including exact step-up/approval/execution API paths, the consented OTP-to-subscription flow (`SD-01` price-TBD gate, role checks, idempotency, MSISDN normalization, rate limits, attempt caps), the operational-contract table for OTP/SMS/USSD/CaaS, entitlement/settlement evidence & callback reconciliation rules, boundaries between OrderFit sign-in, Applink linking, and `[SANDBOX]` order actions, and explicit evidence-tier distinctions (implemented, mock evidence, proposed `SD-02` behavior, pending Limited Production).
- **Branch sync (`a4c3995`):** Merged `backend/integration-mobile` into `ticket/07-finish-appquest-proposal-pages` prior to integration.
- **Verification:** Clean `--no-ff` merge into `backend/integration-mobile`; all 9 markdown links in `docs/appquest/SYSTEM-DESIGN.md` verified to resolve (0 broken).
