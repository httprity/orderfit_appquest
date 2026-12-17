"""Direct SMS commands against disposable PostgreSQL and the official Applink mock."""

from __future__ import annotations

import json
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_applink import CALLBACK_DELIVERY_TOKEN, DELIVERY_CALLBACK
from test_applink import mock_applink_server as mock_applink_server
from test_mobile_postgres import database as database
from test_mobile_postgres import provisioned as provisioned
from test_mobile_postgres import signin

from orderfit_mobile.api.main import create_app
from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkSettings
from orderfit_mobile.applink.models import SmsDestinationResponse, SmsSendResponse
from orderfit_mobile.applink.status import ApplinkTimeoutError
from orderfit_mobile.config import Settings

pytestmark = pytest.mark.skipif(
    os.environ.get("ORDERFIT_MOBILE_TEST_DOCKER") != "1",
    reason="Set ORDERFIT_MOBILE_TEST_DOCKER=1 for disposable PostgreSQL",
)

ALERT = "/api/v1/applink/alerts/sms"
COMMANDS = "/api/v1/applink/alerts/sms/commands"
# The official mock returns the catalog sample address rather than echoing the request.
SUBSCRIBER = "tel:8801959979376"
MESSAGE = "OrderFit: A reserve breach needs attention."


def _settings(base: str, **updates) -> ApplinkSettings:
    values = {
        "app_id": "APP_019222",
        "password": "test-secret-password",
        "sms_send_url": f"{base}/sms/send",
        "timeout_seconds": 5,
    }
    values.update(updates)
    return ApplinkSettings(**values)


def _client(runtime_url: str, settings: ApplinkSettings) -> TestClient:
    return TestClient(create_app(Settings(database_url=runtime_url), settings))


def _headers(client: TestClient, data: dict, *, viewer: bool = False) -> dict[str, str]:
    return {
        **signin(client, data, viewer=viewer),
        "X-Business-Id": str(data["business"]),
        "Idempotency-Key": str(uuid4()),
    }


def _subscribe(admin, data: dict, *, state: str = "REGISTERED") -> None:
    with admin.begin() as db:
        # One MSISDN can be reserved by only one business. Earlier tests in this
        # module release it before the next business records consent.
        db.execute(
            text("DELETE FROM mobile.applink_subscription WHERE subscriber_id = :subscriber"),
            {"subscriber": SUBSCRIBER},
        )
        db.execute(
            text("""
                INSERT INTO mobile.applink_subscription (
                    business_id, state, subscriber_id, consented_by, consented_at, confirmed_at
                ) VALUES (:business, :state, :subscriber, :owner,
                          clock_timestamp(), clock_timestamp())
            """),
            {**data, "state": state, "subscriber": SUBSCRIBER},
        )


def _sms_bodies(base: str) -> list[dict]:
    with urllib.request.urlopen(f"{base}/__report", timeout=2) as response:
        rows = json.load(response)
    return [json.loads(row["body"]) for row in rows if row["service"] == "sms-send"]


def _post(client: TestClient, headers: dict, message: str = MESSAGE, key: str | None = None):
    sent = dict(headers)
    if key is not None:
        sent["Idempotency-Key"] = key
    return client.post(ALERT, headers=sent, json={"message": message})


