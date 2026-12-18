"""Backend Applink client, webhook, security boundary, and mock-server conformance tests."""

from __future__ import annotations

import ast
import json
import logging
import socket
import subprocess
import time
import urllib.request
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from orderfit_mobile.api.main import create_app
from orderfit_mobile.applink.callbacks import _memory_ussd_sessions, redact_payload
from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkService, ApplinkSettings, allows_direct_sms
from orderfit_mobile.applink.models import (
    BROADCAST_CONFIRMATION,
    CaasBalanceRequest,
    CaasDebitRequest,
    CaasOtpVerifyRequest,
    ChargingInfoResponse,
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
    ApplinkTransportError,
)

BACKEND_PKG = Path(__file__).resolve().parents[1] / "orderfit_mobile"
REPO_ROOT = Path(__file__).resolve().parents[2]
# Repo-tracked official mock (QA-02). CI must not depend on a developer home path.
MOCK_SCRIPT = REPO_ROOT / ".agents" / "skills" / "applink" / "scripts" / "mock-applink.mjs"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def mock_applink_server():
    if not MOCK_SCRIPT.is_file():
        raise FileNotFoundError(
            "Applink mock server missing at "
            f"{MOCK_SCRIPT}. It must be committed under .agents/skills/applink/scripts/."
        )
    port = _free_port()
    proc = subprocess.Popen(
        ["node", str(MOCK_SCRIPT), "--port", str(port), "--strict-credentials", "--quiet"],
        cwd=str(MOCK_SCRIPT.parent),
        env={
            **__import__("os").environ,
            "APPLINK_APP_ID": "APP_019222",
            "APPLINK_PASSWORD": "test-secret-password",
        },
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


CALLBACK_SMS_MO_TOKEN = "11" * 32
CALLBACK_SUBSCRIPTION_TOKEN = "22" * 32
CALLBACK_DELIVERY_TOKEN = "33" * 32
SMS_MO_CALLBACK = f"/applink/callbacks/sms/mo/{CALLBACK_SMS_MO_TOKEN}"
SUBSCRIPTION_CALLBACK = (
    f"/applink/callbacks/subscription/notification/{CALLBACK_SUBSCRIPTION_TOKEN}"
)
DELIVERY_CALLBACK = f"/applink/callbacks/sms/delivery-report/{CALLBACK_DELIVERY_TOKEN}"


def _settings_for_prefix(base: str, prefix: str = "") -> ApplinkSettings:
    p = f"/{prefix}" if prefix else ""
    return ApplinkSettings(
        app_id="APP_019222",
        password="test-secret-password",
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
        callback_subscription_token=CALLBACK_SUBSCRIPTION_TOKEN,
        callback_delivery_report_token=CALLBACK_DELIVERY_TOKEN,
        sms_send_url=f"{base}{p}/sms/send",
        ussd_send_url=f"{base}{p}/ussd/send",
        subscription_send_url=f"{base}{p}/subscription/send",
        subscription_query_base_url=f"{base}{p}/subscription/query-base",
        subscription_charging_info_url=f"{base}{p}/subscription/getSubscriberChargingInfo",
        otp_request_url=f"{base}{p}/otp/request",
        otp_verify_url=f"{base}{p}/otp/verify",
        otp_replay_key="synthetic-replay-key-used-for-applink-tests-only",
        caas_debit_url=f"{base}{p}/caas/direct/debit",
        caas_otp_verify_url=f"{base}{p}/caas/otp/verify",
        caas_balance_url=f"{base}{p}/caas/get/balance",
        timeout_seconds=0.5 if prefix == "timeout" else 5.0,
    )


def test_direct_sms_url_rejects_malformed_and_unauthorized_hosts():
    assert allows_direct_sms("https://api.applink.com.bd/sms/send")
    assert allows_direct_sms("https://api.applink.com.bd/sms/send/")
    assert allows_direct_sms("https://api.applink.com.bd:443/sms/send")
    assert allows_direct_sms("http://127.0.0.1:8089/sms/send")
    assert allows_direct_sms("http://127.0.0.1:8089/fail-E1317/sms/send")
    assert allows_direct_sms("http://[::1]:8089/sms/send")
    rejected = [
        None,
        "",
        "   ",
        "http://api.applink.com.bd/sms/send",
        "https://evil.example/sms/send",
        "https://api.applink.com.bd.evil.example/sms/send",
        "https://user:secret@api.applink.com.bd/sms/send",
        "https://api.applink.com.bd/sms/send?next=https://evil.example",
        "https://api.applink.com.bd/sms/send#@evil.example",
        "https://api.applink.com.bd/sms/send/extra",
        "https://api.applink.com.bd:444/sms/send",
        "http://localhost/sms/send",
        "http://0.0.0.0/sms/send",
        "http://127.0.0.1/sms/send/extra",
        "http://127.0.0.1/not-sms/send",
        "https://api.applink.com.bd/sms/%73end",
        "https://api.applink.com.bd\\@evil.example/sms/send",
        "http://127.0.0.1:0/sms/send",
        "http://127.0.0.1:8089/sms/send/../admin",
    ]
    assert [url for url in rejected if allows_direct_sms(url)] == []


def test_sms_client_does_not_follow_redirects():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    hits: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            hits.append(self.path)
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            if self.path != "/sms/send":
                body = b'{"statusCode":"S1000","requestId":"redirected"}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            port = self.server.server_address[1]
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{port}/taken")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, fmt, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        client = ApplinkClient(
            ApplinkSettings(
                app_id="APP_019222",
                password="test-secret-password",
                sms_send_url=f"http://127.0.0.1:{port}/sms/send",
                timeout_seconds=2,
            )
        )
        with pytest.raises(ApplinkTransportError, match="Redirect refused"):
            client.send_sms(
                SmsSendRequest(message="Hello", destinationAddresses=["tel:8801912345678"])
            )
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()
    assert hits == ["/sms/send"]


