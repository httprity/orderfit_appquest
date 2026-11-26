"""Server-side Applink workflows: OTP subscription linking, CaaS ledger, SMS alerts, USSD."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, text

from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkSettings
from orderfit_mobile.applink.models import (
    CaasDebitRequest,
    CaasOtpVerifyRequest,
    OtpApplicationMetaData,
    OtpRequest,
    OtpVerifyRequest,
    SmsSendRequest,
    has_subscription_status,
    mask_address,
    mask_display_msisdn,
    to_tel_address,
)
from orderfit_mobile.applink.status import (
    ApplinkNotProvisioned,
    ApplinkPlatformError,
    ApplinkTimeoutError,
    ApplinkTransportError,
)
from orderfit_mobile.contracts.applink import (
    ChargeOtpRequest,
    ChargeStartRequest,
    ChargeView,
    OtpAttemptView,
    PlanView,
    SmsAlertResultView,
    SubscriptionOtpRequest,
    SubscriptionOtpVerifyRequest,
    SubscriptionView,
)
from orderfit_mobile.errors import ApiError

logger = logging.getLogger("orderfit_mobile.applink")


def _digest(payload: object) -> bytes:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).digest()


def _plan_view(settings: ApplinkSettings) -> PlanView:
    return PlanView(
        name=settings.subscription_plan_name,
        amount_bdt=settings.subscription_amount_bdt,
        frequency=settings.subscription_frequency,
    )


def _require_disclosed_price(amount_bdt: str, label: str) -> str:
    cleaned = amount_bdt.strip()
    if not cleaned or cleaned.upper() == "TBD":
        raise ApiError(
            409,
            "APPLINK_PRICE_TBD",
            f"{label} pricing is not yet confirmed. Action is unavailable.",
        )
    return cleaned


def _resolve_caas_amount(settings: ApplinkSettings, purpose: str) -> str:
    if purpose == "decision_report_export":
        return _require_disclosed_price(settings.caas_report_amount_bdt, "One-off report export")
    raise ApiError(422, "UNKNOWN_CHARGE_PURPOSE", "Unsupported charge purpose.")


def _admit_otp_send(db: Connection, tel: str, peer: str) -> None:
    scopes = [
        (sha256(f"msisdn:{tel}".encode()).digest(), 5),
        (sha256(f"peer:{peer}".encode()).digest(), 20),
    ]
    db.execute(
        text(
            "DELETE FROM mobile.applink_otp_window WHERE starts_at < now() - interval '15 minutes'"
        )
    )
    for scope, limit in scopes:
        admitted = db.execute(
            text("""
                INSERT INTO mobile.applink_otp_window (scope, starts_at, attempts)
                VALUES (:scope, date_bin('5 minutes', now(), '2000-01-01'::timestamptz), 1)
                ON CONFLICT (scope, starts_at) DO UPDATE
                    SET attempts = applink_otp_window.attempts + 1
                    WHERE applink_otp_window.attempts < :limit
                RETURNING attempts
            """),
            {"scope": scope, "limit": limit},
        ).scalar_one_or_none()
        if admitted is None:
            raise ApiError(
                429,
                "APPLINK_OTP_RATE_LIMITED",
                "Too many OTP requests. Please wait before requesting another PIN.",
                {"Retry-After": "300"},
            )


def get_subscription(
    db: Connection, business_id: UUID, settings: ApplinkSettings
) -> SubscriptionView:
    row = (
        db.execute(
            text("""
                SELECT state, msisdn_display, plan_name, amount_bdt, frequency, confirmed_at
                  FROM mobile.applink_subscription
                 WHERE business_id = :business
            """),
            {"business": business_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return SubscriptionView(
            state="NOT_LINKED",
            msisdn_display=None,
            plan=_plan_view(settings),
            confirmed_at=None,
        )
    return SubscriptionView(
        state=row["state"],
        msisdn_display=row["msisdn_display"],
        plan=PlanView(
            name=settings.subscription_plan_name,
            amount_bdt=settings.subscription_amount_bdt,
            frequency=settings.subscription_frequency,
        ),
        confirmed_at=row["confirmed_at"],
    )


def request_subscription_otp(
    db: Connection,
    *,
    business_id: UUID,
    user_id: UUID,
    command_key: UUID,
    body: SubscriptionOtpRequest,
    peer: str,
    settings: ApplinkSettings,
    client: ApplinkClient,
) -> OtpAttemptView:
    _require_disclosed_price(settings.subscription_amount_bdt, "Subscription")
    tel = to_tel_address(body.msisdn)
    req_digest = _digest({"msisdn": tel, "consent_text": body.consent_text})

    existing = (
        db.execute(
            text("""
                SELECT attempt_id, expires_at, request_digest
                  FROM mobile.applink_otp_attempt
                 WHERE business_id = :business
                   AND user_id = :user
                   AND command_key = :cmd
            """),
            {"business": business_id, "user": user_id, "cmd": command_key},
        )
        .mappings()
        .one_or_none()
    )
    if existing is not None:
        if bytes(existing["request_digest"]) != req_digest:
            raise ApiError(
                409,
                "IDEMPOTENCY_CONFLICT",
                "Idempotency key already used with different request data.",
            )
        return OtpAttemptView(
            attempt_id=existing["attempt_id"],
            expires_at=existing["expires_at"],
        )

    _admit_otp_send(db, tel, peer)

    try:
        res = client.otp_request(
            OtpRequest(
                subscriberId=tel,
                applicationMetaData=OtpApplicationMetaData(client="MOBILEAPP"),
            )
        )
    except ApplinkNotProvisioned as exc:
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier OTP service is not configured."
        ) from exc
    except (ApplinkTimeoutError, ApplinkTransportError) as exc:
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier OTP service is temporarily unavailable."
        ) from exc
    except ApplinkPlatformError as exc:
        if exc.status_code == "E1343":
            raise ApiError(
                422, "NUMBER_NOT_ELIGIBLE", "This number is not eligible in the current stage."
            ) from exc
        raise ApiError(
            502 if not exc.retryable else 503,
            f"APPLINK_{exc.status_code}",
            "Carrier rejected the OTP request.",
        ) from exc

    if not res.referenceNo:
        raise ApiError(502, "APPLINK_INVALID_RESPONSE", "Carrier did not return an OTP reference.")

    attempt_id = uuid4()
    expires_at = datetime.now(UTC) + timedelta(minutes=5)
    display = mask_display_msisdn(tel) or "8801•••••"

    db.execute(
        text("""
            INSERT INTO mobile.applink_otp_attempt (
                attempt_id, business_id, user_id, command_key, request_digest,
                subscriber_id, msisdn_display, reference_no, consent_text, expires_at
            )
            VALUES (
                :attempt_id, :business, :user, :cmd, :digest,
                :sub, :display, :ref, :consent, :expires
            )
        """),
        {
            "attempt_id": attempt_id,
            "business": business_id,
            "user": user_id,
            "cmd": command_key,
            "digest": req_digest,
            "sub": tel,
            "display": display,
            "ref": res.referenceNo,
            "consent": body.consent_text,
            "expires": expires_at,
        },
    )
    return OtpAttemptView(attempt_id=attempt_id, expires_at=expires_at)


def verify_subscription_otp(
    db: Connection,
    *,
    business_id: UUID,
    user_id: UUID,
    body: SubscriptionOtpVerifyRequest,
    settings: ApplinkSettings,
    client: ApplinkClient,
) -> SubscriptionView:
    row = (
        db.execute(
            text("""
                SELECT attempt_id, subscriber_id, msisdn_display, reference_no,
                       consent_text, expires_at, attempts, max_attempts, verified_at
                  FROM mobile.applink_otp_attempt
                 WHERE attempt_id = :attempt_id
                   AND business_id = :business
                   AND user_id = :user
                 FOR UPDATE
            """),
            {"attempt_id": body.attempt_id, "business": business_id, "user": user_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "OTP_ATTEMPT_NOT_FOUND", "OTP verification session was not found.")
    if row["verified_at"] is not None:
        return get_subscription(db, business_id, settings)
    if row["expires_at"] <= datetime.now(UTC):
        raise ApiError(422, "OTP_EXPIRED", "This verification PIN has expired. Request a new one.")
    if row["attempts"] >= row["max_attempts"]:
        raise ApiError(
            429, "OTP_ATTEMPTS_EXCEEDED", "Too many failed OTP attempts. Request a new PIN."
        )

    db.execute(
        text("""
            UPDATE mobile.applink_otp_attempt
               SET attempts = attempts + 1
             WHERE attempt_id = :attempt_id
        """),
        {"attempt_id": body.attempt_id},
    )

    try:
        res = client.otp_verify(OtpVerifyRequest(referenceNo=row["reference_no"], otp=body.otp))
    except ApplinkNotProvisioned as exc:
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier OTP verification is not configured."
        ) from exc
    except (ApplinkTimeoutError, ApplinkTransportError) as exc:
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier OTP verification is temporarily unavailable."
        ) from exc
    except ApplinkPlatformError as exc:
        if exc.status_code == "E1850":
            raise ApiError(
                422, "INVALID_OTP", "Incorrect PIN. Check your SMS and try again."
            ) from exc
        if exc.status_code == "E1851":
            raise ApiError(422, "OTP_EXPIRED", "This verification PIN has expired.") from exc
        raise ApiError(502, f"APPLINK_{exc.status_code}", "Carrier could not verify PIN.") from exc

    subscriber_id = res.subscriberId or row["subscriber_id"]
    state = "REGISTERED" if has_subscription_status(res, "REGISTERED") else "REG_PENDING"
    now = datetime.now(UTC)
    confirmed_at = now if state == "REGISTERED" else None
    display = mask_display_msisdn(subscriber_id) or row["msisdn_display"]

    db.execute(
        text("""
            UPDATE mobile.applink_otp_attempt
               SET verified_at = :now
             WHERE attempt_id = :attempt_id
        """),
        {"now": now, "attempt_id": body.attempt_id},
    )
    db.execute(
        text("""
            INSERT INTO mobile.applink_subscription (
                business_id, state, subscriber_id, msisdn_display,
                plan_name, amount_bdt, frequency, consent_text,
                consented_by, consented_at, confirmed_at, updated_at
            )
            VALUES (
                :business, :state, :sub, :display,
                :plan_name, :amount, :freq, :consent,
                :user, :now, :confirmed_at, :now
            )
            ON CONFLICT (business_id) DO UPDATE
               SET state = EXCLUDED.state,
                   subscriber_id = EXCLUDED.subscriber_id,
                   msisdn_display = EXCLUDED.msisdn_display,
                   plan_name = EXCLUDED.plan_name,
                   amount_bdt = EXCLUDED.amount_bdt,
                   frequency = EXCLUDED.frequency,
                   consent_text = EXCLUDED.consent_text,
                   consented_by = EXCLUDED.consented_by,
                   consented_at = EXCLUDED.consented_at,
                   confirmed_at = COALESCE(
                       EXCLUDED.confirmed_at, applink_subscription.confirmed_at
                   ),
                   updated_at = EXCLUDED.updated_at
        """),
        {
            "business": business_id,
            "state": state,
            "sub": subscriber_id,
            "display": display,
            "plan_name": settings.subscription_plan_name,
            "amount": settings.subscription_amount_bdt,
            "freq": settings.subscription_frequency,
            "consent": row["consent_text"],
            "user": user_id,
            "now": now,
            "confirmed_at": confirmed_at,
        },
    )
    return get_subscription(db, business_id, settings)


def cancel_subscription(
    db: Connection,
    *,
    business_id: UUID,
    settings: ApplinkSettings,
    client: ApplinkClient,
) -> SubscriptionView:
    row = (
        db.execute(
            text("""
                SELECT subscriber_id, state
                  FROM mobile.applink_subscription
                 WHERE business_id = :business
            """),
            {"business": business_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None or not row["subscriber_id"]:
        return get_subscription(db, business_id, settings)

    try:
        res = client.unregister(row["subscriber_id"])
    except ApplinkNotProvisioned as exc:
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier subscription service is not configured."
        ) from exc
    except (ApplinkTimeoutError, ApplinkTransportError) as exc:
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier subscription service is temporarily unavailable."
        ) from exc
    except ApplinkPlatformError as exc:
        raise ApiError(502, f"APPLINK_{exc.status_code}", "Carrier failed to unsubscribe.") from exc

    new_state = "UNREGISTERED" if has_subscription_status(res, "UNREGISTERED") else row["state"]
    db.execute(
        text("""
            UPDATE mobile.applink_subscription
               SET state = :state, updated_at = clock_timestamp()
             WHERE business_id = :business
        """),
        {"state": new_state, "business": business_id},
    )
    return get_subscription(db, business_id, settings)


def _charge_view(row) -> ChargeView:
    return ChargeView(
        charge_id=row["charge_id"],
        state=row["state"],
        amount_bdt=row["amount_bdt"],
        purpose=row["purpose"],
    )


def start_caas_charge(
    engine: Engine,
    *,
    business_id: UUID,
    user_id: UUID,
    command_key: UUID,
    body: ChargeStartRequest,
    settings: ApplinkSettings,
    client: ApplinkClient,
) -> ChargeView:
    """Two-step CaaS step 1: persist externalTrxId BEFORE calling /caas/direct/debit."""
    amount = _resolve_caas_amount(settings, body.purpose)
    req_digest = _digest({"purpose": body.purpose, "amount": amount})

    with engine.begin() as db:
        db.execute(
            text("SELECT set_config('mobile.user_id', :v, true)"), {"v": str(user_id)}
        )
        db.execute(
            text("SELECT set_config('mobile.business_id', :v, true)"), {"v": str(business_id)}
        )
        existing = (
            db.execute(
                text("""
                    SELECT charge_id, state, amount_bdt, purpose, request_digest
                      FROM mobile.applink_charge
                     WHERE business_id = :business
                       AND created_by = :user
                       AND command_key = :cmd
                """),
                {"business": business_id, "user": user_id, "cmd": command_key},
            )
            .mappings()
            .one_or_none()
        )
        if existing is not None:
            if bytes(existing["request_digest"]) != req_digest:
                raise ApiError(
                    409,
                    "IDEMPOTENCY_CONFLICT",
                    "Idempotency key already used with different charge inputs.",
                )
            return _charge_view(existing)

        sub = (
            db.execute(
                text("""
                    SELECT subscriber_id, state
                      FROM mobile.applink_subscription
                     WHERE business_id = :business
                """),
                {"business": business_id},
            )
            .mappings()
            .one_or_none()
        )
        if sub is None or sub["state"] not in {"REGISTERED", "TRIAL"} or not sub["subscriber_id"]:
            raise ApiError(
                409,
                "SUBSCRIPTION_REQUIRED",
                "Link an active Banglalink number before initiating a carrier charge.",
            )
        subscriber_id = sub["subscriber_id"]
        charge_id = f"chg_{uuid4().hex[:24]}"
        external_trx_id = uuid4().hex

        # Persist BEFORE contacting Applink so a timeout never causes a second debit.
        db.execute(
            text("""
                INSERT INTO mobile.applink_charge (
                    charge_id, business_id, created_by, command_key, request_digest,
                    external_trx_id, subscriber_id, purpose, amount_bdt, state
                )
                VALUES (
                    :charge_id, :business, :user, :cmd, :digest,
                    :trx, :sub, :purpose, :amount, 'UNKNOWN'
                )
            """),
            {
                "charge_id": charge_id,
                "business": business_id,
                "user": user_id,
                "cmd": command_key,
                "digest": req_digest,
                "trx": external_trx_id,
                "sub": subscriber_id,
                "purpose": body.purpose,
                "amount": amount,
            },
        )

    final_state = "UNKNOWN"
    request_correlator: str | None = None
    internal_trx_id: str | None = None
    platform_exc: ApiError | None = None

    try:
        res = client.caas_debit(
            CaasDebitRequest(
                externalTrxId=external_trx_id,
                amount=amount,
                subscriberId=subscriber_id,
            )
        )
        request_correlator = res.requestCorrelator
        internal_trx_id = res.internalTrxId
        final_state = "PENDING_OTP" if request_correlator else "UNKNOWN"
    except ApplinkNotProvisioned as exc:
        final_state = "FAILED"
        platform_exc = ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier billing is not configured."
        )
        platform_exc.__cause__ = exc
    except (ApplinkTimeoutError, ApplinkTransportError):
        # Never retry step 1 on timeout; expose UNKNOWN so reconciliation handles it.
        final_state = "UNKNOWN"
    except ApplinkPlatformError as exc:
        final_state = "FAILED"
        if exc.status_code == "E1326":
            platform_exc = ApiError(
                422, "INSUFFICIENT_BALANCE", "Insufficient carrier balance for this payment."
            )
        else:
            platform_exc = ApiError(
                502, f"APPLINK_{exc.status_code}", "Carrier could not initiate the payment."
            )

    with engine.begin() as db:
        db.execute(
            text("SELECT set_config('mobile.user_id', :v, true)"), {"v": str(user_id)}
        )
        db.execute(
            text("SELECT set_config('mobile.business_id', :v, true)"), {"v": str(business_id)}
        )
        db.execute(
            text("""
                UPDATE mobile.applink_charge
                   SET state = :state,
                       request_correlator = COALESCE(:corr, request_correlator),
                       internal_trx_id = COALESCE(:internal, internal_trx_id),
                       updated_at = clock_timestamp()
                 WHERE charge_id = :charge_id
            """),
            {
                "state": final_state,
                "corr": request_correlator,
                "internal": internal_trx_id,
                "charge_id": charge_id,
            },
        )

    if platform_exc is not None:
        raise platform_exc
    return ChargeView(
        charge_id=charge_id,
        state=final_state,
        amount_bdt=amount,
        purpose=body.purpose,
    )


def confirm_caas_charge(
    db: Connection,
    *,
    business_id: UUID,
    charge_id: str,
    body: ChargeOtpRequest,
    client: ApplinkClient,
) -> ChargeView:
    row = (
        db.execute(
            text("""
                SELECT charge_id, subscriber_id, request_correlator, purpose, amount_bdt, state
                  FROM mobile.applink_charge
                 WHERE charge_id = :charge_id AND business_id = :business
                 FOR UPDATE
            """),
            {"charge_id": charge_id, "business": business_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "CHARGE_NOT_FOUND", "Charge record not found.")
    if row["state"] == "PAID":
        return _charge_view(row)
    if row["state"] == "FAILED":
        raise ApiError(409, "CHARGE_CLOSED", "This charge failed and cannot be confirmed.")
    if not row["request_correlator"]:
        raise ApiError(409, "CHARGE_NO_CORRELATOR", "Charge cannot proceed without correlator.")

    try:
        client.caas_otp_verify(
            CaasOtpVerifyRequest(
                referenceNo=row["request_correlator"],
                otp=body.otp,
                sourceAddress=row["subscriber_id"],
            )
        )
    except ApplinkNotProvisioned as exc:
        raise ApiError(
            503, "APPLINK_UNAVAILABLE", "Carrier billing verification is not configured."
        ) from exc
    except (ApplinkTimeoutError, ApplinkTransportError):
        db.execute(
            text("""
                UPDATE mobile.applink_charge
                   SET state = 'UNKNOWN', updated_at = clock_timestamp()
                 WHERE charge_id = :charge_id
            """),
            {"charge_id": charge_id},
        )
        return ChargeView(
            charge_id=row["charge_id"],
            state="UNKNOWN",
            amount_bdt=row["amount_bdt"],
            purpose=row["purpose"],
        )
    except ApplinkPlatformError as exc:
        if exc.status_code == "E1850":
            # Same correlator remains valid for retry.
            raise ApiError(422, "INVALID_OTP", "Incorrect OTP. Please re-enter the PIN.") from exc
        if exc.status_code == "E1851":
            db.execute(
                text("""
                    UPDATE mobile.applink_charge
                       SET state = 'FAILED', updated_at = clock_timestamp()
                     WHERE charge_id = :charge_id
                """),
                {"charge_id": charge_id},
            )
            raise ApiError(422, "OTP_EXPIRED", "Payment OTP expired. Start a new charge.") from exc
        raise ApiError(
            502, f"APPLINK_{exc.status_code}", "Carrier rejected payment verification."
        ) from exc

    # Step 2 succeeded; settlement is authoritative ONLY via charging notification -> SUBMITTED.
    db.execute(
        text("""
            UPDATE mobile.applink_charge
               SET state = 'SUBMITTED', updated_at = clock_timestamp()
             WHERE charge_id = :charge_id AND state <> 'PAID'
        """),
        {"charge_id": charge_id},
    )
    return ChargeView(
        charge_id=row["charge_id"],
        state="SUBMITTED",
        amount_bdt=row["amount_bdt"],
        purpose=row["purpose"],
    )


def get_caas_charge(db: Connection, *, business_id: UUID, charge_id: str) -> ChargeView:
    row = (
        db.execute(
            text("""
                SELECT charge_id, state, amount_bdt, purpose
                  FROM mobile.applink_charge
                 WHERE charge_id = :charge_id AND business_id = :business
            """),
            {"charge_id": charge_id, "business": business_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "CHARGE_NOT_FOUND", "Charge record not found.")
    return _charge_view(row)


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
                 WHERE business_id = :business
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