def test_direct_sms_accepts_once_and_does_not_confirm_delivery(
    database, provisioned, mock_applink_server
):
    admin, runtime_url = database
    _provisioned, data = provisioned
    _subscribe(admin, data)
    before = len(_sms_bodies(mock_applink_server))
    settings = _settings(mock_applink_server)
    with _client(runtime_url, settings) as client:
        headers = _headers(client, data)
        first = _post(client, headers)
        assert first.status_code == 200, first.text
        body = first.json()
        assert body["sent"] is True
        assert body["accepted"] is True
        assert body["delivery_confirmed"] is False
        assert body["request_id"]
        assert body["masked_address"] != SUBSCRIBER
        assert "sourceAddress" not in body

        replay = _post(client, headers, key=headers["Idempotency-Key"])
        assert replay.status_code == 200
        assert replay.json() == body

        conflict = _post(client, headers, message="Different text", key=headers["Idempotency-Key"])
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

        extra = client.post(
            ALERT,
            headers=_headers(client, data),
            json={"message": MESSAGE, "destinationAddresses": ["tel:8801900000000"]},
        )
        assert extra.status_code == 422
        viewer = _post(client, _headers(client, data, viewer=True))
        assert viewer.status_code == 403

        listed = client.get(COMMANDS, headers=_headers(client, data))
        assert listed.status_code == 200
        assert listed.json() == []

        report = client.post(
            "/applink/callbacks/sms/delivery-report",
            json={
                "requestId": body["request_id"],
                "destinationAddress": SUBSCRIBER,
                "deliveryStatus": "DELIVRD",
                "timeStamp": "20261206120000",
            },
        )
        assert report.status_code == 200
        assert report.json()["statusCode"] == "S1000"

    sent = _sms_bodies(mock_applink_server)[before:]
    assert len(sent) == 1
    assert sent[0]["destinationAddresses"] == [SUBSCRIBER]
    assert sent[0]["message"] == MESSAGE
    assert sent[0]["applicationId"] == "APP_019222"
    assert sent[0]["deliveryStatusRequest"] == "1"
    assert "sourceAddress" not in sent[0]
    with admin.connect() as db:
        log = db.execute(
            text("""
                SELECT delivery_status FROM mobile.applink_sms_log
                 WHERE business_id = :business AND request_id = :request
            """),
            {"business": data["business"], "request": body["request_id"]},
        ).scalar_one()
        reports = db.execute(
            text("SELECT count(*) FROM mobile.applink_delivery_report")
        ).scalar_one()
        stored = db.execute(
            text("""
                SELECT request_digest, subscriber_id, state
                  FROM mobile.applink_sms_command
                 WHERE business_id = :business AND command_key = :key
            """),
            {"business": data["business"], "key": headers["Idempotency-Key"]},
        ).one()
    assert log is None
    assert reports == 0
    assert stored.state == "ACCEPTED"
    assert stored.subscriber_id == SUBSCRIBER
    assert (
        bytes(stored.request_digest)
        == sha256(json.dumps([MESSAGE, SUBSCRIBER], separators=(",", ":")).encode()).digest()
    )

    with admin.begin() as db:
        db.execute(
            text("""
                UPDATE mobile.applink_sms_command
                   SET subscriber_id = 'tel:8801900000000'
                 WHERE business_id = :business AND command_key = :key
            """),
            {"business": data["business"], "key": headers["Idempotency-Key"]},
        )
    with _client(runtime_url, settings) as client:
        changed = _post(client, headers, key=headers["Idempotency-Key"])
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert len(_sms_bodies(mock_applink_server)) == before + 1


def test_failed_and_unknown_sms_are_not_recorded_as_sent(
    database, provisioned, mock_applink_server
):
    admin, runtime_url = database
    _provisioned, data = provisioned
    _subscribe(admin, data)
    before = len(_sms_bodies(mock_applink_server))
    failed = _settings(
        mock_applink_server, sms_send_url=f"{mock_applink_server}/fail-E1317/sms/send"
    )
    with _client(runtime_url, failed) as client:
        headers = _headers(client, data)
        rejected = _post(client, headers)
        assert rejected.status_code == 502
        assert rejected.json()["error"]["code"] == "APPLINK_REJECTED"
        again = _post(client, headers, key=headers["Idempotency-Key"])
        assert again.status_code == 502
    with admin.connect() as db:
        row = db.execute(
            text("""
                SELECT state, carrier_status FROM mobile.applink_sms_command
                 WHERE business_id = :business AND command_key = :key
            """),
            {**data, "key": headers["Idempotency-Key"]},
        ).one()
        logs = db.execute(
            text("SELECT count(*) FROM mobile.applink_sms_log WHERE business_id = :business"),
            data,
        ).scalar_one()
    assert row.state == "REJECTED"
    assert row.carrier_status == "E1317"
    assert logs == 0
    after_reject = len(_sms_bodies(mock_applink_server))
    assert after_reject == before + 1

    calls: list[object] = []

    class TimeoutCarrier(ApplinkClient):
        def send_sms(self, request, *, preserve_addresses=False):
            calls.append(request)
            raise ApplinkTimeoutError("sms_send")

    unknown = _settings(mock_applink_server)
    app = create_app(Settings(database_url=runtime_url), unknown)
    with TestClient(app) as client:
        app.state.applink_client = TimeoutCarrier(unknown)
        headers = _headers(client, data)
        timed = _post(client, headers)
        assert timed.status_code == 503
        assert timed.json()["error"]["code"] == "APPLINK_UNKNOWN"
        repeated = _post(client, headers, key=headers["Idempotency-Key"])
        assert repeated.status_code == 503
        assert repeated.json()["error"]["code"] == "APPLINK_UNKNOWN"
        listed = client.get(COMMANDS, headers=headers).json()
    assert len(calls) == 1
    assert listed[0]["state"] == "UNKNOWN"
    assert listed[0]["stale"] is True
    assert listed[0]["delivery_confirmed"] is False
    assert SUBSCRIBER not in json.dumps(listed)
    assert len(_sms_bodies(mock_applink_server)) == after_reject


