"""Inbound Applink webhooks (/applink/callbacks/*): fast ACK, idempotent, secret-safe."""

from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
from collections import deque
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, text

from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkService, ApplinkSettings
from orderfit_mobile.applink.models import (
    ChargingNotificationCallback,
    SmsDeliveryReportCallback,
    SmsMoCallback,
    SmsSendRequest,
    SubscriberNotificationCallback,
    UssdMoCallback,
    UssdSendRequest,
    mask_address,
)
from orderfit_mobile.applink.status import ACK_BODY, SUCCESS, ApplinkNotProvisioned

logger = logging.getLogger("orderfit_mobile.applink.callbacks")

router = APIRouter(prefix="/applink/callbacks", tags=["applink-callbacks"])

DELIVERY_STATUS = {
    "DELIVRD": "DELIVERED",
    "UNDELIV": "UNDELIVERABLE",
    "ACCEPTD": "ACCEPTED",
    "REJECTD": "REJECTED",
}

_STOP_PATTERN = re.compile(r"^\s*(?:orderfit\s+)?(stop|unsub|unsubscribe|off)\b", re.IGNORECASE)
_STATUS_PATTERN = re.compile(r"^\s*(?:orderfit\s+)?status\b", re.IGNORECASE)


class _MemoryDedupe:
    """Fallback TTL deduplication used when running unit tests without PostgreSQL."""

    def __init__(self, ttl_seconds: int = 600) -> None:
        self._ttl = ttl_seconds
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def try_claim(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            for k, exp in list(self._seen.items()):
                if exp <= now:
                    del self._seen[k]
            if key in self._seen:
                return False
            self._seen[key] = now + self._ttl
            return True


class _CallbackRateLimiter:
    """In-process per-IP sliding-window rate limiter for inbound Applink webhooks."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def check(self, key: str, limit: int, window_seconds: int) -> int | None:
        """Return Retry-After seconds if rate-limited, else None."""
        if limit <= 0 or window_seconds <= 0:
            return None
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits.get(key)
            if bucket is None:
                bucket = deque()
                self._hits[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry = max(1, math.ceil(window_seconds - (now - bucket[0])))
                return retry
            bucket.append(now)
            return None


_memory_dedupe = _MemoryDedupe()
_callback_rate_limiter = _CallbackRateLimiter()
_memory_ussd_sessions: dict[str, str] = {}


def _ack() -> JSONResponse:
    return JSONResponse(ACK_BODY, status_code=200)


def _settings(request: Request) -> ApplinkSettings:
    s = getattr(request.app.state, "applink_settings", None)
    return s if isinstance(s, ApplinkSettings) else ApplinkSettings()


def _client(request: Request, settings: ApplinkSettings) -> ApplinkClient:
    c = getattr(request.app.state, "applink_client", None)
    return c if isinstance(c, ApplinkClient) else ApplinkClient(settings)


def _engine(request: Request) -> Engine | None:
    return getattr(request.app.state, "engine", None)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")


def _is_allowed_source(request: Request, settings: ApplinkSettings) -> bool:
    if not settings.allowed_source_ips:
        return True
    return _client_ip(request) in settings.allowed_source_ips


def _preflight_callback(request: Request, settings: ApplinkSettings) -> JSONResponse | None:
    """Enforce source-IP allowlist and per-IP rate limit before reading callback bodies."""
    if not _is_allowed_source(request, settings):
        return _ack()
    retry_after = _callback_rate_limiter.check(
        _client_ip(request),
        settings.callback_rate_limit_per_minute,
        settings.callback_rate_limit_window_seconds,
    )
    if retry_after is not None:
        return JSONResponse(
            status_code=429,
            content={
                "error": {
                    "code": "RATE_LIMITED",
                    "message": "Too many callback requests.",
                }
            },
            headers={"Retry-After": str(retry_after)},
        )
    return None


def _is_our_app(app_id: Any, settings: ApplinkSettings) -> bool:
    configured = (settings.app_id or "").strip()
    if not configured:
        return True
    return str(app_id or "").strip() == configured


def redact_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Strip secrets (`password`, `otp`) before anything logs or persists the body."""
    cleaned = dict(raw)
    cleaned.pop("password", None)
    cleaned.pop("otp", None)
    return cleaned


async def _read_json_dict(request: Request) -> dict[str, Any] | None:
    try:
        body = await request.json()
    except Exception:
        return None
    return body if isinstance(body, dict) else None


def _claim_webhook(engine: Engine | None, kind: str, key: str, payload: dict[str, Any]) -> bool:
    if engine is None:
        return _memory_dedupe.try_claim(f"{kind}:{key}")
    try:
        with engine.begin() as db:
            claimed = db.execute(
                text(
                    "SELECT mobile.record_applink_webhook(:id, :kind, :key,"
                    " CAST(:payload AS jsonb))"
                ),
                {
                    "id": uuid4(),
                    "kind": kind,
                    "key": key,
                    "payload": json.dumps(payload),
                },
            ).scalar_one()
        return bool(claimed)
    except Exception:
        logger.exception("applink_webhook_claim_error kind=%s", kind)
        return False


def _finish_webhook(
    engine: Engine | None, kind: str, key: str, status: str, error: str | None = None
) -> None:
    if engine is None:
        return
    try:
        with engine.begin() as db:
            db.execute(
                text("SELECT mobile.mark_applink_webhook(:kind, :key, :status, :err)"),
                {"kind": kind, "key": key, "status": status, "err": error},
            )
    except Exception:
        logger.exception("applink_webhook_mark_error kind=%s", kind)


def _dispatch_job(
    engine: Engine | None,
    client: ApplinkClient,
    kind: str,
    key: str,
    payload: dict[str, Any],
) -> None:
    try:
        if kind == "sms_mo":
            _handle_sms_mo(engine, client, SmsMoCallback.model_validate(payload))
        elif kind == "sms_delivery_report":
            _handle_sms_dlr(engine, SmsDeliveryReportCallback.model_validate(payload))
        elif kind == "subscription_notification":
            _handle_subscription_notification(
                engine, SubscriberNotificationCallback.model_validate(payload)
            )
        elif kind == "caas_notification":
            _handle_caas_notification(engine, ChargingNotificationCallback.model_validate(payload))
        elif kind == "ussd":
            _handle_ussd(engine, client, UssdMoCallback.model_validate(payload))
        _finish_webhook(engine, kind, key, "PROCESSED")
    except Exception as exc:
        logger.exception("applink_webhook_job_failed kind=%s", kind)
        _finish_webhook(engine, kind, key, "FAILED", str(exc)[:240])


def _handle_sms_mo(engine: Engine | None, client: ApplinkClient, cb: SmsMoCallback) -> None:
    msg = cb.message or ""
    source = cb.sourceAddress or ""
    masked = mask_address(source)
    if engine is not None:
        with engine.begin() as db:
            db.execute(
                text("SELECT mobile.record_applink_sms_event(:id, 'MO', :req_id, :masked, NULL)"),
                {"id": uuid4(), "req_id": cb.requestId, "masked": masked},
            )
    if not source:
        return
    if _STOP_PATTERN.match(msg):
        if client.settings.is_enabled(ApplinkService.SUBSCRIPTION_SEND):
            try:
                client.unregister(source)
            except ApplinkNotProvisioned:
                pass
        if engine is not None:
            with engine.begin() as db:
                db.execute(
                    text(
                        "SELECT mobile.reconcile_applink_subscription(:sub, 'UNREGISTERED', NULL)"
                    ),
                    {"sub": source},
                )
        if client.settings.is_enabled(ApplinkService.SMS_SEND):
            client.send_sms(
                SmsSendRequest(
                    message="OrderFit Pro: You have been unsubscribed.",
                    destinationAddresses=[source],
                )
            )
        return
    if _STATUS_PATTERN.match(msg):
        if client.settings.is_enabled(ApplinkService.SMS_SEND):
            client.send_sms(
                SmsSendRequest(
                    message="OrderFit: Open the mobile app to review cash headroom & orders.",
                    destinationAddresses=[source],
                )
            )


def _handle_sms_dlr(engine: Engine | None, cb: SmsDeliveryReportCallback) -> None:
    norm_status = DELIVERY_STATUS.get(cb.deliveryStatus or "", cb.deliveryStatus or "UNKNOWN")
    masked = mask_address(cb.destinationAddress)
    if engine is not None:
        with engine.begin() as db:
            db.execute(
                text(
                    "SELECT mobile.record_applink_sms_event(:id, 'MT', :req_id, :masked, :status)"
                ),
                {
                    "id": uuid4(),
                    "req_id": cb.requestId,
                    "masked": masked,
                    "status": norm_status,
                },
            )


def _handle_subscription_notification(
    engine: Engine | None, cb: SubscriberNotificationCallback
) -> None:
    if engine is None or not cb.subscriberId or not cb.status:
        return
    raw_status = cb.status.strip().upper().rstrip(".")
    allowed = {
        "INITIAL",
        "REG_PENDING",
        "REGISTERED",
        "TRIAL",
        "TEMPORARY_BLOCKED",
        "UNREGISTERED",
    }
    state = raw_status if raw_status in allowed else "UNREGISTERED"
    confirmed_at = datetime.now(UTC) if state in {"REGISTERED", "TRIAL"} else None
    with engine.begin() as db:
        db.execute(
            text("SELECT mobile.reconcile_applink_subscription(:sub, :state, :confirmed)"),
            {"sub": cb.subscriberId, "state": state, "confirmed": confirmed_at},
        )


def _is_zero_decimal(raw: str | None) -> bool:
    if raw is None:
        return False
    try:
        return Decimal(str(raw).strip()) == Decimal("0")
    except InvalidOperation:
        return False


def _handle_caas_notification(
    engine: Engine | None, cb: ChargingNotificationCallback
) -> None:
    if engine is None or not cb.externalTrxId:
        return
    if cb.statusCode == SUCCESS and _is_zero_decimal(cb.balanceDue):
        new_state = "PAID"
    elif (cb.statusCode or "").startswith("E"):
        new_state = "FAILED"
    else:
        new_state = "SUBMITTED"
    with engine.begin() as db:
        db.execute(
            text(
                "SELECT mobile.reconcile_applink_charge(:ext, :internal, :state, :paid, :due)"
            ),
            {
                "ext": cb.externalTrxId,
                "internal": cb.internalTrxId,
                "state": new_state,
                "paid": cb.paidAmount,
                "due": cb.balanceDue,
            },
        )


def _set_ussd_node(engine: Engine | None, session_id: str, source: str, node: str) -> None:
    if engine is None:
        _memory_ussd_sessions[session_id] = node
        return
    with engine.begin() as db:
        db.execute(
            text("SELECT mobile.upsert_applink_ussd_session(:sid, :src, :node, 120)"),
            {"sid": session_id, "src": source, "node": node},
        )


def _get_ussd_node(engine: Engine | None, session_id: str) -> str | None:
    if engine is None:
        return _memory_ussd_sessions.get(session_id)
    with engine.begin() as db:
        return db.execute(
            text("SELECT mobile.read_applink_ussd_session(:sid)"),
            {"sid": session_id},
        ).scalar_one_or_none()


def _end_ussd_node(engine: Engine | None, session_id: str) -> None:
    if engine is None:
        _memory_ussd_sessions.pop(session_id, None)
        return
    with engine.begin() as db:
        db.execute(
            text("SELECT mobile.delete_applink_ussd_session(:sid)"),
            {"sid": session_id},
        )


def _handle_ussd(engine: Engine | None, client: ApplinkClient, cb: UssdMoCallback) -> None:
    """USSD menu state machine (BE-08 prep; awaits Banglalink shortcode 213 subcode)."""
    if not cb.sessionId or not cb.sourceAddress:
        return
    if not client.settings.is_enabled(ApplinkService.USSD_SEND):
        return

    sid = cb.sessionId
    source = cb.sourceAddress
    op = cb.ussdOperation or ""
    choice = (cb.message or "").strip()

    if op == "mo-init":
        _set_ussd_node(engine, sid, source, "root")
        client.send_ussd(
            UssdSendRequest(
                sessionId=sid,
                destinationAddress=source,
                ussdOperation="mt-cont",
                message="OrderFit\n1. Latest order\n2. Cash today\n3. My plan\n0. Exit",
            )
        )
        return

    node = _get_ussd_node(engine, sid)
    if node is None:
        client.send_ussd(
            UssdSendRequest(
                sessionId=sid,
                destinationAddress=source,
                ussdOperation="mt-fin",
                message="Session expired. Please dial again.",
            )
        )
        return

    if choice == "0":
        if node == "plan":
            _set_ussd_node(engine, sid, source, "root")
            client.send_ussd(
                UssdSendRequest(
                    sessionId=sid,
                    destinationAddress=source,
                    ussdOperation="mt-cont",
                    message="OrderFit\n1. Latest order\n2. Cash today\n3. My plan\n0. Exit",
                )
            )
            return
        _end_ussd_node(engine, sid)
        client.send_ussd(
            UssdSendRequest(
                sessionId=sid,
                destinationAddress=source,
                ussdOperation="mt-fin",
                message="Thank you for using OrderFit.",
            )
        )
        return

    if node == "root" and choice == "1":
        _end_ussd_node(engine, sid)
        client.send_ussd(
            UssdSendRequest(
                sessionId=sid,
                destinationAddress=source,
                ussdOperation="mt-fin",
                message="Open OrderFit mobile app to review & approve pending orders.",
            )
        )
        return

    if node == "root" and choice == "2":
        _end_ussd_node(engine, sid)
        client.send_ussd(
            UssdSendRequest(
                sessionId=sid,
                destinationAddress=source,
                ussdOperation="mt-fin",
                message="Cash forecast & safe reserve status ready in OrderFit app.",
            )
        )
        return

    if node == "root" and choice == "3":
        _set_ussd_node(engine, sid, source, "plan")
        client.send_ussd(
            UssdSendRequest(
                sessionId=sid,
                destinationAddress=source,
                ussdOperation="mt-cont",
                message="OrderFit Pro\n1. Unsubscribe\n0. Back",
            )
        )
        return

    if node == "plan" and choice == "1":
        _end_ussd_node(engine, sid)
        if client.settings.is_enabled(ApplinkService.SUBSCRIPTION_SEND):
            client.unregister(source)
        if engine is not None:
            with engine.begin() as db:
                db.execute(
                    text(
                        "SELECT mobile.reconcile_applink_subscription(:sub, 'UNREGISTERED', NULL)"
                    ),
                    {"sub": source},
                )
        client.send_ussd(
            UssdSendRequest(
                sessionId=sid,
                destinationAddress=source,
                ussdOperation="mt-fin",
                message="You have unsubscribed from OrderFit Pro.",
            )
        )
        return

    client.send_ussd(
        UssdSendRequest(
            sessionId=sid,
            destinationAddress=source,
            ussdOperation="mt-cont",
            message="Invalid option\n1. Latest order\n2. Cash today\n3. My plan\n0. Exit",
        )
    )


# ---- HTTP Webhook Endpoints --------------------------------------------------------------


@router.post("/sms/mo")
async def sms_mo(request: Request, background: BackgroundTasks) -> JSONResponse:
    settings = _settings(request)
    if (blocked := _preflight_callback(request, settings)) is not None:
        return blocked
    raw = await _read_json_dict(request)
    if not raw or not _is_our_app(raw.get("applicationId"), settings):
        return _ack()
    body = redact_payload(raw)
    if not body.get("requestId") or not isinstance(body.get("message"), str):
        return _ack()
    key = str(body["requestId"])
    engine = _engine(request)
    if not _claim_webhook(engine, "sms_mo", key, body):
        return _ack()
    logger.info(
        "applink_sms_mo request_id=%s from=%s", key, mask_address(body.get("sourceAddress"))
    )
    background.add_task(_dispatch_job, engine, _client(request, settings), "sms_mo", key, body)
    return _ack()


@router.post("/sms/delivery-report")
async def sms_delivery_report(request: Request, background: BackgroundTasks) -> JSONResponse:
    settings = _settings(request)
    if (blocked := _preflight_callback(request, settings)) is not None:
        return blocked
    raw = await _read_json_dict(request)
    if not raw:
        return _ack()
    body = redact_payload(raw)
    if not body.get("requestId") or not body.get("deliveryStatus"):
        return _ack()
    norm = DELIVERY_STATUS.get(str(body["deliveryStatus"]), str(body["deliveryStatus"]))
    key = f"{body['requestId']}:{norm}"
    engine = _engine(request)
    if not _claim_webhook(engine, "sms_delivery_report", key, body):
        return _ack()
    logger.info("applink_sms_dlr request_id=%s status=%s", body["requestId"], norm)
    background.add_task(
        _dispatch_job, engine, _client(request, settings), "sms_delivery_report", key, body
    )
    return _ack()


@router.post("/ussd")
async def ussd_mo(request: Request, background: BackgroundTasks) -> JSONResponse:
    settings = _settings(request)
    if (blocked := _preflight_callback(request, settings)) is not None:
        return blocked
    raw = await _read_json_dict(request)
    if not raw or not _is_our_app(raw.get("applicationId"), settings):
        return _ack()
    body = redact_payload(raw)
    if not body.get("sessionId") or not body.get("sourceAddress"):
        return _ack()
    key = str(
        body.get("requestId")
        or f"{body['sessionId']}:{body.get('ussdOperation')}:{body.get('message', '')}"
    )
    engine = _engine(request)
    if not _claim_webhook(engine, "ussd", key, body):
        return _ack()
    logger.info(
        "applink_ussd_mo session_id=%s op=%s from=%s",
        body["sessionId"],
        body.get("ussdOperation"),
        mask_address(str(body["sourceAddress"])),
    )
    background.add_task(_dispatch_job, engine, _client(request, settings), "ussd", key, body)
    return _ack()


@router.post("/subscription/notification")
async def subscriber_notification(request: Request, background: BackgroundTasks) -> JSONResponse:
    settings = _settings(request)
    if (blocked := _preflight_callback(request, settings)) is not None:
        return blocked
    raw = await _read_json_dict(request)
    if not raw:
        return _ack()
    # Strip password immediately before any inspection, logging, or storage.
    body = redact_payload(raw)
    if not _is_our_app(body.get("applicationId"), settings):
        return _ack()
    if not body.get("subscriberId") or not body.get("status"):
        return _ack()
    key = f"{body['subscriberId']}:{body['status']}:{body.get('timeStamp', '')}"
    engine = _engine(request)
    if not _claim_webhook(engine, "subscription_notification", key, body):
        return _ack()
    logger.info(
        "applink_sub_notify sub=%s status=%s",
        mask_address(str(body["subscriberId"])),
        body["status"],
    )
    background.add_task(
        _dispatch_job,
        engine,
        _client(request, settings),
        "subscription_notification",
        key,
        body,
    )
    return _ack()


@router.post("/caas/notification")
async def charging_notification(request: Request, background: BackgroundTasks) -> JSONResponse:
    settings = _settings(request)
    if (blocked := _preflight_callback(request, settings)) is not None:
        return blocked
    raw = await _read_json_dict(request)
    if not raw:
        return _ack()
    body = redact_payload(raw)
    trx = body.get("externalTrxId") or body.get("internalTrxId")
    if not trx:
        return _ack()
    key = f"{trx}:{body.get('statusCode', '')}"
    engine = _engine(request)
    if not _claim_webhook(engine, "caas_notification", key, body):
        return _ack()
    logger.info(
        "applink_caas_notify ext=%s status=%s paid=%s due=%s",
        body.get("externalTrxId"),
        body.get("statusCode"),
        body.get("paidAmount"),
        body.get("balanceDue"),
    )
    background.add_task(
        _dispatch_job,
        engine,
        _client(request, settings),
        "caas_notification",
        key,
        body,
    )
    return _ack()
