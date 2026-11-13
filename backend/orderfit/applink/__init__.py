"""Applink telco integration (AppQuest 2.0): SMS, Subscription, CaaS, USSD and OTP.

SCAFFOLD. The contracts (settings, request/response models, status codes, callback
acknowledgement) are defined here; the client calls and callback processing are stubs
owned by the Backend + AI/ML role. See docs/appquest/APPLINK-INTEGRATION.md.

Boundaries (keep these when implementing):
- Only orderfit/applink/client.py talks to Applink over HTTP. The mobile app never holds
  Applink credentials and never calls Applink directly.
- Applink OTP (/otp/*) activates a subscription; it is NOT a login. Sign-in stays on the
  existing OrderFit session.
- CaaS is a two-step charge: /caas/direct/debit (P1003, nothing charged yet) then
  /caas/otp/verify. The charging notification is the authoritative outcome.
- Callbacks acknowledge first (S1000) and do the work in the durable worker.
- Never log `password`, OTPs, `referenceNo` or `requestCorrelator`.
- The engine and the AI layer never import this package.
"""