def test_partial_carrier_acceptance_is_not_a_success(database, provisioned, mock_applink_server):
    admin, runtime_url = database
    _provisioned, data = provisioned
    _subscribe(admin, data)
    settings = _settings(mock_applink_server)

    class PartialCarrier(ApplinkClient):
        def send_sms(self, request, *, preserve_addresses=False):
            response = super().send_sms(request, preserve_addresses=preserve_addresses)
            failed = SmsDestinationResponse(
                address=SUBSCRIBER, statusCode="E1317", statusDetail="Invalid MSISDN"
            )
            return response.model_copy(
                update={"statusCode": "S1000", "destinationResponses": [failed]}
            )

    app = create_app(Settings(database_url=runtime_url), settings)
    with TestClient(app) as client:
        app.state.applink_client = PartialCarrier(settings)
        result = _post(client, _headers(client, data))
        assert result.status_code == 502
        assert result.json()["error"]["code"] == "APPLINK_REJECTED"
    with admin.connect() as db:
        state, logs = db.execute(
            text("""
                SELECT c.state,
                       (SELECT count(*) FROM mobile.applink_sms_log AS l
                         WHERE l.business_id = c.business_id)
                  FROM mobile.applink_sms_command AS c
                 WHERE c.business_id = :business
            """),
            data,
        ).one()
    assert state == "REJECTED"
    assert logs == 0


@pytest.mark.parametrize("opaque", [False, True])
def test_delivery_keeps_both_ids_and_masked_echo_is_not_retried(
    database, provisioned, mock_applink_server, monkeypatch, opaque
):
    admin, runtime_url = database
    _provisioned, data = provisioned
    if opaque:
        monkeypatch.setitem(globals(), "SUBSCRIBER", "tel:" + "Ab-3_" * 20)
    _subscribe(admin, data)
    settings = _settings(
        mock_applink_server,
        callback_delivery_report_token=CALLBACK_DELIVERY_TOKEN,
    )
    request_id = "request-id-kept-" + uuid4().hex
    message_id = "message-id-ignored-" + uuid4().hex
    masked_request = "request-id-masked-" + uuid4().hex
    masked_message = "message-id-masked-" + uuid4().hex

    class DistinctIdCarrier(ApplinkClient):
        def send_sms(self, request, *, preserve_addresses=False):
            return SmsSendResponse(
                statusCode="S1000",
                requestId=request_id,
                destinationResponses=[
                    SmsDestinationResponse(
                        address=SUBSCRIBER,
                        messageId=message_id,
                        statusCode="S1000",
                    )
                ],
            )

    app = create_app(Settings(database_url=runtime_url), settings)
    with TestClient(app) as client:
        app.state.applink_client = DistinctIdCarrier(settings)
        accepted = _post(client, _headers(client, data))
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["request_id"] == request_id
        assert accepted.json()["request_id"] != message_id
        duplicate = client.post(
            DELIVERY_CALLBACK,
            json={
                "requestId": message_id,
                "destinationAddress": SUBSCRIBER,
                "deliveryStatus": "DELIVRD",
                "timeStamp": "20261208115900",
            },
        )
        assert duplicate.status_code == 200
        for _ in range(2):
            delivered = client.post(
                DELIVERY_CALLBACK,
                json={
                    "requestId": request_id,
                    "destinationAddress": SUBSCRIBER,
                    "deliveryStatus": "DELIVRD",
                    "timeStamp": "20261208120000",
                },
            )
            assert delivered.status_code == 200
        mismatched = client.post(
            DELIVERY_CALLBACK,
            json={
                "requestId": message_id,
                "destinationAddress": "tel:88019XXXXX376",
                "deliveryStatus": "UNDELIV",
                "timeStamp": "20261208120100",
            },
        )
        assert mismatched.status_code == 200

    class MaskedCarrier(ApplinkClient):
        def __init__(self, settings):
            super().__init__(settings)
            self.calls = 0

        def send_sms(self, request, *, preserve_addresses=False):
            self.calls += 1
            return SmsSendResponse(
                statusCode="S1000",
                requestId=masked_request,
                destinationResponses=[
                    SmsDestinationResponse(
                        address="tel:88019XXXXX376",
                        messageId=masked_message,
                        statusCode="S1000",
                    )
                ],
            )

    masked = MaskedCarrier(settings)
    app = create_app(Settings(database_url=runtime_url), settings)
    with TestClient(app) as client:
        app.state.applink_client = masked
        headers = _headers(client, data)
        ambiguous = _post(client, headers)
        assert ambiguous.status_code == 503
        assert ambiguous.json()["error"]["code"] == "APPLINK_UNKNOWN"
        again = _post(client, headers, key=headers["Idempotency-Key"])
        assert again.status_code == 503
        assert again.json()["error"]["code"] == "APPLINK_UNKNOWN"
        assert masked.calls == 1
        confirmed_destination = client.post(
            DELIVERY_CALLBACK,
            json={
                "requestId": masked_request,
                "destinationAddress": SUBSCRIBER,
                "deliveryStatus": "DELIVRD",
                "timeStamp": "20261208120200",
            },
        )
        assert confirmed_destination.status_code == 200
        masked_destination = client.post(
            DELIVERY_CALLBACK,
            json={
                "requestId": masked_message,
                "destinationAddress": "tel:88019XXXXX376",
                "deliveryStatus": "DELIVRD",
                "timeStamp": "20261208120300",
            },
        )
        assert masked_destination.status_code == 200

    with admin.connect() as db:
        stored = db.execute(
            text("""
                SELECT request_id, delivery_status
                  FROM mobile.applink_sms_log
                 WHERE business_id = :business AND request_id = :request
            """),
            {**data, "request": request_id},
        ).one()
        reports = db.execute(
            text("""
                SELECT count(*) FROM mobile.applink_delivery_report
                 WHERE request_id = :request
            """),
            {"request": request_id},
        ).scalar_one()
        accepted_command = db.execute(
            text("""
                SELECT request_id, message_id
                  FROM mobile.applink_sms_command
                 WHERE business_id = :business AND request_id = :request
            """),
            {**data, "request": request_id},
        ).one()
        command = db.execute(
            text("""
                SELECT state, request_id, message_id
                  FROM mobile.applink_sms_command
                 WHERE business_id = :business AND request_id = :masked_request
            """),
            {**data, "masked_request": masked_request},
        ).one()
        ambiguous_log = db.execute(
            text("""
                SELECT count(*) FROM mobile.applink_sms_log
                 WHERE business_id = :business AND request_id = :masked_request
            """),
            {**data, "masked_request": masked_request},
        ).scalar_one()
    assert stored.request_id == request_id
    assert stored.delivery_status == "DELIVERED"
    assert reports == 1
    assert accepted_command.message_id == message_id
    assert command.state == "UNKNOWN"
    assert command.request_id == masked_request
    assert command.message_id == masked_message
    assert ambiguous_log == 0