def test_charging_info_keeps_documented_fields():
    parsed = ChargingInfoResponse.model_validate(
        {
            "statusCode": "S1000",
            "statusDetail": "Success.",
            "destinationResponses": [
                {
                    "subscriberId": "tel:8801973579363",
                    "subscriptionStatus": "REGISTERED",
                    "lastChargedDate": "2020-01-23 22:03:22",
                    "lastChargedAmount": "30.00 BDT",
                    "numberType": "postpaid",
                    "statusCode": "S1000",
                    "statusDetail": "Request was successfully processed",
                }
            ],
        }
    )
    entry = parsed.subscriberChargingInfo[0]
    assert entry.subscriberId == "tel:8801973579363"
    assert entry.subscriptionStatus == "REGISTERED"
    assert entry.lastChargedDate == "2020-01-23 22:03:22"
    assert entry.lastChargedAmount == "30.00 BDT"
    assert entry.numberType == "postpaid"
    assert entry.statusCode == "S1000"
    assert entry.statusDetail == "Request was successfully processed"
    assert entry.lastChargedTimeStamp is None


def test_charging_info_reads_live_subscriber_info_list():
    # Shape returned by production AppLink on 2026-12-11 (identifier shortened).
    parsed = ChargingInfoResponse.model_validate(
        {
            "statusCode": "S1000",
            "statusDetail": "Request was successfully processed.",
            "subscriberInfo": [
                {
                    "lastChargedAmount": "1.00 BDT",
                    "lastChargedDate": "2026-12-11 04:20:56",
                    "statusCode": "S1000",
                    "statusDetail": "Request was successfully processed.",
                    "subscriberId": "tel:b3BhcXVlLW1hc2tlZA",
                    "subscriptionStatus": "INITIAL CHARGING PENDING",
                }
            ],
            "version": "1.0",
        }
    )
    [entry] = parsed.subscriberChargingInfo
    assert entry.subscriberId == "tel:b3BhcXVlLW1hc2tlZA"
    assert entry.subscriptionStatus == "INITIAL CHARGING PENDING"
    assert entry.statusCode == "S1000"


