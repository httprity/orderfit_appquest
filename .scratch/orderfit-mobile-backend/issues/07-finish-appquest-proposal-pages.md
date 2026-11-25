# 07: Finish proposal pages P5 and P6

Status: ready-for-agent
Category: enhancement
AppQuest: SD-03
Blocked by: Sazid’s SD-02 for final review. The existing drafts can be refined now.

Complete the technical architecture and Applink flows for proposal readers. Use the existing P5 and P6 drafts and align them with Sazid's agreed app-facing contract.

## Acceptance criteria

- [ ] P5 contains a legible diagram of Expo, standalone FastAPI and PostgreSQL, durable work, the compute boundary and the server-only Applink integration. Describe user approval and the sandbox execution boundary.
- [ ] P6 explains the consented OTP-to-subscription flow and includes an operational-contract table for OTP, SMS, USSD and CaaS covering allowed actions, observable results, verification and recovery.
- [ ] Describe provider evidence for entitlement and settlements, callback handling and reconciliation, and the boundaries between OrderFit sign-in, Applink linking and simulated order actions.
- [ ] Review the final pages with Sazid against SD-02. Distinguish proposed behavior, mock evidence and Limited Production evidence. Record both pages as SD-03 evidence when its gate is met.
