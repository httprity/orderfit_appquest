"""Focused tests: masked opaque subscriberIds survive send and echo compare.

No Postgres, no network. Exercises the two pieces of behaviour the first live
send depended on and that previously had a latent corruption path:

- ``ApplinkClient.send_sms(..., preserve_addresses=True)`` passes the exact
  address through to the HTTP body without ``to_tel_address`` normalization.
- ``tel_addresses_equal`` matches an echoed address to the sent subscriber
  byte-for-byte (tolerant of a leading ``+``), so an opaque identifier such as
  ``tel:MTl...W5r`` round-trips correctly.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkSettings
from orderfit_mobile.applink.models import (
    SmsSendRequest,
    SmsSendResponse,
    tel_addresses_equal,
)

# A 100-character URL-safe-base64-shaped opaque subscriberId. Contains ``-``
# and ``_``, both of which would be mangled by ``to_tel_address``.
OPAQUE = (
    "tel:MTlmN3V-ZDQxN2E2Z3lsN3VpY3Vfa2x0OXBicW5sM1c5N3hhZmJtZGhyd"
    "V8xdGt3cDZmZHlobXZ4YndnaDNwcGZvLWJvZHo0ZGsyZnRfazlpYXgtMzF1W5r"
)


class _RecordingClient(ApplinkClient):
    def __init__(self, settings: ApplinkSettings) -> None:
        super().__init__(settings)
        self.posted: dict[str, Any] | None = None

    def _http_post(self, service: str, url: str, raw_body: bytes) -> dict[str, Any]:
        # Capture what would have been sent on the wire, don't actually call AppLink.
        self.posted = {"service": service, "url": url, "body": json.loads(raw_body)}
        return {
            "statusCode": "S1000",
            "statusDetail": "Request was successfully processed.",
            "requestId": "req-opaque-1",
            "destinationResponses": [
                {
                    "address": json.loads(raw_body)["destinationAddresses"][0],
                    "messageId": "msg-opaque-1",
                    "statusCode": "S1000",
                    "statusDetail": "Request was successfully processed.",
                }
            ],
        }


def _settings() -> ApplinkSettings:
    return ApplinkSettings(
        app_id="APP_019222",
        password="hidden-password",
        sms_send_url="https://api.applink.com.bd/sms/send",
    )


# ---- tel_addresses_equal ----


def test_opaque_identifier_is_byte_identical_match():
    assert tel_addresses_equal(OPAQUE, OPAQUE)


def test_opaque_identifier_mutation_breaks_match():
    mutated = OPAQUE.replace("-", "")
    assert mutated != OPAQUE
    assert not tel_addresses_equal(OPAQUE, mutated)


def test_plain_msisdn_tolerates_leading_plus_on_either_side():
    assert tel_addresses_equal("tel:8801974699334", "tel:+8801974699334")
    assert tel_addresses_equal("tel:+8801974699334", "tel:8801974699334")


def test_mismatched_msisdns_do_not_match():
    assert not tel_addresses_equal("tel:8801974699334", "tel:8809999999999")


def test_empty_values_do_not_match():
    assert not tel_addresses_equal("", "")
    assert not tel_addresses_equal(None, None)
    assert not tel_addresses_equal("tel:8801974699334", "")


def test_tel_case_insensitive_prefix():
    assert tel_addresses_equal("TEL:8801974699334", "tel:8801974699334")


# ---- client.send_sms preserve_addresses=True ----


def test_send_sms_preserve_addresses_keeps_opaque_identifier_verbatim():
    client = _RecordingClient(_settings())
    req = SmsSendRequest(
        message="probe",
        destinationAddresses=[OPAQUE],
        deliveryStatusRequest="1",
    )

    resp = client.send_sms(req, preserve_addresses=True)

    assert isinstance(resp, SmsSendResponse)
    assert client.posted is not None
    body = client.posted["body"]
    # The exact opaque address on the wire — no stripping, no normalization.
    assert body["destinationAddresses"] == [OPAQUE]
    assert body["message"] == "probe"
    assert body["deliveryStatusRequest"] == "1"
    # Echo comes back equal, so our new match helper confirms the accept.
    assert tel_addresses_equal(resp.destinationResponses[0].address, OPAQUE)


def test_send_sms_without_preserve_mangles_opaque_identifier():
    """Documents the pre-fix behaviour and why ``preserve_addresses=True``
    is required for masked subscriberIds. If this assertion ever flips, the
    opaque-safe path is working through to_tel_address as well."""
    client = _RecordingClient(_settings())
    req = SmsSendRequest(
        message="probe",
        destinationAddresses=[OPAQUE],
        deliveryStatusRequest="1",
    )
    client.send_sms(req)  # preserve_addresses defaults to False
    body = client.posted["body"]
    # ``-`` was removed by ``to_tel_address`` in the default path.
    assert body["destinationAddresses"] != [OPAQUE]
    assert "-" not in body["destinationAddresses"][0].split("tel:", 1)[1]


def test_broadcast_still_rejected_even_with_preserve():
    client = _RecordingClient(_settings())
    req = SmsSendRequest(
        message="probe",
        destinationAddresses=["tel:all"],
    )
    with pytest.raises(ValueError):
        client.send_sms(req, preserve_addresses=True)