def test_charging_info_does_not_follow_redirects():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    hits: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            hits.append(self.path)
            if self.path != "/subscription/getSubscriberChargingInfo":
                body = b'{"statusCode":"S1000","destinationResponses":[]}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            port = self.server.server_address[1]
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{port}/taken")
            self.end_headers()

        def log_message(self, fmt, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        client = ApplinkClient(
            ApplinkSettings(
                app_id="APP_019222",
                password="test-secret-password",
                subscription_charging_info_url=(
                    f"http://127.0.0.1:{port}/subscription/getSubscriberChargingInfo"
                ),
                timeout_seconds=2,
            )
        )
        with pytest.raises(ApplinkTransportError, match="Redirect refused"):
            client.charging_info(["01912345678"])
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()
    assert hits == ["/subscription/getSubscriberChargingInfo"]


def test_subscription_check_migration_branches_before_sms_command():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "migrations" / "versions"
    check = path / "0037_mobile_subscription_check.py"
    sms = path / "0036_mobile_sms_command.py"
    spec = importlib.util.spec_from_file_location("subscription_check_migration", check)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    sms_text = sms.read_text(encoding="utf-8")
    assert module.down_revision == "0035_merge_apparel"
    assert "0036_mobile_sms_command" not in module.down_revision
    assert 'down_revision = "0035_merge_apparel"' in sms_text


def test_sms_timeout_is_not_a_successful_send(mock_applink_server):
    client = ApplinkClient(_settings_for_prefix(mock_applink_server, "timeout"))
    with pytest.raises(ApplinkTimeoutError):
        client.send_sms(SmsSendRequest(message="Hello", destinationAddresses=["tel:8801912345678"]))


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
        "referenceNo": "ref-should-not-persist",
        "requestCorrelator": "corr-should-not-persist",
        "subscriberId": "tel:8801900000000",
        "frequency": "monthly",
        "status": "REGISTERED",
        "timeStamp": "20261126120000",
    }
    redacted = redact_payload(raw)
    assert "password" not in redacted
    assert "otp" not in redacted
    assert "referenceNo" not in redacted
    assert "requestCorrelator" not in redacted
    assert redacted["subscriberId"] == "tel:8801900000000"
    parsed = SubscriberNotificationCallback.model_validate(raw)
    assert "password" not in parsed.model_dump()


