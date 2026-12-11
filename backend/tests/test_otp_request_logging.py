"""The single carrier OTP request records its sanitized outcome without changing classification."""

from __future__ import annotations

import logging
from uuid import uuid4

import pytest

from orderfit_mobile.applink.models import OtpRequestResponse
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
