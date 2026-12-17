"""Send a direct SMS alert to the business's consented subscriber.

The command is committed as PENDING before the carrier call. A timeout or lost
response becomes UNKNOWN and is never sent again. ACCEPTED means the carrier
accepted the submission, not that the handset received it.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import SQLAlchemyError

from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import allows_direct_sms
from orderfit_mobile.applink.models import (
    SmsSendRequest,
    mask_address,
    sms_carrier_address,
    tel_addresses_equal,
)
from orderfit_mobile.applink.status import (
    SUCCESS,
    ApplinkNotProvisioned,
    ApplinkPlatformError,
    ApplinkTimeoutError,
    ApplinkTransportError,
)
from orderfit_mobile.contracts.applink import SmsAlertResultView, SmsCommandView
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.identity import set_scope

logger = logging.getLogger("orderfit_mobile.applink")

_STALE_AFTER = timedelta(seconds=60)
_MANAGERS = ("owner", "risk_officer")
_MESSAGE_ID = re.compile(r"^[A-Za-z0-9._:-]{1,200}$")


def safe_message_id(value: str | None) -> str | None:
    """Keep a carrier message id only when it is an opaque token.

    A blank, oversized, spaced, or ``tel:`` value is not stored. The send's
    ``requestId`` remains the delivery-report key either way.
    """
    token = (value or "").strip()
    if not _MESSAGE_ID.fullmatch(token) or token.lower().startswith("tel:"):
        return None
    return token


def send_reserve_breach_alert(
    engine: Engine,
    *,
    business_id: UUID,
    user_id: UUID,
    command_key: UUID,
    message: str,
    client: ApplinkClient,
) -> SmsAlertResultView:
    if not allows_direct_sms(client.settings.sms_send_url):
        raise ApiError(
            409,
            "APPLINK_UNAVAILABLE",
            "Direct SMS is not configured for an approved endpoint.",
        )

    with _manager_transaction(engine, business_id, user_id) as db:
        _require_sms_storage(db)
        existing = _lock_command(db, business_id, user_id, command_key)
        if existing is not None:
            _require_same_request(message, existing)
            return _replay(existing)
        if not _claim_attempt(db, business_id, user_id):
            raise ApiError(
                429,
                "APPLINK_RATE_LIMIT",
                "Too many SMS alerts for this user or business.",
                {"Retry-After": "600"},
            )

    with _manager_transaction(engine, business_id, user_id) as db:
        _require_sms_storage(db)
        existing = _lock_command(db, business_id, user_id, command_key)
        if existing is not None:
            _require_same_request(message, existing)
            return _replay(existing)
        subscriber = _consented_subscriber(db, business_id)
        digest = _digest(message, subscriber)
        inserted = db.execute(
            text("""
                INSERT INTO mobile.applink_sms_command (
                    business_id, user_id, command_key, request_digest, subscriber_id,
                    masked_address, state
                ) VALUES (
                    :business, :user, :key, :digest, :subscriber, :masked, 'PENDING'
                )
                ON CONFLICT (business_id, user_id, command_key) DO NOTHING
                RETURNING state
            """),
            {
                "business": business_id,
                "user": user_id,
                "key": command_key,
                "digest": digest,
                "subscriber": subscriber,
                "masked": mask_address(subscriber),
            },
        ).first()
        if inserted is None:
            raced = _lock_command(db, business_id, user_id, command_key)
            if raced is None:
                raise ApiError(503, "APPLINK_UNAVAILABLE", "The SMS request could not be recorded.")
            _require_same_request(message, raced)
            return _replay(raced)

    try:
        # Carrier-issued masked subscriberIds are opaque tokens; sending them
        # through to_tel_address would strip ``-``, whitespace and ``()``. Pass
        # the stored subscriber verbatim and match the echo the same way.
        result = client.send_sms(
            SmsSendRequest(
                message=message,
                destinationAddresses=[subscriber],
                deliveryStatusRequest="1",
            ),
            preserve_addresses=True,
        )
    except ApplinkNotProvisioned as exc:
        _finish(engine, business_id, user_id, command_key, "REJECTED", None, "UNCONFIGURED")
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier SMS service is not configured."
        ) from exc
    except (ApplinkTimeoutError, ApplinkTransportError) as exc:
        _finish(engine, business_id, user_id, command_key, "UNKNOWN", None, type(exc).__name__)
        raise ApiError(
            503,
            "APPLINK_UNKNOWN",
            "The carrier outcome is unknown. This request will not be sent again.",
        ) from exc
    except ApplinkPlatformError as exc:
        _finish(engine, business_id, user_id, command_key, "REJECTED", None, exc.status_code)
        raise ApiError(502, "APPLINK_REJECTED", "Carrier did not accept the SMS.") from exc

    request_id = (result.requestId or "").strip()
    stored_request = request_id if 0 < len(request_id) <= 200 else None
    destination = result.destinationResponses[0] if len(result.destinationResponses) == 1 else None
    message_id = safe_message_id(destination.messageId if destination is not None else None)
    echoed = destination.address if destination is not None else None
    carrier_accepted = (
        result.statusCode == SUCCESS
        and stored_request is not None
        and destination is not None
        and destination.statusCode == SUCCESS
    )
    # S1000 with an address we cannot prove is ambiguous. It is not a carrier
    # rejection, and it is not sent again. The match tolerates a leading ``+``
    # on either side but preserves all other characters, so masked opaque
    # subscriberIds are compared byte-for-byte.
    if carrier_accepted and not tel_addresses_equal(echoed, subscriber):
        logger.info("applink_sms_unconfirmed request_id=%s", request_id)
        if not _finish(
            engine,
            business_id,
            user_id,
            command_key,
            "UNKNOWN",
            stored_request,
            SUCCESS,
            message_id=message_id,
        ):
            raise ApiError(
                503,
                "APPLINK_UNKNOWN",
                "The carrier outcome is unknown. This request will not be sent again.",
            )
        raise ApiError(
            503,
            "APPLINK_UNKNOWN",
            "The carrier accepted an address that could not be confirmed. "
            "This request will not be sent again.",
        )
    if not carrier_accepted:
        status = destination.statusCode if destination is not None else result.statusCode
        _finish(
            engine,
            business_id,
            user_id,
            command_key,
            "REJECTED",
            stored_request,
            status or "REJECTED",
            message_id=message_id,
        )
        raise ApiError(502, "APPLINK_REJECTED", "Carrier did not accept the SMS.")

    logger.info("applink_sms_accepted request_id=%s", request_id)
    if not _finish(
        engine,
        business_id,
        user_id,
        command_key,
        "ACCEPTED",
        request_id,
        SUCCESS,
        message_id=message_id,
    ):
        raise ApiError(
            503,
            "APPLINK_UNKNOWN",
            "The carrier outcome is unknown. This request will not be sent again.",
        )
    return _accepted_view(request_id, mask_address(subscriber))


def list_unresolved_sms_commands(
    engine: Engine, *, business_id: UUID, user_id: UUID
) -> list[SmsCommandView]:
    with _manager_transaction(engine, business_id, user_id) as db:
        _require_sms_storage(db)
        rows = (
            db.execute(
                text("""
                    SELECT command_key, state, masked_address, request_id,
                           carrier_status, created_at
                      FROM mobile.applink_sms_command
                     WHERE business_id = :business AND state IN ('PENDING', 'UNKNOWN')
                     ORDER BY created_at
                """),
                {"business": business_id},
            )
            .mappings()
            .all()
        )
    now = datetime.now(UTC)
    return [
        SmsCommandView(
            command_key=row["command_key"],
            state=row["state"],
            stale=row["state"] == "UNKNOWN" or _aware(row["created_at"]) <= now - _STALE_AFTER,
            masked_address=row["masked_address"],
            request_id=row["request_id"],
            carrier_status=row["carrier_status"],
            created_at=row["created_at"],
        )
        for row in rows
    ]


@contextmanager
def _manager_transaction(engine: Engine, business_id: UUID, user_id: UUID) -> Iterator[Connection]:
    with engine.begin() as db:
        set_scope(db, "user_id", user_id)
        set_scope(db, "business_id", business_id)
        role = db.execute(
            text("""
                SELECT role FROM mobile.membership
                 WHERE business_id = :business AND user_id = :user
            """),
            {"business": business_id, "user": user_id},
        ).scalar_one_or_none()
        if role not in _MANAGERS:
            raise ApiError(
                403,
                "APPLINK_FORBIDDEN",
                "Only the business owner or risk officer may manage carrier billing "
                "or phone linking.",
            )
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
            {"scope": f"applink-sms:{business_id}"},
        )
        yield db


def _require_sms_storage(db: Connection) -> None:
    """Fail closed when migration 0036 is not on this database.

    The carrier is not called. The error is the existing unavailable code, not a
    database outage and not a SQL message.
    """
    ready = db.execute(
        text("""
            SELECT to_regclass('mobile.applink_sms_command') IS NOT NULL
               AND to_regprocedure('mobile.applink_claim_sms_attempt(uuid,uuid)') IS NOT NULL
        """)
    ).scalar_one()
    if not ready:
        raise ApiError(409, "APPLINK_UNAVAILABLE", "Direct SMS is not available.")


def _lock_command(db: Connection, business_id: UUID, user_id: UUID, command_key: UUID):
    return (
        db.execute(
            text("""
                SELECT state, request_digest, subscriber_id, masked_address, request_id
                  FROM mobile.applink_sms_command
                 WHERE business_id = :business AND user_id = :user AND command_key = :key
                 FOR UPDATE
            """),
            {"business": business_id, "user": user_id, "key": command_key},
        )
        .mappings()
        .one_or_none()
    )


def _claim_attempt(db: Connection, business_id: UUID, user_id: UUID) -> bool:
    try:
        return bool(
            db.execute(
                text("SELECT mobile.applink_claim_sms_attempt(:business, :user)"),
                {"business": business_id, "user": user_id},
            ).scalar_one()
        )
    except SQLAlchemyError as exc:
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "The SMS request could not be recorded."
        ) from exc


def _consented_subscriber(db: Connection, business_id: UUID) -> str:
    row = (
        db.execute(
            text("""
                SELECT subscriber_id, state, consented_at
                  FROM mobile.applink_subscription
                 WHERE business_id = :business
                 FOR SHARE
            """),
            {"business": business_id},
        )
        .mappings()
        .one_or_none()
    )
    if (
        row is None
        or row["state"] not in {"REGISTERED", "TRIAL"}
        or not row["subscriber_id"]
        or row["consented_at"] is None
    ):
        raise ApiError(
            409,
            "SUBSCRIBER_NOT_CONSENTED",
            "Business does not have an active consented subscriber for SMS alerts.",
        )
    address = sms_carrier_address(row["subscriber_id"])
    if address is None:
        raise ApiError(409, "SUBSCRIBER_NOT_CONSENTED", "Invalid SMS subscriber address.")
    return address


def _digest(message: str, subscriber: str) -> bytes:
    return sha256(json.dumps([message, subscriber], separators=(",", ":")).encode()).digest()


def _require_same_request(message: str, existing) -> None:
    if bytes(existing["request_digest"]) != _digest(message, existing["subscriber_id"]):
        raise ApiError(
            409,
            "IDEMPOTENCY_CONFLICT",
            "This request key already belongs to a different request.",
        )


def _replay(existing) -> SmsAlertResultView:
    state = existing["state"]
    if state == "ACCEPTED":
        return _accepted_view(existing["request_id"], existing["masked_address"])
    if state == "REJECTED":
        raise ApiError(502, "APPLINK_REJECTED", "Carrier did not accept the SMS.")
    if state == "UNKNOWN":
        raise ApiError(
            503,
            "APPLINK_UNKNOWN",
            "The carrier outcome is unknown. This request will not be sent again.",
        )
    raise ApiError(
        409,
        "APPLINK_IN_PROGRESS",
        "This SMS request is still in progress and will not be sent again.",
    )


def _finish(
    engine: Engine,
    business_id: UUID,
    user_id: UUID,
    command_key: UUID,
    state: str,
    request_id: str | None,
    carrier_status: str | None,
    *,
    message_id: str | None = None,
) -> bool:
    with _manager_transaction(engine, business_id, user_id) as db:
        updated = db.execute(
            text("""
                UPDATE mobile.applink_sms_command
                   SET state = :state,
                       request_id = :request,
                       message_id = :message,
                       carrier_status = :status,
                       updated_at = clock_timestamp()
                 WHERE business_id = :business
                   AND user_id = :user
                   AND command_key = :key
                   AND state = 'PENDING'
                RETURNING masked_address
            """),
            {
                "state": state,
                "request": request_id,
                "message": message_id,
                "status": (carrier_status or "")[:40] or None,
                "business": business_id,
                "user": user_id,
                "key": command_key,
            },
        ).first()
        if updated is None or state != "ACCEPTED":
            return updated is not None
        db.execute(
            text("""
                INSERT INTO mobile.applink_sms_log (
                    id, business_id, direction, request_id, masked_address, delivery_status
                ) VALUES (:id, :business, 'MT', :request, :masked, NULL)
            """),
            {
                "id": uuid4(),
                "business": business_id,
                "request": request_id,
                "masked": updated.masked_address,
            },
        )
    return True


def _accepted_view(request_id: str, masked: str) -> SmsAlertResultView:
    return SmsAlertResultView(
        sent=True,
        accepted=True,
        delivery_confirmed=False,
        request_id=request_id,
        masked_address=masked,
    )


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
