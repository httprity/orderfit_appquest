"""Durable owner/SMS cancellation and subscriber-specific carrier recovery."""

from __future__ import annotations

import logging
import re
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkService, ApplinkSettings
from orderfit_mobile.applink.models import SmsSendRequest
from orderfit_mobile.contracts.applink import SubscriptionView
from orderfit_mobile.services.pro_activation import PROVIDER_ERRORS, get_subscription

logger = logging.getLogger(__name__)


def cancel_subscription(
    db: Connection,
    *,
    business_id: UUID,
    owner_id: UUID,
    command_key: UUID,
    settings: ApplinkSettings,
) -> SubscriptionView:
    params = {"business": business_id, "user": owner_id, "key": command_key}
    claimed = db.execute(
        text("""
            INSERT INTO mobile.applink_cancel_command (business_id, user_id, command_key)
            VALUES (:business, :user, :key) ON CONFLICT DO NOTHING RETURNING command_key
        """),
        params,
    ).scalar_one_or_none()
    if claimed is None:
        receipt = db.execute(
            text("""
                SELECT response FROM mobile.applink_cancel_command
                 WHERE business_id = :business AND user_id = :user AND command_key = :key
            """),
            params,
        ).scalar_one()
        return SubscriptionView.model_validate(receipt)

    db.execute(
        text("""
            UPDATE mobile.applink_subscription
               SET state = 'CANCEL_PENDING', confirmed_at = NULL,
                   reconcile_after = clock_timestamp(), updated_at = clock_timestamp()
             WHERE business_id = :business AND subscriber_id IS NOT NULL
               AND state IN ('REG_PENDING', 'REGISTERED', 'TRIAL', 'TEMPORARY_BLOCKED')
        """),
        params,
    )
    view = get_subscription(db, business_id, settings, owner_id=owner_id)
    db.execute(
        text("""
            UPDATE mobile.applink_cancel_command SET response = CAST(:response AS jsonb)
             WHERE business_id = :business AND user_id = :user AND command_key = :key
        """),
        {**params, "response": view.model_dump_json()},
    )
    return view


def request_opt_out(db: Connection, source: str) -> None:
    if not re.fullmatch(r"tel:[^\s]{1,200}", source):
        return
    phone = re.fullmatch(r"tel:\+?(8801[0-9]{9})", source)
    db.execute(
        text("SELECT mobile.applink_request_opt_out(:source, :billing)"),
        {"source": source, "billing": f"tel:{phone[1]}" if phone else None},
    )


def _is_unregistered(status: str | None) -> bool:
    return (status or "").strip().rstrip(".").upper() == "UNREGISTERED"


def reconcile_cancellation(engine: Engine, client: ApplinkClient) -> None:
    # Hold the row lock across one bounded call. A second worker cannot unregister
    # after this worker has confirmed cancellation and released the reservation.
    enabled = {
        "send": client.settings.has_secure_endpoint(ApplinkService.SUBSCRIPTION_SEND),
        "lookup": client.settings.has_secure_endpoint(ApplinkService.SUBSCRIPTION_CHARGING_INFO),
    }
    with engine.begin() as db:
        row = (
            db.execute(
                text("SELECT * FROM mobile.applink_next_cancellation(:send, :lookup)"), enabled
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return
        subscriber = row["subscriber_id"]
        confirmed = False
        try:
            if not row["cancel_dispatched"]:
                confirmed = _is_unregistered(client.unregister(subscriber).subscriptionStatus)
            else:
                result = client.charging_info([subscriber])
                matches = [x for x in result.subscriberChargingInfo if x.subscriberId == subscriber]
                confirmed = (
                    len(matches) == 1
                    and matches[0].statusCode == "S1000"
                    and _is_unregistered(matches[0].subscriptionStatus)
                )
        except PROVIDER_ERRORS:
            logger.warning("Applink cancellation outcome unavailable")
        db.execute(
            text("SELECT mobile.applink_record_cancellation(:business_id, :confirmed)"),
            {"business_id": row["business_id"], "confirmed": confirmed},
        )

    destination = row["cancel_sms_address"]
    if confirmed and destination and client.settings.has_secure_endpoint(ApplinkService.SMS_SEND):
        try:
            client.send_sms(
                SmsSendRequest(
                    message="OrderFit Pro: You have been unsubscribed.",
                    destinationAddresses=[destination],
                )
            )
        except PROVIDER_ERRORS:
            logger.warning("Applink cancellation text unavailable")