def test_sms_rate_limit_is_per_user_and_business(database, provisioned, mock_applink_server):
    admin, runtime_url = database
    _provisioned, data = provisioned
    _subscribe(admin, data)
    before = len(_sms_bodies(mock_applink_server))
    with admin.begin() as db:
        db.execute(
            text("""
                INSERT INTO mobile.applink_sms_attempt (id, business_id, user_id)
                SELECT gen_random_uuid(), :business, :owner FROM generate_series(1, 5)
            """),
            data,
        )
    with _client(runtime_url, _settings(mock_applink_server)) as client:
        limited = _post(client, _headers(client, data))
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "APPLINK_RATE_LIMIT"
        assert limited.headers["retry-after"] == "600"
    with admin.begin() as db:
        db.execute(
            text("DELETE FROM mobile.applink_sms_attempt WHERE business_id = :business"), data
        )
        db.execute(
            text("""
                INSERT INTO mobile.applink_sms_attempt (id, business_id, user_id)
                SELECT gen_random_uuid(), :business, :viewer FROM generate_series(1, 20)
            """),
            data,
        )
    with _client(runtime_url, _settings(mock_applink_server)) as client:
        business_limited = _post(client, _headers(client, data))
    assert business_limited.status_code == 429
    assert len(_sms_bodies(mock_applink_server)) == before


