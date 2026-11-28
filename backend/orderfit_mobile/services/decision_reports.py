"""Owner-authorized mock CaaS purchases and tenant-scoped report retrieval."""

from __future__ import annotations

import json
import logging
import re
from decimal import Decimal
from hashlib import sha256
from hmac import compare_digest, digest
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import SQLAlchemyError

from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkService, ApplinkSettings
from orderfit_mobile.applink.models import CaasDebitRequest, CaasOtpVerifyRequest
from orderfit_mobile.applink.status import (
    CAAS_OTP_SENT,
    ApplinkNotProvisioned,
    ApplinkPlatformError,
    ApplinkTimeoutError,
    ApplinkTransportError,
)
from orderfit_mobile.contracts.applink import (
    ChargeOtpRequest,
    ChargeStartRequest,
    ChargeView,
    ReportPurchaseSummary,
    ReportPurchaseView,
    ReportQuote,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.identity import set_scope


def process_report_settlements(engine: Engine) -> None:
    try:
        with engine.begin() as db:
            db.execute(text("SELECT mobile.process_applink_report_settlements()"))
    except SQLAlchemyError:
        # A worker can reclaim the durable event on the next pass.
        logging.getLogger(__name__).warning("Report settlement storage unavailable")


def _scoped_owner(db: Connection, business: UUID, user: UUID) -> None:
    set_scope(db, "user_id", user)
    set_scope(db, "business_id", business)
    # Serialize charge commands even when no purchase exists yet.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {"scope": f"decision-report:{business}"},
    )
    role = db.execute(
        text("""
        SELECT role FROM mobile.membership WHERE business_id = :business AND user_id = :user
    """),
        {"business": business, "user": user},
    ).scalar_one_or_none()
    if role != "owner":
        raise ApiError(403, "APPLINK_FORBIDDEN", "Only a business owner may purchase reports.")


def _mock_key(settings: ApplinkSettings) -> bytes | None:
    key = settings.otp_replay_key
    if key is None or len(key.get_secret_value().encode()) < 32:
        return None
    for service in (ApplinkService.CAAS_DEBIT, ApplinkService.CAAS_OTP_VERIFY):
        if not settings.has_secure_endpoint(service):
            return None
        url = urlsplit(settings.url_for(service) or "")
        if url.scheme != "http" or url.hostname not in {"127.0.0.1", "::1"}:
            return None
    return key.get_secret_value().encode()


