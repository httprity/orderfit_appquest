"""The single carrier OTP request records its sanitized outcome without changing classification."""

from __future__ import annotations

import json
import logging
from uuid import uuid4

import pytest

from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkSettings
from orderfit_mobile.applink.models import OtpRequest, OtpRequestResponse
from orderfit_mobile.applink.status import ApplinkPlatformError, ApplinkTransportError
from orderfit_mobile.services.pro_activation import _send_otp

ADDRESS = "tel:8801912345678"
REFERENCE = "213561321321613"


class _Client:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = 0

    def otp_request(self, request):
        self.calls += 1
        assert request.subscriberId == ADDRESS
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def _rejected(code: str, detail: str) -> ApplinkPlatformError:
    return ApplinkPlatformError(status_code=code, status_detail=detail, service="otp_request")


@pytest.mark.parametrize(
    ("outcome", "expected", "logged"),
    [
        (
            OtpRequestResponse(statusCode="S1000", statusDetail="Success", referenceNo=REFERENCE),
            (REFERENCE, None),
            "result=SENT status=S1000",
        ),
        (
            OtpRequestResponse(statusCode="S1000", statusDetail="Success"),
            (None, None),
            "result=NO_REFERENCE status=S1000",
        ),
        (
            _rejected("E1603", "Temporary system error"),
            (None, None),
            "result=REJECTED status=E1603 detail=Temporary system error classified=UNKNOWN",
        ),
        (
            _rejected("E1343", "Not allowed"),
            (None, "NUMBER_NOT_ELIGIBLE"),
            "status=E1343 detail=Not allowed classified=NUMBER_NOT_ELIGIBLE",
        ),
        (
            _rejected("E1351", "user already registered"),
            (None, "APPLINK_ALREADY_SUBSCRIBED"),
            "status=E1351 detail=user already registered classified=APPLINK_ALREADY_SUBSCRIBED",
        ),
        (
            _rejected("E1313", "Authentication failed"),
            (None, "APPLINK_UNAVAILABLE"),
            "status=E1313 detail=Authentication failed classified=APPLINK_UNAVAILABLE",
        ),
        (
            ApplinkTransportError("otp_request", "Non-JSON response: <html>502</html>"),
            (None, None),
            "result=UNKNOWN error=ApplinkTransportError",
        ),
    ],
)
def test_otp_request_logs_carrier_outcome(caplog, outcome, expected, logged):
    client = _Client(outcome)
    with caplog.at_level(logging.INFO, logger="orderfit_mobile.services.pro_activation"):
        assert _send_otp(client, ADDRESS, uuid4()) == expected
    assert client.calls == 1
    assert logged in caplog.text
    assert "8801912345678" not in caplog.text
    assert REFERENCE not in caplog.text


def test_carrier_detail_digits_are_redacted(caplog):
    client = _Client(_rejected("E1603", "Retry for tel:8801912345678 ref 213561321321613"))
    with caplog.at_level(logging.INFO, logger="orderfit_mobile.services.pro_activation"):
        _send_otp(client, ADDRESS, uuid4())
    assert "status=E1603" in caplog.text
    assert "8801912345678" not in caplog.text
    assert REFERENCE not in caplog.text


def test_otp_wire_log_records_status_and_shape_without_secrets(mock_applink_wire, caplog):
    client, settings = mock_applink_wire
    with caplog.at_level(logging.INFO, logger="orderfit_mobile.applink.client"):
        with pytest.raises(ApplinkPlatformError):
            client.otp_request(OtpRequest(subscriberId="8801912345678"))
    line = next(r.getMessage() for r in caplog.records if "applink_wire" in r.getMessage())
    assert "service=otp_request http_status=200" in line
    assert '"statusCode": "E1603"' in line
    assert '"password": "<redacted>"' in line
    assert '"subscriberId": "tel:<digits 13 chars>"' in line
    assert '"referenceNo": "<15 chars>"' in line
    assert "8801912345678" not in caplog.text
    assert REFERENCE not in caplog.text
    assert settings.password.get_secret_value() not in caplog.text


class _Reply:
    status = 200

    def __init__(self, body: bytes):
        self.body = body

    def read(self):
        return self.body

    def getcode(self):
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Opener:
    def open(self, req, timeout=None):
        return _Reply(
            json.dumps(
                {
                    "version": "1.0",
                    "statusCode": "E1603",
                    "statusDetail": "Temporary system error",
                    "referenceNo": REFERENCE,
                }
            ).encode()
        )


@pytest.fixture
def mock_applink_wire():
    settings = ApplinkSettings(
        app_id="APP_019222",
        password="wire-test-secret-value",
        otp_request_url="https://api.applink.com.bd/otp/request",
    )
    return ApplinkClient(settings, opener=_Opener()), settings


def test_otp_verify_wire_log_hides_pin_and_shapes_subscriber():
    from orderfit_mobile.applink.client import _wire_text

    line = _wire_text(
        json.dumps({"applicationId": "APP_019222", "referenceNo": REFERENCE, "otp": "123456"})
    )
    assert "123456" not in line and REFERENCE not in line
    assert '"otp": "<redacted>"' in line
    reply = _wire_text(
        json.dumps(
            {
                "statusCode": "S1000",
                "subscriptionStatus": "REGISTERED",
                "subscriberId": "tel:Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MA",
            }
        )
    )
    assert '"subscriberId": "tel:<opaque 30 chars>"' in reply
    assert '"subscriptionStatus": "REGISTERED"' in reply


def test_charging_info_wire_log_shapes_subscriber_ids():
    from orderfit_mobile.applink.client import _wire_text

    opaque = "tel:Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MA"
    request = _wire_text(json.dumps({"subscriberIds": [opaque, "tel:8801912345678"]}))
    assert opaque not in request and "8801912345678" not in request
    assert '"subscriberIds": ["tel:<opaque 30 chars>", "tel:<digits 13 chars>"]' in request
    reply = _wire_text(
        json.dumps(
            {
                "statusCode": "S1000",
                "destinationResponses": [
                    {
                        "subscriberId": opaque,
                        "statusCode": "S1000",
                        "subscriptionStatus": "REGISTERED",
                    }
                ],
            }
        )
    )
    assert opaque not in reply
    assert '"subscriptionStatus": "REGISTERED"' in reply