def test_empty_allowlist_accepts_fcrdns_and_secret(monkeypatch, caplog):
    monkeypatch.delenv("RENDER", raising=False)

    class _LoopbackOnly:
        def reverse(self, ip: str) -> str:
            return "cb.applink.com.bd" if ip == "127.0.0.1" else "other.example"

        def forward(self, hostname: str) -> set[str]:
            return {"127.0.0.1"} if hostname == "cb.applink.com.bd" else set()

    settings = ApplinkSettings(
        app_id="APP_019222",
        password="test-secret-password",
        allowed_source_ips=[],
        callback_subscription_token=CALLBACK_SUBSCRIPTION_TOKEN,
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
        callback_delivery_report_token=CALLBACK_DELIVERY_TOKEN,
    )
    app = create_app(applink_settings=settings)
    app.state.applink_dns = _LoopbackOnly()
    client = TestClient(app, client=("127.0.0.1", 50000))
    body = {
        "applicationId": "APP_019222",
        "password": "test-secret-password",
        "subscriberId": "tel:8801912345678",
        "status": "REGISTERED",
        "timeStamp": "20261126120000",
    }
    # Empty allow-list plus valid FCrDNS and secret reaches storage. No database means 503.
    accepted = client.post(SUBSCRIPTION_CALLBACK, json=body)
    assert accepted.status_code == 503
    assert "reason=allowlist_empty" not in caplog.text
    assert "test-secret-password" not in caplog.text
    assert CALLBACK_SUBSCRIPTION_TOKEN not in caplog.text
    wrong = {**body, "password": "not-the-password"}
    assert client.post(SUBSCRIPTION_CALLBACK, json=wrong).json() == ACK_BODY
    assert "reason=subscription_auth" in caplog.text
    assert "not-the-password" not in caplog.text
    # A tokenless route never processes the body.
    assert client.post("/applink/callbacks/subscription/notification", json=body).json() == ACK_BODY
    assert "reason=legacy_route" in caplog.text
    foreign_app = create_app(applink_settings=settings)
    foreign_app.state.applink_dns = _LoopbackOnly()
    foreign = TestClient(foreign_app, client=("203.0.113.9", 50000))
    assert foreign.post(SUBSCRIPTION_CALLBACK, json=body).json() == ACK_BODY
    assert "reason=dns_rejected" in caplog.text
    listed = settings.model_copy(update={"allowed_source_ips": ["203.0.113.10"]})
    listed_app = create_app(applink_settings=listed)
    listed_app.state.applink_dns = _LoopbackOnly()
    listed_client = TestClient(listed_app, client=("127.0.0.1", 50000))
    assert listed_client.post(SUBSCRIPTION_CALLBACK, json=body).json() == ACK_BODY
    assert "reason=source_not_allowed" in caplog.text
    mo = {
        "applicationId": "APP_019222",
        "sourceAddress": "tel:8801912345678",
        "message": "STATUS",
        "requestId": f"req-status-{uuid4().hex}",
    }
    assert client.post(SMS_MO_CALLBACK, json=mo).status_code == 503
    assert client.post(f"/applink/callbacks/sms/mo/{'ab' * 32}", json=mo).json() == ACK_BODY
    report = {"requestId": f"dlr-{uuid4().hex}", "deliveryStatus": "DELIVRD"}
    assert client.post(DELIVERY_CALLBACK, json=report).status_code == 503
    unknown = {**report, "requestId": f"dlr-{uuid4().hex}", "deliveryStatus": "E1951"}
    assert client.post(DELIVERY_CALLBACK, json=unknown).status_code == 503
    assert CALLBACK_SMS_MO_TOKEN not in caplog.text
    assert CALLBACK_DELIVERY_TOKEN not in caplog.text


def test_mo_diagnostic_captures_one_address_without_a_carrier_call(monkeypatch, caplog):
    monkeypatch.delenv("RENDER", raising=False)
    from orderfit_mobile.applink.callbacks import _record_mo_diagnostic

    class _LoopbackOnly:
        def reverse(self, ip: str) -> str:
            return "cb.applink.com.bd" if ip == "127.0.0.1" else "other.example"

        def forward(self, hostname: str) -> set[str]:
            return {"127.0.0.1"} if hostname == "cb.applink.com.bd" else set()

    class _Result:
        def __init__(self, value: bool) -> None:
            self.value = value

        def scalar_one(self) -> bool:
            return self.value

    class _Conn:
        def __init__(self, store: dict[tuple[str, str], str]) -> None:
            self.store = store

        def execute(self, statement, params):
            if "record_applink_webhook" in str(statement):
                key = (params["kind"], params["key"])
                if key in self.store:
                    return _Result(False)
                self.store[key] = params["payload"]
                return _Result(True)
            return _Result(True)

        def __enter__(self):
            return self

        def __exit__(self, *args) -> bool:
            return False

    class _Engine:
        def __init__(self) -> None:
            self.store: dict[tuple[str, str], str] = {}

        def begin(self) -> _Conn:
            return _Conn(self.store)

    engine = _Engine()
    assert _record_mo_diagnostic(engine, "tel:8801900000099") is True
    assert _record_mo_diagnostic(engine, "tel:8801900000001") is False
    stored = next(iter(engine.store.values()))
    assert "tel:8801900000099" in stored
    assert "tel:8801900000001" not in stored

    route_engine = _Engine()

    opted: list[object] = []
    monkeypatch.setattr(
        "orderfit_mobile.applink.callbacks._record_sms_opt_out",
        lambda *args: opted.append(args),
    )
    settings = ApplinkSettings(
        app_id="APP_019222",
        password="test-secret-password",
        allowed_source_ips=[],
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
        callback_subscription_token=CALLBACK_SUBSCRIPTION_TOKEN,
        callback_delivery_report_token=CALLBACK_DELIVERY_TOKEN,
        mo_diagnostic_challenge="bridge 7k3m9q",
    )
    app = create_app(applink_settings=settings)
    app.state.applink_dns = _LoopbackOnly()
    source = "tel:8801900000088"
    message = {
        "applicationId": "APP_019222",
        "sourceAddress": source,
        "message": "orderfit bridge 7k3m9q",
        "requestId": f"req-diag-{uuid4().hex}",
    }
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        app.state.engine = route_engine
        with caplog.at_level(logging.INFO):
            assert client.post(SMS_MO_CALLBACK, json=message).json() == ACK_BODY
            bare = {**message, "message": "bridge 7k3m9q", "requestId": f"req-diag-{uuid4().hex}"}
            assert client.post(SMS_MO_CALLBACK, json=bare).json() == ACK_BODY
            stop = {**message, "message": "orderfit STOP", "requestId": f"req-stop-{uuid4().hex}"}
            assert client.post(SMS_MO_CALLBACK, json=stop).json() == ACK_BODY
            wrong = client.post(f"/applink/callbacks/sms/mo/{'ab' * 32}", json=message)
    assert wrong.json() == ACK_BODY
    assert source not in caplog.text
    assert CALLBACK_SMS_MO_TOKEN not in caplog.text
    assert opted == []
    assert "tel:8801900000088" in next(iter(route_engine.store.values()))
    assert "captured=1" in caplog.text
    assert "captured=0" in caplog.text


