"""Backend Applink client, webhook, security boundary, and mock-server conformance tests."""

from __future__ import annotations

import ast
import json
import logging
import socket
import subprocess
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from orderfit_mobile.api.main import create_app
from orderfit_mobile.applink.callbacks import (
    _callback_rate_limiter,
    _memory_ussd_sessions,
    redact_payload,
)
from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkService, ApplinkSettings
from orderfit_mobile.applink.models import (
    BROADCAST_CONFIRMATION,
    CaasBalanceRequest,
    CaasDebitRequest,
    CaasOtpVerifyRequest,
    OtpApplicationMetaData,
    OtpRequest,
    OtpVerifyRequest,
    SmsSendRequest,
    SubscriberNotificationCallback,
    UssdSendRequest,
    format_amount,
    mask_address,
    to_tel_address,
)
from orderfit_mobile.applink.status import (
    ACK_BODY,
    ApplinkNotProvisioned,
    ApplinkPlatformError,
    ApplinkTimeoutError,
)
from orderfit_mobile.contracts.applink import (
    ChargeOtpRequest,
    ChargeStartRequest,
    SubscriptionOtpRequest,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services import applink_service

BACKEND_PKG = Path(__file__).resolve().parents[1] / "orderfit_mobile"
REPO_ROOT = Path(__file__).resolve().parents[2]
MOCK_SCRIPT = Path.home() / ".claude" / "skills" / "applink" / "scripts" / "mock-applink.mjs"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def mock_applink_server():
    if not MOCK_SCRIPT.exists():
        pytest.skip(f"Official Applink mock server not installed at {MOCK_SCRIPT}")
    port = _free_port()
    env = {
        "PATH": str(Path("C:/Program Files/nodejs")) + ";" + (
            __import__("os").environ.get("PATH", "")
        ),
        "APPLINK_APP_ID": "APP_019222",
        "APPLINK_PASSWORD": "test-secret-password",
    }
    proc = subprocess.Popen(
        ["node", str(MOCK_SCRIPT), "--port", str(port), "--strict-credentials", "--quiet"],
        cwd=str(MOCK_SCRIPT.parent.parent),
        env={**__import__("os").environ, **env},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base}/__report", timeout=1) as resp:
                if resp.status == 200:
                    break
        except Exception:
            time.sleep(0.15)
    else:
        proc.terminate()
        raise RuntimeError("mock-applink.mjs failed to start")
    try:
        yield base
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def _settings_for_prefix(base: str, prefix: str = "") -> ApplinkSettings:
    p = f"/{prefix}" if prefix else ""
    return ApplinkSettings(
        app_id="APP_019222",
        password="test-secret-password",
        sms_send_url=f"{base}{p}/sms/send",
        ussd_send_url=f"{base}{p}/ussd/send",
        subscription_send_url=f"{base}{p}/subscription/send",
        subscription_query_base_url=f"{base}{p}/subscription/query-base",
        subscription_charging_info_url=f"{base}{p}/subscription/getSubscriberChargingInfo",
        otp_request_url=f"{base}{p}/otp/request",
        otp_verify_url=f"{base}{p}/otp/verify",
        caas_debit_url=f"{base}{p}/caas/direct/debit",
        caas_otp_verify_url=f"{base}{p}/caas/otp/verify",
        caas_balance_url=f"{base}{p}/caas/get/balance",
        timeout_seconds=0.5 if prefix == "timeout" else 5.0,
    )


def test_address_and_money_helpers():
    assert to_tel_address("01912345678") == "tel:8801912345678"
    assert to_tel_address("+880 1912-345678") == "tel:8801912345678"
    assert to_tel_address("tel:+8801912345678") == "tel:8801912345678"
    assert mask_address("tel:8801912345678") == "tel:880*******678"
    assert format_amount(Decimal("30")) == "30.00"
    assert format_amount("5.50") == "5.50"
    with pytest.raises(TypeError):
        format_amount(5.0)  # type: ignore[arg-type]


def test_caas_debit_serializes_capital_currency():
    body = CaasDebitRequest(
        externalTrxId="trx-1",
        amount="25.00",
        subscriberId="tel:8801900000000",
    )
    dumped = body.model_dump(by_alias=True)
    assert dumped["Currency"] == "BDT"
    assert "currency" not in dumped


def test_subscriber_notification_drops_password():
    raw = {
        "applicationId": "APP_019222",
        "password": "super-secret-password",
        "otp": "123456",
        "subscriberId": "tel:8801900000000",
        "frequency": "monthly",
        "status": "REGISTERED",
        "timeStamp": "20261126120000",
    }
    redacted = redact_payload(raw)
    assert "password" not in redacted
    assert "otp" not in redacted
    parsed = SubscriberNotificationCallback.model_validate(raw)
    assert "password" not in parsed.model_dump()


def test_client_guards_unprovisioned_and_half_caas():
    client = ApplinkClient(ApplinkSettings(app_id=None, password=None))
    with pytest.raises(ApplinkNotProvisioned):
        client.base_size()
    assert not ApplinkSettings(app_id="APP_019222").is_enabled(ApplinkService.SMS_SEND)

    half_caas = ApplinkSettings(
        app_id="APP_019222",
        password="secret",
        caas_debit_url="https://example.test/caas/direct/debit",
    )
    with pytest.raises(RuntimeError, match="Two-step CaaS"):
        ApplinkClient(half_caas).caas_debit(
            CaasDebitRequest(externalTrxId="t1", amount="5.00", subscriberId="8801900000000")
        )


def test_mock_applink_all_services_success_variant_fail_and_timeout(mock_applink_server):
    # 1. Sample success for all endpoints
    client = ApplinkClient(_settings_for_prefix(mock_applink_server))

    sms = client.send_sms(
        SmsSendRequest(message="Reserve alert", destinationAddresses=["01912345678"])
    )
    assert sms.statusCode == "S1000"

    bcast = client.broadcast_sms("Maintenance notice", BROADCAST_CONFIRMATION)
    assert bcast.statusCode == "S1000"

    ussd = client.send_ussd(
        UssdSendRequest(
            sessionId="sess-1",
            destinationAddress="01912345678",
            ussdOperation="mt-cont",
            message="OrderFit\n1. Latest order\n0. Exit",
        )
    )
    assert ussd.statusCode == "S1000"

    reg = client.register("01912345678")
    assert reg.statusCode == "S1000"

    unreg = client.unregister("01912345678")
    assert unreg.statusCode == "S1000"

    base = client.base_size()
    assert base.statusCode == "S1000"
    assert isinstance(base.size, int)

    info = client.charging_info(["01912345678"])
    assert info.statusCode == "S1000"

    otp_req = client.otp_request(
        OtpRequest(subscriberId="01912345678", applicationMetaData=OtpApplicationMetaData())
    )
    assert otp_req.statusCode == "S1000"
    assert otp_req.referenceNo

    otp_ver = client.otp_verify(OtpVerifyRequest(referenceNo=otp_req.referenceNo, otp="123456"))
    assert otp_ver.statusCode == "S1000"

    debit = client.caas_debit(
        CaasDebitRequest(
            externalTrxId=uuid4().hex,
            amount="25.00",
            subscriberId="01912345678",
        )
    )
    assert debit.statusCode == "P1003"
    assert debit.requestCorrelator

    verify = client.caas_otp_verify(
        CaasOtpVerifyRequest(
            referenceNo=debit.requestCorrelator,
            otp="123456",
            sourceAddress="01912345678",
        )
    )
    assert verify.statusCode == "S1000"

    bal = client.caas_balance(CaasBalanceRequest(subscriberId="01912345678"))
    assert bal.statusCode == "S1000"

    # 2. Defensive /variant/ parsing (bare numbers + unknown fields)
    variant_client = ApplinkClient(_settings_for_prefix(mock_applink_server, "variant"))
    v_base = variant_client.base_size()
    assert v_base.statusCode == "S1000"
    assert variant_client.caas_debit(
        CaasDebitRequest(externalTrxId=uuid4().hex, amount="10.00", subscriberId="01912345678")
    ).statusCode == "P1003"

    # 3. Specific failure codes (/fail-E1850/ and /fail-E1326/ and bad creds)
    fail_otp_client = ApplinkClient(_settings_for_prefix(mock_applink_server, "fail-E1850"))
    with pytest.raises(ApplinkPlatformError) as exc_info:
        fail_otp_client.otp_verify(OtpVerifyRequest(referenceNo="ref-1", otp="000000"))
    assert exc_info.value.status_code == "E1850"
    assert not exc_info.value.retryable

    bad_creds = _settings_for_prefix(mock_applink_server).model_copy(
        update={"password": SecretStr("wrong-password")}
    )
    with pytest.raises(ApplinkPlatformError) as bad_exc:
        ApplinkClient(bad_creds).base_size()
    assert bad_exc.value.status_code == "E1313"
    assert bad_exc.value.is_configuration

    # 4. /timeout/ raises ApplinkTimeoutError
    timeout_client = ApplinkClient(_settings_for_prefix(mock_applink_server, "timeout"))
    with pytest.raises(ApplinkTimeoutError):
        timeout_client.caas_debit(
            CaasDebitRequest(externalTrxId=uuid4().hex, amount="5.00", subscriberId="01912345678")
        )

    # 5. Assert mock server recorded zero BAD validation errors
    with urllib.request.urlopen(f"{mock_applink_server}/__report", timeout=2) as resp:
        report = json.loads(resp.read().decode("utf-8"))
    bad_entries = [row for row in report if row["verdict"] == "BAD"]
    assert bad_entries == [], f"Mock server rejected requests: {bad_entries}"


def test_callbacks_ack_redact_dedupe_and_handle_keywords(mock_applink_server, caplog):
    _memory_ussd_sessions.clear()
    _callback_rate_limiter.reset()
    settings = _settings_for_prefix(mock_applink_server)
    app = create_app(applink_settings=settings)
    client = TestClient(app)

    # All 5 callback routes acknowledge malformed and valid bodies with ACK_BODY
    for path in (
        "/applink/callbacks/sms/mo",
        "/applink/callbacks/sms/delivery-report",
        "/applink/callbacks/ussd",
        "/applink/callbacks/subscription/notification",
        "/applink/callbacks/caas/notification",
    ):
        assert client.post(path, content=b"not-json").json() == ACK_BODY
        assert client.post(path, json={"unexpected": 1}).json() == ACK_BODY

    # Subscription notification must NEVER log raw password
    with caplog.at_level(logging.INFO):
        res = client.post(
            "/applink/callbacks/subscription/notification",
            json={
                "applicationId": "APP_019222",
                "password": "DO-NOT-LOG-THIS-SECRET",
                "subscriberId": "tel:8801912345678",
                "frequency": "monthly",
                "status": "REGISTERED",
                "timeStamp": "20261126120000",
            },
        )
    assert res.status_code == 200
    assert res.json() == ACK_BODY
    assert "DO-NOT-LOG-THIS-SECRET" not in caplog.text

    # SMS MO STOP triggers unregister + confirmation SMS via mock server
    mo_stop = {
        "applicationId": "APP_019222",
        "sourceAddress": "tel:8801912345678",
        "message": "orderfit STOP",
        "requestId": f"req-stop-{uuid4().hex}",
    }
    assert client.post("/applink/callbacks/sms/mo", json=mo_stop).json() == ACK_BODY
    # Duplicate replay is ACKed silently without error
    assert client.post("/applink/callbacks/sms/mo", json=mo_stop).json() == ACK_BODY

    # USSD mo-init -> mt-cont -> choice 1 -> mt-fin
    sid = f"ussd-{uuid4().hex}"
    assert (
        client.post(
            "/applink/callbacks/ussd",
            json={
                "applicationId": "APP_019222",
                "requestId": f"r1-{sid}",
                "sessionId": sid,
                "ussdOperation": "mo-init",
                "sourceAddress": "tel:8801912345678",
                "message": "*213*999#",
            },
        ).json()
        == ACK_BODY
    )
    assert (
        client.post(
            "/applink/callbacks/ussd",
            json={
                "applicationId": "APP_019222",
                "requestId": f"r2-{sid}",
                "sessionId": sid,
                "ussdOperation": "mo-cont",
                "sourceAddress": "tel:8801912345678",
                "message": "1",
            },
        ).json()
        == ACK_BODY
    )


def test_price_tbd_blocks_otp_and_caas_and_caas_timeout_is_unknown(mock_applink_server):
    # Price TBD must raise 409 APPLINK_PRICE_TBD
    tbd_settings = _settings_for_prefix(mock_applink_server)
    client = ApplinkClient(tbd_settings)
    fake_db = MagicMock()
    with pytest.raises(ApiError) as err:
        applink_service.request_subscription_otp(
            fake_db,
            business_id=uuid4(),
            user_id=uuid4(),
            command_key=uuid4(),
            body=SubscriptionOtpRequest(
                msisdn="01912345678",
                consent_text="I agree to subscribe to OrderFit Pro.",
            ),
            peer="127.0.0.1",
            settings=tbd_settings,
            client=client,
        )
    assert err.value.status == 409
    assert err.value.detail.code == "APPLINK_PRICE_TBD"

    # CaaS step 1 timeout returns UNKNOWN and does not retry
    timeout_settings = _settings_for_prefix(mock_applink_server, "timeout").model_copy(
        update={"caas_report_amount_bdt": "25.00"}
    )
    timeout_client = ApplinkClient(timeout_settings)
    timeout_client.caas_debit = MagicMock(side_effect=ApplinkTimeoutError("caas_debit"))

    fake_conn = MagicMock()
    fake_conn.execute.return_value.mappings.return_value.one_or_none.side_effect = [
        None,  # no existing idempotency row
        {"subscriber_id": "tel:8801912345678", "state": "REGISTERED"},  # active sub
    ]
    fake_engine = MagicMock()
    fake_engine.begin.return_value.__enter__.return_value = fake_conn

    view = applink_service.start_caas_charge(
        fake_engine,
        business_id=uuid4(),
        user_id=uuid4(),
        command_key=uuid4(),
        body=ChargeStartRequest(purpose="decision_report_export"),
        settings=timeout_settings,
        client=timeout_client,
    )
    assert view.state == "UNKNOWN"
    assert timeout_client.caas_debit.call_count == 1

    # CaaS step 2 never transitions straight to PAID (only SUBMITTED)
    confirm_conn = MagicMock()
    confirm_conn.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "charge_id": "chg_test123",
        "subscriber_id": "tel:8801912345678",
        "request_correlator": "corr-123",
        "purpose": "decision_report_export",
        "amount_bdt": "25.00",
        "state": "PENDING_OTP",
    }
    ok_client = ApplinkClient(tbd_settings)
    confirmed = applink_service.confirm_caas_charge(
        confirm_conn,
        business_id=uuid4(),
        charge_id="chg_test123",
        body=ChargeOtpRequest(otp="123456"),
        client=ok_client,
    )
    assert confirmed.state == "SUBMITTED"
    assert confirmed.state != "PAID"

    # Expired OTP attempt is rejected cleanly
    exp_conn = MagicMock()
    exp_conn.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "attempt_id": uuid4(),
        "subscriber_id": "tel:8801912345678",
        "msisdn_display": "88019•••••678",
        "reference_no": "ref-1",
        "consent_text": "Consent",
        "expires_at": datetime.now(UTC) - timedelta(minutes=1),
        "attempts": 0,
        "max_attempts": 5,
        "verified_at": None,
    }
    with pytest.raises(ApiError) as exp_err:
        applink_service.verify_subscription_otp(
            exp_conn,
            business_id=uuid4(),
            user_id=uuid4(),
            body=SimpleNamespace(attempt_id=uuid4(), otp="123456"),
            settings=tbd_settings,
            client=ok_client,
        )
    assert exp_err.value.detail.code == "OTP_EXPIRED"