def _evaluation(db: Connection, business: UUID, evaluation: UUID):
    row = (
        db.execute(
            text("""
        SELECT id, order_id, financial_revision, engine_version, currency,
               evaluated_at, decision, risk_level, recommended_option_key, payload
          FROM mobile.evaluation WHERE business_id = :business AND id = :evaluation
    """),
            {"business": business, "evaluation": evaluation},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "EVALUATION_NOT_FOUND", "Evaluation not found.")
    return row


def _subscription(db: Connection, business: UUID, *, lock: bool = False):
    query = """
        SELECT activation_id, subscriber_id, msisdn_display, confirmed_at, state
          FROM mobile.applink_subscription WHERE business_id = :business
    """
    return (
        db.execute(text(query + (" FOR SHARE" if lock else "")), {"business": business})
        .mappings()
        .one_or_none()
    )


def _quote(
    settings: ApplinkSettings, business: UUID, evaluation: UUID, sub, previous=None
) -> ReportQuote | None:
    key = _mock_key(settings)
    amount = settings.caas_report_amount_bdt.strip()
    if (
        key is None
        or not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?", amount)
        or Decimal(amount) <= 0
    ):
        return None
    if (
        not sub
        or sub["state"] not in {"REGISTERED", "TRIAL"}
        or not all(
            sub[field]
            for field in ("activation_id", "subscriber_id", "confirmed_at", "msisdn_display")
        )
    ):
        return None
    terms = json.dumps(
        [
            "mock-decision-report.v1",
            str(business),
            str(evaluation),
            "decision_report_export",
            "BDT",
            amount,
            str(sub["activation_id"]),
            sub["subscriber_id"],
            previous,
        ]
    )
    return ReportQuote(
        amount_bdt=amount,
        msisdn_display=sub["msisdn_display"],
        consent_version=digest(key, terms.encode(), "sha256").hex(),
    )


def _view(row) -> ChargeView:
    return ChargeView.model_validate(dict(row))


def _by_revision(db: Connection, business: UUID, evaluation: UUID):
    return (
        db.execute(
            text("""
        SELECT charge_id, state, amount_bdt, purpose,
               updated_at < clock_timestamp() - interval '30 seconds' AS retry_ready
          FROM mobile.applink_charge
         WHERE business_id = :business AND evaluation_id = :evaluation
         ORDER BY (state <> 'FAILED') DESC, created_at DESC
         LIMIT 1
    """),
            {"business": business, "evaluation": evaluation},
        )
        .mappings()
        .one_or_none()
    )


def list_purchases(db: Connection, business: UUID) -> list[ReportPurchaseSummary]:
    rows = db.execute(
        text("""
        SELECT c.evaluation_id, c.charge_id, c.state, c.amount_bdt, c.purpose, e.evaluated_at
          FROM mobile.applink_charge c JOIN mobile.evaluation e
            ON (e.business_id, e.id) = (c.business_id, c.evaluation_id)
         WHERE c.business_id = :business
           AND NOT EXISTS (
               SELECT FROM mobile.applink_charge newer
                WHERE newer.business_id = c.business_id AND newer.evaluation_id = c.evaluation_id
                  AND newer.created_at > c.created_at
           )
         ORDER BY c.created_at DESC
    """),
        {"business": business},
    ).mappings()
    return [ReportPurchaseSummary.model_validate(dict(row)) for row in rows]


def read_purchase(db, business: UUID, evaluation: UUID, *, owner: bool, settings: ApplinkSettings):
    _evaluation(db, business, evaluation)
    existing = _by_revision(db, business, evaluation)
    if existing and (existing["state"] != "FAILED" or not existing["retry_ready"]):
        return ReportPurchaseView(charge=_view(existing))
    quote = (
        _quote(
            settings,
            business,
            evaluation,
            _subscription(db, business),
            existing["charge_id"] if existing else None,
        )
        if owner
        else None
    )
    return ReportPurchaseView(charge=_view(existing) if existing else None, quote=quote)


def _charge(db: Connection, business: UUID, charge_id: str, *, lock: bool = False):
    query = """
        SELECT charge_id, state, amount_bdt, purpose, subscriber_id, request_correlator,
               billing_activation_id, otp_attempts, external_trx_id
          FROM mobile.applink_charge
         WHERE business_id = :business AND charge_id = :charge AND evaluation_id IS NOT NULL
    """
    row = (
        db.execute(
            text(query + (" FOR UPDATE" if lock else "")),
            {"business": business, "charge": charge_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "CHARGE_NOT_FOUND", "Charge record not found.")
    return row


def get_caas_charge(db: Connection, *, business_id: UUID, charge_id: str) -> ChargeView:
    return _view(_charge(db, business_id, charge_id))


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
    fingerprint = sha256(body.model_dump_json().encode()).digest()
    params = {"business": business_id, "user": user_id, "key": command_key}
    with engine.begin() as db:
        _scoped_owner(db, business_id, user_id)
        replay = _read_command(db, params, "start", fingerprint)
        if replay:
            return get_caas_charge(db, business_id=business_id, charge_id=replay["charge_id"])
        _evaluation(db, business_id, body.evaluation_id)
        existing = _by_revision(db, business_id, body.evaluation_id)
        if existing and (existing["state"] != "FAILED" or not existing["retry_ready"]):
            _record_command(db, params, "start", existing["charge_id"], fingerprint)
            return _view(existing)
        sub = _subscription(db, business_id, lock=True)
        quote = _quote(
            settings,
            business_id,
            body.evaluation_id,
            sub,
            existing["charge_id"] if existing else None,
        )
        if quote is None or not compare_digest(quote.consent_version, body.consent_version):
            raise ApiError(409, "REPORT_QUOTE_CHANGED", "Reload the current purchase terms.")
        charge_id = f"chg_{uuid4().hex}"
        external = uuid4().hex
        subscriber = sub["subscriber_id"]
        db.execute(
            text("""
            INSERT INTO mobile.applink_charge (
                charge_id, business_id, created_by, command_key, request_digest,
                external_trx_id, subscriber_id, purpose, amount_bdt, state,
                evaluation_id, billing_activation_id, consent_version
            ) VALUES (
                :charge, :business, :user, :key, :digest, :external, :subscriber,
                :purpose, :amount, 'UNKNOWN', :evaluation, :activation, :consent_version
            )
        """),
            {
                **params,
                "charge": charge_id,
                "digest": fingerprint,
                "external": external,
                "subscriber": subscriber,
                "purpose": body.purpose,
                "amount": quote.amount_bdt,
                "evaluation": body.evaluation_id,
                "activation": sub["activation_id"],
                "consent_version": quote.consent_version,
            },
        )

        _record_command(db, params, "start", charge_id, fingerprint)

    try:
        result = client.caas_debit(
            CaasDebitRequest(
                externalTrxId=external,
                amount=quote.amount_bdt,
                subscriberId=subscriber,
            )
        )
    except (
        ApplinkTimeoutError,
        ApplinkTransportError,
        ValidationError,
        ApplinkPlatformError,
        ApplinkNotProvisioned,
    ):
        return ChargeView(
            charge_id=charge_id, state="UNKNOWN", amount_bdt=quote.amount_bdt, purpose=body.purpose
        )

    with engine.begin() as db:
        _scoped_owner(db, business_id, user_id)
        if (
            result.statusCode == CAAS_OTP_SENT
            and result.externalTrxId == external
            and result.requestCorrelator
        ):
            db.execute(
                text("""
                UPDATE mobile.applink_charge
                   SET state = 'PENDING_OTP', request_correlator = :correlator,
                       internal_trx_id = :internal, updated_at = clock_timestamp()
                 WHERE charge_id = :charge AND state = 'UNKNOWN'
            """),
                {
                    "charge": charge_id,
                    "correlator": result.requestCorrelator,
                    "internal": result.internalTrxId,
                },
            )
        return get_caas_charge(db, business_id=business_id, charge_id=charge_id)


def _read_command(db: Connection, params: dict, kind: str, fingerprint: bytes):
    row = (
        db.execute(
            text("""
        SELECT charge_id, request_digest, invalid_otp FROM mobile.applink_report_command
         WHERE business_id = :business AND user_id = :user AND command_key = :key AND kind = :kind
    """),
            {**params, "kind": kind},
        )
        .mappings()
        .one_or_none()
    )
    if row and not compare_digest(bytes(row["request_digest"]), fingerprint):
        raise ApiError(409, "IDEMPOTENCY_CONFLICT", "Use a new key for changed purchase inputs.")
    return row


def _record_command(
    db: Connection, params: dict, kind: str, charge_id: str, fingerprint: bytes
) -> None:
    db.execute(
        text("""
        INSERT INTO mobile.applink_report_command (
            business_id, user_id, command_key, kind, charge_id, request_digest
        ) VALUES (:business, :user, :key, :kind, :charge, :digest)
    """),
        {**params, "kind": kind, "charge": charge_id, "digest": fingerprint},
    )


def confirm_caas_charge(
    engine: Engine,
    *,
    business_id: UUID,
    user_id: UUID,
    charge_id: str,
    command_key: UUID,
    body: ChargeOtpRequest,
    settings: ApplinkSettings,
    client: ApplinkClient,
) -> ChargeView:
    key = _mock_key(settings)
    if key is None:
        raise ApiError(503, "APPLINK_UNAVAILABLE", "Mock carrier verification is unavailable.")
    fingerprint = digest(key, f"report-otp:{charge_id}:{command_key}:{body.otp}".encode(), "sha256")
    params = {"business": business_id, "user": user_id, "key": command_key, "charge": charge_id}
    invalid = False
    with engine.begin() as db:
        _scoped_owner(db, business_id, user_id)
        row = _charge(db, business_id, charge_id, lock=True)
        replay = _read_command(db, params, "otp", fingerprint)
        if replay:
            if replay["invalid_otp"]:
                raise ApiError(422, "INVALID_OTP", "Incorrect OTP. Enter the PIN again.")
            return _view(row)
        _record_command(db, params, "otp", charge_id, fingerprint)
        if row["state"] != "PENDING_OTP":
            return _view(row)
        sub = _subscription(db, business_id, lock=True)
        if (
            not sub
            or sub["state"] not in {"REGISTERED", "TRIAL"}
            or not sub["confirmed_at"]
            or sub["activation_id"] != row["billing_activation_id"]
            or sub["subscriber_id"] != row["subscriber_id"]
        ):
            raise ApiError(
                409, "REPORT_BILLING_CHANGED", "Billing changed before payment confirmation."
            )
        if row["otp_attempts"] >= 5:
            raise ApiError(429, "REPORT_OTP_LIMIT", "The payment code attempt limit was reached.")
        db.execute(
            text("""
            UPDATE mobile.applink_charge
               SET state = 'UNKNOWN', otp_attempts = otp_attempts + 1,
                   updated_at = clock_timestamp()
             WHERE charge_id = :charge
        """),
            params,
        )

    state = "UNKNOWN"
    try:
        client.caas_otp_verify(
            CaasOtpVerifyRequest(
                referenceNo=row["request_correlator"],
                otp=body.otp,
                sourceAddress=row["subscriber_id"],
            )
        )
        state = "SUBMITTED"
    except ApplinkPlatformError as exc:
        if exc.status_code == "E1850":
            invalid = True
            state = "PENDING_OTP"
        elif exc.status_code == "E1851":
            state = "FAILED"
    except (ApplinkTimeoutError, ApplinkTransportError, ValidationError, ApplinkNotProvisioned):
        pass

    with engine.begin() as db:
        _scoped_owner(db, business_id, user_id)
        _transition_otp(db, charge_id, "UNKNOWN", state)
        if invalid:
            db.execute(
                text("""
                UPDATE mobile.applink_report_command SET invalid_otp = true
                 WHERE business_id = :business AND user_id = :user AND command_key = :key
                   AND kind = 'otp'
            """),
                params,
            )
        view = get_caas_charge(db, business_id=business_id, charge_id=charge_id)
    if invalid and view.state == "PENDING_OTP":
        raise ApiError(422, "INVALID_OTP", "Incorrect OTP. Enter the PIN again.")
    return view


def _transition_otp(db: Connection, charge_id: str, previous: str, state: str) -> None:
    db.execute(
        text("""
        UPDATE mobile.applink_charge SET state = :state, updated_at = clock_timestamp()
         WHERE charge_id = :charge AND state = :previous
    """),
        {"charge": charge_id, "previous": previous, "state": state},
    )


def paid_report(db: Connection, business: UUID, evaluation: UUID) -> bytes:
    row = _evaluation(db, business, evaluation)
    charge = _by_revision(db, business, evaluation)
    if not charge or charge["state"] != "PAID":
        raise ApiError(409, "REPORT_NOT_PAID", "The report purchase has not settled.")
    return _render_pdf(row)


def _render_pdf(row) -> bytes:
    # A one-page, deterministic PDF using the standard Helvetica font.
    lines = [
        "OrderFit decision report",
        f"Evaluation: {row['id']}",
        f"Order: {row['order_id']}",
        f"Evaluated: {row['evaluated_at'].isoformat()}",
        f"Engine: {row['engine_version']}",
        f"Financial revision: {row['financial_revision']}",
        f"Currency: {row['currency']}",
        f"Decision: {row['decision']}",
        f"Risk level: {row['risk_level']}",
    ]
    payload = row["payload"]
    as_is = payload.get("as_is", {})
    for scenario in as_is.get("scenarios", []):
        label = scenario["scenario"].capitalize()
        gap = Decimal(scenario["max_funding_gap_minor"]) / 100
        lines.append(f"As-is {label}: funding gap {row['currency']} {gap:,.2f}")
    profit = as_is.get("base_incremental_profit_minor")
    if profit is not None:
        lines.append(
            f"As-is base incremental profit: {row['currency']} {Decimal(profit) / 100:,.2f}"
        )
    if row["recommended_option_key"]:
        lines.append(f"Recommended option: {row['recommended_option_key']}")
    reasons = payload.get("reason_codes", [])
    lines.extend(f"Reason: {reason}" for reason in reasons[:24])
    stream = bytearray(b"BT /F1 11 Tf 16 TL 50 790 Td\n")
    for line in lines:
        escaped = line[:90].replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        escaped = re.sub(r"[^ -~]", "?", escaped)
        stream.extend(f"({escaped}) Tj T*\n".encode("ascii"))
    stream.extend(b"ET\n")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        pdf.extend(f"{offset:010} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(pdf)