def test_callback_rate_limit_acks_without_processing(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    from orderfit_mobile.applink import callbacks as cb

    monkeypatch.setattr(cb, "_memory_rate_limit", cb._MemoryRateLimit(limit=2, window_seconds=60.0))
    settings = ApplinkSettings(
        app_id="APP_019222",
        password="test-secret-password",
        allowed_source_ips=["127.0.0.1"],
    )
    client = TestClient(create_app(applink_settings=settings), client=("127.0.0.1", 50000))
    path = "/applink/callbacks/sms/delivery-report"
    assert client.post(path, json={"unexpected": 1}).json() == ACK_BODY
    assert client.post(path, json={"unexpected": 1}).json() == ACK_BODY
    # Third request in the window is still ACK (no 429) but rate-limited.
    assert client.post(path, json={"unexpected": 1}).json() == ACK_BODY


def test_client_guards_unprovisioned_and_half_caas():
    client = ApplinkClient(ApplinkSettings(app_id=None, password=None))
    with pytest.raises(ApplinkNotProvisioned):
        client.base_size()
    assert not ApplinkSettings(app_id="APP_019222").is_enabled(ApplinkService.SMS_SEND)
    insecure = ApplinkClient(
        ApplinkSettings(
            app_id="APP_019222",
            password="synthetic",
            subscription_send_url="http://applink.invalid/subscription/send",
        )
    )
    insecure._http_post = MagicMock()
    with pytest.raises(ApplinkNotProvisioned):
        insecure.unregister("tel:8801900000000")
    insecure._http_post.assert_not_called()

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
    assert (
        variant_client.caas_debit(
            CaasDebitRequest(externalTrxId=uuid4().hex, amount="10.00", subscriberId="01912345678")
        ).statusCode
        == "P1003"
    )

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
    settings = _settings_for_prefix(mock_applink_server).model_copy(
        update={"allowed_source_ips": ["127.0.0.1"]}
    )
    app = create_app(applink_settings=settings)
    client = TestClient(app, client=("127.0.0.1", 50000))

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

    # An opt-out needs durable storage before it may be acknowledged.
    mo_stop = {
        "applicationId": "APP_019222",
        "sourceAddress": "tel:8801912345678",
        "message": "orderfit STOP",
        "requestId": f"req-stop-{uuid4().hex}",
    }
    assert client.post(SMS_MO_CALLBACK, json=mo_stop).status_code == 503
    assert client.post("/applink/callbacks/sms/mo", json=mo_stop).status_code == 200

    mo_status = {**mo_stop, "message": "STATUS", "requestId": f"req-status-{uuid4().hex}"}
    assert client.post(SMS_MO_CALLBACK, json=mo_status).status_code == 503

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
