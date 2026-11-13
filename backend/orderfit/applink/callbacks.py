"""Inbound Applink webhooks. SCAFFOLD: acknowledge-only, NOT mounted in create_app yet.

Contract (same for all five): POST flat JSON in, HTTP 200 with
{"statusCode": "S1000", "statusDetail": "Success"} out. The body is an acknowledgement,
not a reply: a USSD screen is sent with a separate /ussd/send call.

Before mounting (task BE-04):
- Persist the raw (redacted) payload as a durable job and return the ACK immediately; the
  worker does the real work. No database chain or Applink call before responding.
- Drop `password` from the subscriber notification before anything is logged or stored.
- Check `applicationId` where present; restrict these routes to Applink egress IPs at the
  proxy; rate-limit them. Applink signs nothing.
- Make every handler idempotent (requestId / externalTrxId / sessionId + ussdOperation).
- A callback is never authorization: a subscriber notification must be reconciled against
  local state before it unlocks anything.
"""

import logging

from fastapi import APIRouter, Request

from orderfit.applink.status import ACK_BODY

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/applink/callbacks", tags=["applink"])


async def _ack(request: Request, kind: str) -> dict:
    # Malformed bodies are still acknowledged; the platform must not retry-storm us.
    try:
        await request.json()
    except ValueError:
        logger.info("applink_callback_malformed kind=%s", kind)
    # TODO(BE-04): enqueue a durable job for `kind` with the redacted payload.
    return ACK_BODY


@router.post("/sms/mo")
async def sms_mo(request: Request) -> dict:
    return await _ack(request, "sms_mo")


@router.post("/sms/delivery-report")
async def sms_delivery_report(request: Request) -> dict:
    return await _ack(request, "sms_delivery_report")


@router.post("/ussd")
async def ussd_mo(request: Request) -> dict:
    return await _ack(request, "ussd_mo")


@router.post("/subscription/notification")
async def subscriber_notification(request: Request) -> dict:
    return await _ack(request, "subscriber_notification")


@router.post("/caas/notification")
async def charging_notification(request: Request) -> dict:
    return await _ack(request, "charging_notification")
