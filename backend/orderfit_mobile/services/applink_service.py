"""Send the legacy mock-only direct SMS alert."""

from __future__ import annotations

import logging
from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.models import (
    SmsSendRequest,
    mask_address,
)
from orderfit_mobile.applink.status import (
    ApplinkNotProvisioned,
    ApplinkPlatformError,
    ApplinkTimeoutError,
    ApplinkTransportError,
)
from orderfit_mobile.contracts.applink import (
    SmsAlertResultView,
)
from orderfit_mobile.errors import ApiError

logger = logging.getLogger("orderfit_mobile.applink")


def send_reserve_breach_alert(
    db: Connection,
    *,
    business_id: UUID,
    message: str,
    client: ApplinkClient,
) -> SmsAlertResultView:
    """Send transactional alert SMS ONLY to consented active subscribers."""
    sub = (
        db.execute(
            text("""
                SELECT subscriber_id, state
                  FROM mobile.applink_subscription
                 WHERE business_id = :business FOR SHARE
            """),
            {"business": business_id},
        )
        .mappings()
        .one_or_none()
    )
    if sub is None or sub["state"] not in {"REGISTERED", "TRIAL"} or not sub["subscriber_id"]:
        raise ApiError(
            409,
            "SUBSCRIBER_NOT_CONSENTED",
            "Business does not have an active consented subscriber for SMS alerts.",
        )

    subscriber_id = sub["subscriber_id"]
    masked = mask_address(subscriber_id)

    try:
        res = client.send_sms(
            SmsSendRequest(
                message=message,
                destinationAddresses=[subscriber_id],
                deliveryStatusRequest="1",
            )
        )
    except ApplinkNotProvisioned as exc:
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier SMS service is not configured."
        ) from exc
    except (ApplinkTimeoutError, ApplinkTransportError) as exc:
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier SMS service is temporarily unavailable."
        ) from exc
    except ApplinkPlatformError as exc:
        raise ApiError(502, f"APPLINK_{exc.status_code}", "Carrier failed to send SMS.") from exc

    db.execute(
        text("""
            INSERT INTO mobile.applink_sms_log (
                id, business_id, direction, request_id, masked_address, delivery_status
            )
            VALUES (:id, :business, 'MT', :req_id, :masked, 'SENT')
        """),
        {
            "id": uuid4(),
            "business": business_id,
            "req_id": res.requestId,
            "masked": masked,
        },
    )
    logger.info("applink_sms_sent request_id=%s to=%s", res.requestId, masked)
    return SmsAlertResultView(sent=True, request_id=res.requestId, masked_address=masked)
