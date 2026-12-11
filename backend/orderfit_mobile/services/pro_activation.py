"""Durable owner-approved OrderFit Pro activation and the local plan projection."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from hmac import digest
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from orderfit_mobile.applink.callback_auth import configured_token
from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkService, ApplinkSettings
from orderfit_mobile.applink.models import (
    OtpApplicationMetaData,
    OtpRequest,
    OtpVerifyRequest,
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
    OtpAttemptView,
    PlanView,
    SignupTerms,
    SubscriptionOtpRequest,
    SubscriptionOtpVerifyRequest,
    SubscriptionView,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.identity import set_scope

logger = logging.getLogger(__name__)

PROVIDER_ERRORS = (
    ApplinkNotProvisioned,
    ApplinkPlatformError,
    ApplinkTimeoutError,
    ApplinkTransportError,
    ValidationError,
    UnicodeError,
)
ERRORS = {
    "APPLINK_UNAVAILABLE": (503, "Carrier signup is unavailable."),
    "APPLINK_PRICE_TBD": (409, "Subscription pricing is not yet confirmed."),
    "APPLINK_TERMS_CHANGED": (409, "Review and accept the current subscription terms."),
    "NUMBER_NOT_ELIGIBLE": (422, "This number is not eligible for carrier signup."),
    "INVALID_OTP": (422, "Incorrect PIN. Check your SMS and try again."),
    "OTP_EXPIRED": (410, "This PIN has expired. Request a new PIN."),
    "OTP_ATTEMPTS_EXCEEDED": (409, "Too many failed attempts. Request a new PIN."),
    "OTP_ATTEMPT_NOT_FOUND": (404, "The verification session was not found."),
    "IDEMPOTENCY_CONFLICT": (409, "This request key already belongs to a different request."),
    "APPLINK_SIGNUP_PENDING": (
        409,
        "This business has a subscription or an activation in progress.",
    ),
    "APPLINK_NUMBER_RESERVED": (409, "This billing number is unavailable."),
    "APPLINK_ALREADY_SUBSCRIBED": (
        409,
        "This number already has an OrderFit Pro subscription with the carrier.",
    ),
}
REQUIRED_SERVICES = (
    ApplinkService.OTP_REQUEST,
    ApplinkService.OTP_VERIFY,
    ApplinkService.SUBSCRIPTION_CHARGING_INFO,
    ApplinkService.SUBSCRIPTION_SEND,
)


def _error(code: str) -> ApiError:
    status, message = ERRORS[code]
    return ApiError(status, code, message)


def _hash(payload: object) -> bytes:
    return sha256(json.dumps(payload, separators=(",", ":")).encode()).digest()


def _terms(settings: ApplinkSettings) -> SignupTerms | None:
    amount = settings.subscription_amount_bdt.strip()
    name = settings.subscription_plan_name.strip()
    if (
        not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", amount)
        or not any(c in "123456789" for c in amount)
        or not name
        or len(name) > 120
        or settings.subscription_frequency not in {"daily", "weekly", "monthly"}
    ):
        return None
    period = {"daily": "day", "weekly": "week", "monthly": "month"}[settings.subscription_frequency]
    consent = f"I agree to subscribe to {name} for BDT {amount} per {period} via Banglalink."
    return SignupTerms(
        version=_hash(["pro-v1", consent]).hex(),
        consent_text=consent,
        plan=PlanView(name=name, amount_bdt=amount, frequency=settings.subscription_frequency),
    )


def _services_enabled(settings: ApplinkSettings) -> bool:
    replay_key = _replay_key(settings)
    carrier_secret = settings.password.get_secret_value().encode() if settings.password else None
    return (
        replay_key is not None
        and replay_key != carrier_secret
        and all(settings.has_secure_endpoint(service) for service in REQUIRED_SERVICES)
    )


def _replay_key(settings: ApplinkSettings) -> bytes | None:
    key = settings.otp_replay_key
    if key is None or len(key.get_secret_value().strip().encode()) < 32:
        return None
    return key.get_secret_value().encode()


def _required_terms(settings: ApplinkSettings) -> SignupTerms:
    terms = _terms(settings)
    if terms is None:
        raise _error("APPLINK_PRICE_TBD")
    if not _services_enabled(settings):
        raise _error("APPLINK_UNAVAILABLE")
    return terms


def get_subscription(
    db: Connection,
    business_id: UUID,
    settings: ApplinkSettings,
    *,
    owner_id: UUID | None = None,
) -> SubscriptionView:
    row = (
        db.execute(
            text("""
        SELECT state, msisdn_display, plan_name, amount_bdt, frequency, confirmed_at,
               activation_id, consented_by, subscriber_id IS NOT NULL AS carrier_linked
          FROM mobile.applink_subscription WHERE business_id = :business
    """),
            {"business": business_id},
        )
        .mappings()
        .one_or_none()
    )
    terms = _terms(settings)
    state = row["state"] if row else "NOT_LINKED"
    signup_available = (
        state in {"NOT_LINKED", "UNREGISTERED", "INITIAL"}
        and terms is not None
        and _services_enabled(settings)
    )
    plan = (
        terms.plan
        if terms
        else PlanView(name="OrderFit Pro", amount_bdt="TBD", frequency="monthly")
    )
    attempt = None
    if row and state not in {"NOT_LINKED", "UNREGISTERED"}:
        plan = PlanView(
            name=row["plan_name"], amount_bdt=row["amount_bdt"], frequency=row["frequency"]
        )
        if owner_id and state == "INITIAL" and row["consented_by"] != owner_id:
            signup_available = False
        if owner_id and state == "INITIAL" and row["consented_by"] == owner_id:
            current = (
                db.execute(
                    text("""
                SELECT attempt_id, expires_at, phase, terms_version
                  FROM mobile.applink_otp_attempt
                 WHERE attempt_id = :id AND user_id = :owner AND phase IN ('READY', 'REQUESTING')
                   AND expires_at > clock_timestamp()
            """),
                    {"id": row["activation_id"], "owner": owner_id},
                )
                .mappings()
                .one_or_none()
            )
            if current and terms and current["terms_version"] == terms.version:
                attempt = OtpAttemptView(
                    attempt_id=current["attempt_id"],
                    expires_at=current["expires_at"],
                    status=current["phase"],
                )
    return SubscriptionView(
        state=state,
        cancel_available=bool(
            owner_id
            and row
            and row["carrier_linked"]
            and state in {"REG_PENDING", "REGISTERED", "TRIAL", "TEMPORARY_BLOCKED"}
        ),
        plan=plan,
        signup_terms=terms,
        signup_available=signup_available,
        sms_available=settings.has_secure_endpoint(ApplinkService.SMS_SEND)
        and bool(configured_token(settings, "sms_mo")),
        otp_attempt=attempt,
        msisdn_display=row["msisdn_display"] if row else None,
        confirmed_at=row["confirmed_at"] if row else None,
    )


@contextmanager
def _owner_transaction(engine: Engine, business: UUID, user: UUID) -> Iterator[Connection]:
    with engine.begin() as db:
        set_scope(db, "user_id", user)
        set_scope(db, "business_id", business)
        role = db.execute(
            text("""
            SELECT role FROM mobile.membership WHERE business_id = :business AND user_id = :user
        """),
            {"business": business, "user": user},
        ).scalar_one_or_none()
        if role != "owner":
            raise ApiError(403, "APPLINK_FORBIDDEN", "Only a business owner may activate Pro.")
        # Serialize business admission even when the subscription row does not yet exist.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
            {"scope": f"applink-pro:{business}"},
        )
        yield db


def _lock_subscription(db: Connection, business: UUID):
    return (
        db.execute(
            text("""
        SELECT s.state, s.activation_id,
               (SELECT a.phase FROM mobile.applink_otp_attempt AS a
                 WHERE a.attempt_id = s.activation_id) AS activation_phase
          FROM mobile.applink_subscription AS s
         WHERE s.business_id = :business FOR UPDATE OF s
    """),
            {"business": business},
        )
        .mappings()
        .one_or_none()
    )


def _otp_limits(db: Connection, address: str, user: UUID, peer: str) -> None:
    for scope, limit in ((f"number:{address}", 5), (f"actor:{user}", 10), (f"peer:{peer}", 20)):
        admitted = db.execute(
            text("""
            INSERT INTO mobile.applink_otp_window (scope, starts_at, attempts)
            VALUES (:scope, date_bin('5 minutes', now(), '2000-01-01'::timestamptz), 1)
            ON CONFLICT (scope, starts_at) DO UPDATE
               SET attempts = applink_otp_window.attempts + 1
             WHERE applink_otp_window.attempts < :limit
            RETURNING attempts
        """),
            {"scope": _hash(scope), "limit": limit},
        ).scalar_one_or_none()
        if admitted is None:
            raise ApiError(
                429,
                "APPLINK_OTP_RATE_LIMITED",
                "Wait before requesting another PIN.",
                {"Retry-After": "300"},
            )


def _close(db: Connection, attempt_id: UUID) -> None:
    db.execute(
        text("""
        UPDATE mobile.applink_subscription
           SET state = 'NOT_LINKED', billing_address = NULL, subscriber_id = NULL,
               msisdn_display = NULL, reconcile_after = NULL, updated_at = clock_timestamp()
         WHERE activation_id = :id
    """),
        {"id": attempt_id},
    )
    db.execute(
        text("""
        UPDATE mobile.applink_otp_attempt SET phase = 'CLOSED', reference_no = NULL
         WHERE attempt_id = :id
    """),
        {"id": attempt_id},
    )


def _send_receipt(row) -> OtpAttemptView:
    if row["send_error"]:
        raise _error(row["send_error"])
    return OtpAttemptView(
        attempt_id=row["attempt_id"],
        expires_at=row["expires_at"],
        status="READY" if row["sent"] else "REQUESTING",
    )


def request_subscription_otp(
    engine: Engine,
    *,
    business_id: UUID,
    user_id: UUID,
    command_key: UUID,
    body: SubscriptionOtpRequest,
    peer: str,
    settings: ApplinkSettings,
    client: ApplinkClient,
) -> OtpAttemptView:
    address = to_tel_address(body.msisdn)
    request_digest = _hash([address, body.terms_version])
    attempt_id = uuid4()
    with _owner_transaction(engine, business_id, user_id) as db:
        existing = (
            db.execute(
                text("""
            SELECT attempt_id, expires_at, request_digest, sent, send_error
              FROM mobile.applink_otp_attempt WHERE business_id = :business
               AND user_id = :user AND command_key = :key
        """),
                {"business": business_id, "user": user_id, "key": command_key},
            )
            .mappings()
            .one_or_none()
        )
        if existing:
            if bytes(existing["request_digest"]) != request_digest:
                raise _error("IDEMPOTENCY_CONFLICT")
            return _send_receipt(existing)

        terms = _required_terms(settings)
        if terms.version != body.terms_version:
            raise _error("APPLINK_TERMS_CHANGED")
        current = _lock_subscription(db, business_id)
        if current and current["state"] == "INITIAL":
            old = (
                db.execute(
                    text("""
                SELECT phase, terms_version, expires_at FROM mobile.applink_otp_attempt
                 WHERE attempt_id = :id
            """),
                    {"id": current["activation_id"]},
                )
                .mappings()
                .one_or_none()
            )
            if old and (
                old["expires_at"] <= datetime.now(UTC)
                or (old["phase"] == "READY" and old["terms_version"] != terms.version)
            ):
                _close(db, current["activation_id"])
                current = None
        if current and current["state"] not in {"NOT_LINKED", "UNREGISTERED"}:
            raise _error("APPLINK_SIGNUP_PENDING")
        _otp_limits(db, address, user_id, peer)
        expires_at = datetime.now(UTC) + timedelta(minutes=5)
        values = {
            "id": attempt_id,
            "business": business_id,
            "user": user_id,
            "key": command_key,
            "digest": request_digest,
            "address": address,
            "display": mask_display_msisdn(address),
            "consent": terms.consent_text,
            "version": terms.version,
            "expires": expires_at,
            "name": terms.plan.name,
            "amount": terms.plan.amount_bdt,
            "frequency": terms.plan.frequency,
        }
        db.execute(
            text("""
            INSERT INTO mobile.applink_otp_attempt (
                attempt_id, business_id, user_id, command_key, request_digest, subscriber_id,
                msisdn_display, consent_text, terms_version, phase, expires_at, consent_plan
            ) VALUES (:id, :business, :user, :key, :digest, :address,
                      :display, :consent, :version, 'REQUESTING', :expires,
                      jsonb_build_object('name', CAST(:name AS text), 'currency', 'BDT',
                          'amount', CAST(:amount AS text), 'frequency', CAST(:frequency AS text)))
        """),
            values,
        )
        try:
            db.execute(
                text("""
                INSERT INTO mobile.applink_subscription (
                    business_id, state, billing_address, msisdn_display, activation_id,
                    plan_name, amount_bdt, frequency, consent_text, consented_by, consented_at
                ) VALUES (:business, 'INITIAL', :address, :display, :id, :name, :amount,
                          :frequency, :consent, :user, clock_timestamp())
                ON CONFLICT (business_id) DO UPDATE
                    SET state = 'INITIAL', billing_address = EXCLUDED.billing_address,
                        subscriber_id = NULL, msisdn_display = EXCLUDED.msisdn_display,
                        activation_id = EXCLUDED.activation_id, plan_name = EXCLUDED.plan_name,
                        amount_bdt = EXCLUDED.amount_bdt, frequency = EXCLUDED.frequency,
                        consent_text = EXCLUDED.consent_text, consented_by = EXCLUDED.consented_by,
                        consented_at = EXCLUDED.consented_at, confirmed_at = NULL,
                        reconcile_after = NULL, updated_at = clock_timestamp()
            """),
                values,
            )
        except IntegrityError as exc:
            if getattr(exc.orig.diag, "constraint_name", None) == "applink_billing_reservation":
                raise _error("APPLINK_NUMBER_RESERVED") from None
            raise
        for scope in (f"number:{address}", f"business:{business_id}"):
            admitted = db.execute(
                text("""
                INSERT INTO mobile.applink_otp_cooldown (scope, available_after)
                VALUES (:scope, clock_timestamp() + interval '1 minute')
                ON CONFLICT (scope) DO UPDATE
                    SET available_after = EXCLUDED.available_after
                  WHERE applink_otp_cooldown.available_after <= clock_timestamp()
                RETURNING available_after
            """),
                {"scope": _hash(scope)},
            ).scalar_one_or_none()
            if admitted is None:
                raise ApiError(
                    429,
                    "APPLINK_OTP_COOLDOWN",
                    "Wait before requesting another PIN.",
                    {"Retry-After": "60"},
                )

    # The admission and exact consent are committed before the first carrier request.
    reference, error = _send_otp(client, address, business_id)

    with _owner_transaction(engine, business_id, user_id) as db:
        current = _lock_subscription(db, business_id)
        if current and current["activation_id"] == attempt_id and current["state"] == "INITIAL":
            if error:
                _close(db, attempt_id)
                db.execute(
                    text("""
                    UPDATE mobile.applink_otp_attempt SET send_error = :error WHERE attempt_id = :id
                """),
                    {"error": error, "id": attempt_id},
                )
            elif reference:
                db.execute(
                    text("""
                    UPDATE mobile.applink_otp_attempt
                       SET phase = 'READY', reference_no = :ref, sent = true
                     WHERE attempt_id = :id AND phase = 'REQUESTING'
                """),
                    {"ref": reference, "id": attempt_id},
                )
    return _send_receipt(
        {
            "attempt_id": attempt_id,
            "expires_at": expires_at,
            "sent": bool(reference),
            "send_error": error,
        }
    )


_LONG_DIGITS = re.compile(r"\d{10,}")


def _log_detail(value: object) -> str:
    # Carrier text is logged for diagnosis; long digit runs could be numbers or references.
    return _LONG_DIGITS.sub("<redacted>", str(value or ""))[:160]


def _send_otp(
    client: ApplinkClient, address: str, business_id: UUID
) -> tuple[str | None, str | None]:
    """Make the one carrier OTP request and log its sanitized outcome.

    Returns (referenceNo, send_error). Neither set means the outcome is unknown.
    """
    error = reference = None
    try:
        result = client.otp_request(
            OtpRequest(
                subscriberId=address,
                applicationMetaData=OtpApplicationMetaData(client="MOBILEAPP"),
            )
        )
        reference = result.referenceNo or None
        logger.info(
            "applink_otp_request business=%s result=%s status=%s detail=%s masked=%s",
            business_id,
            "SENT" if reference else "NO_REFERENCE",
            _log_detail(result.statusCode),
            _log_detail(result.statusDetail),
            mask_display_msisdn(address),
        )
    except ApplinkPlatformError as exc:
        if exc.status_code == "E1343":
            error = "NUMBER_NOT_ELIGIBLE"
        elif exc.status_code == "E1351":
            # The carrier sent no PIN: the number is already registered to this application.
            error = "APPLINK_ALREADY_SUBSCRIBED"
        elif exc.is_configuration or exc.status_code in {"E1312", "E1325", "E1856"}:
            error = "APPLINK_UNAVAILABLE"
        logger.warning(
            "applink_otp_request business=%s result=REJECTED status=%s detail=%s "
            "classified=%s masked=%s",
            business_id,
            _log_detail(exc.status_code),
            _log_detail(exc.status_detail),
            error or "UNKNOWN",
            mask_display_msisdn(address),
        )
    except ApplinkNotProvisioned:
        error = "APPLINK_UNAVAILABLE"
        logger.warning("applink_otp_request business=%s result=NOT_PROVISIONED", business_id)
    except PROVIDER_ERRORS as exc:
        logger.warning(
            "applink_otp_request business=%s result=UNKNOWN error=%s detail=%s masked=%s",
            business_id,
            type(exc).__name__,
            _log_detail(exc),
            mask_display_msisdn(address),
        )
    return reference, error


def verify_subscription_otp(
    engine: Engine,
    *,
    business_id: UUID,
    user_id: UUID,
    command_key: UUID,
    body: SubscriptionOtpVerifyRequest,
    settings: ApplinkSettings,
    client: ApplinkClient,
) -> SubscriptionView:
    # A keyed digest prevents recovering the six-digit PIN from a stored receipt.
    secret = _replay_key(settings)
    if secret is None:
        raise _error("APPLINK_UNAVAILABLE")
    fingerprint = digest(secret, f"{user_id}:{body.attempt_id}:{body.otp}".encode(), "sha256")
    command = {"business": business_id, "user": user_id, "key": command_key, "id": body.attempt_id}
    with _owner_transaction(engine, business_id, user_id) as db:
        prior = (
            db.execute(
                text("""
            SELECT request_digest, response, error_code FROM mobile.applink_verify_command
             WHERE business_id = :business AND user_id = :user AND command_key = :key
        """),
                command,
            )
            .mappings()
            .one_or_none()
        )
        if prior:
            if bytes(prior["request_digest"]) != fingerprint:
                raise _error("IDEMPOTENCY_CONFLICT")
            if prior["error_code"]:
                raise _error(prior["error_code"])
            if prior["response"]:
                return SubscriptionView.model_validate(prior["response"])
            return get_subscription(db, business_id, settings)

        current = _lock_subscription(db, business_id)
        row = (
            db.execute(
                text("""
            SELECT subscriber_id, reference_no, phase, terms_version, expires_at,
                   attempts, max_attempts
              FROM mobile.applink_otp_attempt
             WHERE attempt_id = :id AND user_id = :user AND business_id = :business
        """),
                command,
            )
            .mappings()
            .one_or_none()
        )
        if not row or not current or current["activation_id"] != body.attempt_id:
            raise _error("OTP_ATTEMPT_NOT_FOUND")
        if row["phase"] in {"VERIFYING", "SUBMITTED"}:
            raise _error("APPLINK_SIGNUP_PENDING")
        if row["expires_at"] <= datetime.now(UTC):
            raise _error("OTP_EXPIRED")
        if row["attempts"] >= row["max_attempts"]:
            raise _error("OTP_ATTEMPTS_EXCEEDED")
        if row["phase"] != "READY" or not row["reference_no"]:
            raise _error("APPLINK_SIGNUP_PENDING")
        terms = _required_terms(settings)
        if row["terms_version"] != terms.version:
            raise _error("APPLINK_TERMS_CHANGED")
        db.execute(
            text("""
            INSERT INTO mobile.applink_verify_command (
                business_id, user_id, command_key, request_digest
            )
            VALUES (:business, :user, :key, :digest)
        """),
            {**command, "digest": fingerprint},
        )
        db.execute(
            text("""
            UPDATE mobile.applink_otp_attempt SET phase = 'VERIFYING', attempts = attempts + 1
             WHERE attempt_id = :id
        """),
            command,
        )
        db.execute(
            text("""
            UPDATE mobile.applink_subscription
               SET state = 'REG_PENDING', updated_at = clock_timestamp()
             WHERE activation_id = :id
        """),
            command,
        )

    outcome = None
    subscriber = None
    try:
        result = client.otp_verify(OtpVerifyRequest(referenceNo=row["reference_no"], otp=body.otp))
        if result.subscriberId and re.fullmatch(r"tel:[^\s]{1,200}", result.subscriberId):
            subscriber = result.subscriberId
    except ApplinkPlatformError as exc:
        outcome = {
            "E1850": "INVALID_OTP",
            "E1851": "OTP_EXPIRED",
            "E1855": "OTP_EXPIRED",
            "E1856": "APPLINK_UNAVAILABLE",
        }.get(exc.status_code)
        if outcome is None and exc.is_configuration:
            outcome = "APPLINK_UNAVAILABLE"
    except ApplinkNotProvisioned:
        outcome = "APPLINK_UNAVAILABLE"
    except PROVIDER_ERRORS:
        pass

    with _owner_transaction(engine, business_id, user_id) as db:
        current = _lock_subscription(db, business_id)
        if (
            current
            and current["activation_id"] == body.attempt_id
            and current["state"] == "REG_PENDING"
            and current["activation_phase"] == "VERIFYING"
        ):
            if outcome in {"OTP_EXPIRED", "APPLINK_UNAVAILABLE"} or (
                outcome == "INVALID_OTP" and row["attempts"] + 1 >= row["max_attempts"]
            ):
                _close(db, body.attempt_id)
            elif outcome:
                db.execute(
                    text("""UPDATE mobile.applink_otp_attempt
                               SET phase = 'READY' WHERE attempt_id = :id"""),
                    command,
                )
                db.execute(
                    text("""
                    UPDATE mobile.applink_subscription
                       SET state = 'INITIAL', subscriber_id = NULL, reconcile_after = NULL
                     WHERE activation_id = :id
                """),
                    command,
                )
            elif subscriber:
                # A masked carrier identity is distinct from the normalized billing reservation.
                try:
                    with db.begin_nested():
                        db.execute(
                            text("""
                            UPDATE mobile.applink_subscription SET subscriber_id = :subscriber,
                                reconcile_after = clock_timestamp()
                             WHERE activation_id = :id
                        """),
                            {**command, "subscriber": subscriber},
                        )
                except IntegrityError as exc:
                    if (
                        getattr(exc.orig.diag, "constraint_name", None)
                        != "applink_subscriber_reservation"
                    ):
                        raise
                    # Keep the original reference private for carrier-assisted reconciliation.
                else:
                    db.execute(
                        text("""
                        UPDATE mobile.applink_otp_attempt
                           SET phase = 'SUBMITTED', reference_no = NULL
                         WHERE attempt_id = :id
                        """),
                        command,
                    )
        view = get_subscription(db, business_id, settings)
        db.execute(
            text("""
            UPDATE mobile.applink_verify_command
               SET response = CAST(:response AS jsonb), error_code = :error
             WHERE business_id = :business AND user_id = :user AND command_key = :key
        """),
            {**command, "response": view.model_dump_json(), "error": outcome},
        )
    if outcome:
        raise _error(outcome)
    return view