def test_registered_without_consent_time_does_not_send(database, provisioned, mock_applink_server):
    admin, runtime_url = database
    _provisioned, data = provisioned
    before = len(_sms_bodies(mock_applink_server))
    with admin.begin() as db:
        db.execute(
            text("DELETE FROM mobile.applink_subscription WHERE subscriber_id = :subscriber"),
            {"subscriber": SUBSCRIBER},
        )
        db.execute(
            text("""
                INSERT INTO mobile.applink_subscription (
                    business_id, state, subscriber_id, consented_at
                ) VALUES (:business, 'REGISTERED', :subscriber, NULL)
            """),
            {**data, "subscriber": SUBSCRIBER},
        )
    with _client(runtime_url, _settings(mock_applink_server)) as client:
        missing = _post(client, _headers(client, data))
    assert missing.status_code == 409
    assert missing.json()["error"]["code"] == "SUBSCRIBER_NOT_CONSENTED"
    assert len(_sms_bodies(mock_applink_server)) == before


def test_unconsented_business_does_not_send(database, provisioned, mock_applink_server):
    admin, runtime_url = database
    _provisioned, data = provisioned
    before = len(_sms_bodies(mock_applink_server))
    with _client(runtime_url, _settings(mock_applink_server)) as client:
        missing = _post(client, _headers(client, data))
        assert missing.status_code == 409
        assert missing.json()["error"]["code"] == "SUBSCRIBER_NOT_CONSENTED"
    with admin.connect() as db:
        attempts = db.execute(
            text("SELECT count(*) FROM mobile.applink_sms_attempt WHERE business_id = :business"),
            data,
        ).scalar_one()
        commands = db.execute(
            text("SELECT count(*) FROM mobile.applink_sms_command WHERE business_id = :business"),
            data,
        ).scalar_one()
    assert attempts == 1
    assert commands == 0
    assert len(_sms_bodies(mock_applink_server)) == before


def test_unauthorized_sms_host_is_rejected(database, provisioned, mock_applink_server):
    _admin, runtime_url = database
    _provisioned, data = provisioned
    before = len(_sms_bodies(mock_applink_server))
    settings = _settings(mock_applink_server, sms_send_url="https://evil.example/sms/send")
    with _client(runtime_url, settings) as client:
        rejected = _post(client, _headers(client, data))
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "APPLINK_UNAVAILABLE"
    assert len(_sms_bodies(mock_applink_server)) == before


def test_concurrent_same_key_sends_once(database, provisioned, mock_applink_server):
    admin, runtime_url = database
    _provisioned, data = provisioned
    _subscribe(admin, data)
    before = len(_sms_bodies(mock_applink_server))
    app = create_app(Settings(database_url=runtime_url), _settings(mock_applink_server))
    with TestClient(app) as client:
        headers = _headers(client, data)
        gate = Barrier(2)

        def send():
            gate.wait(timeout=5)
            return _post(client, headers, key=headers["Idempotency-Key"]).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(lambda _item: send(), (1, 2)))
    assert len(_sms_bodies(mock_applink_server)) == before + 1
    assert statuses[0] == 200
    assert statuses[1] in {200, 409}


def test_operator_resolution_does_not_send_or_mark_delivery(database, provisioned):
    admin, _runtime = database
    _provisioned, data = provisioned
    command = uuid4()
    with admin.begin() as db:
        db.execute(
            text("""
                INSERT INTO mobile.applink_sms_command (
                    business_id, user_id, command_key, request_digest, subscriber_id,
                    masked_address, state
                ) VALUES (
                    :business, :owner, :key, :digest, :subscriber, 'tel:880*******678', 'PENDING'
                )
            """),
            {
                **data,
                "key": command,
                "digest": sha256(b"pending").digest(),
                "subscriber": SUBSCRIBER,
            },
        )
        fresh = db.execute(
            text("""
                SELECT mobile.resolve_applink_sms_command(
                    :business, :owner, :key, 'ACCEPTED', 'operator-request'
                )
            """),
            {**data, "key": command},
        ).scalar_one()
        assert fresh is False
        db.execute(
            text("""
                UPDATE mobile.applink_sms_command
                   SET created_at = clock_timestamp() - interval '2 minutes'
                 WHERE command_key = :key
            """),
            {"key": command},
        )
        resolved = db.execute(
            text("""
                SELECT mobile.resolve_applink_sms_command(
                    :business, :owner, :key, 'ACCEPTED', 'operator-request'
                )
            """),
            {**data, "key": command},
        ).scalar_one()
        log = db.execute(
            text("""
                SELECT delivery_status FROM mobile.applink_sms_log
                 WHERE business_id = :business AND request_id = 'operator-request'
            """),
            data,
        ).scalar_one()
        visible = db.execute(
            text("""
                SELECT state, masked_address, request_id
                  FROM mobile.applink_unresolved_sms_commands()
                 WHERE command_key = :key
            """),
            {"key": command},
        ).one_or_none()
    assert resolved is True
    assert log is None
    assert visible is None