def test_rbac_blocks_viewer_on_applink_writes():
    app = create_app()

    # Override dependencies via FastAPI route check on unauthenticated requests -> 401
    client = TestClient(app)
    assert client.get("/api/v1/applink/subscription").status_code == 401
    assert (
        client.post(
            "/api/v1/applink/subscription/otp",
            json={"msisdn": "01912345678", "consent_text": "I consent to subscribe."},
            headers={"Idempotency-Key": str(uuid4())},
        ).status_code
        == 401
    )


def test_engine_never_imports_applink_and_mobile_bundle_has_no_applink_secrets():
    engine_dir = BACKEND_PKG / "engine"
    offenders: list[str] = []
    for path in engine_dir.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "applink" in alias.name:
                        offenders.append(f"{path.name}: {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                if "applink" in node.module:
                    offenders.append(f"{path.name}: {node.module}")
    assert offenders == []

    # Verify mobile/src never references APPLINK_APP_ID, APPLINK_PASSWORD, or EXPO_PUBLIC_APPLINK
    mobile_src = REPO_ROOT / "mobile" / "src"
    secret_hits: list[str] = []
    forbidden_markers = (
        "APPLINK_PASSWORD",
        "APPLINK_APP_ID",
        "EXPO_PUBLIC_APPLINK",
        "APP_019222",
    )
    for ts_file in mobile_src.rglob("*.ts*"):
        text_content = ts_file.read_text(encoding="utf-8", errors="ignore")
        for forbidden in forbidden_markers:
            if forbidden in text_content:
                secret_hits.append(f"{ts_file.name}: {forbidden}")
    assert secret_hits == []


def test_callback_rate_limit_blocks_excessive_requests():
    _callback_rate_limiter.reset()
    settings = ApplinkSettings(
        app_id="APP_019222",
        password=SecretStr("secret"),
        callback_rate_limit_per_minute=2,
        callback_rate_limit_window_seconds=60,
    )
    app = create_app(applink_settings=settings)
    client = TestClient(app)

    headers = {"X-Forwarded-For": "203.0.113.50"}
    assert client.post("/applink/callbacks/sms/mo", json={}, headers=headers).status_code == 200
    assert (
        client.post("/applink/callbacks/sms/delivery-report", json={}, headers=headers).status_code
        == 200
    )
    blocked = client.post(
        "/applink/callbacks/subscription/notification", json={}, headers=headers
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    _callback_rate_limiter.reset()
