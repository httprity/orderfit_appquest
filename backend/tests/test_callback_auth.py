"""Callback token and forward-confirmed reverse DNS. No network lookups."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_applink import (
    ACK_BODY,
    CALLBACK_DELIVERY_TOKEN,
    CALLBACK_SMS_MO_TOKEN,
    CALLBACK_SUBSCRIPTION_TOKEN,
    DELIVERY_CALLBACK,
    SMS_MO_CALLBACK,
    SUBSCRIPTION_CALLBACK,
)

from orderfit_mobile.api.main import create_app
from orderfit_mobile.applink import callback_auth
from orderfit_mobile.applink.callback_auth import hostname_is_applink, tokens_match
from orderfit_mobile.applink.config import ApplinkSettings


class _ScriptedDns:
    def __init__(self, reverse_name: str, addresses: set[str]) -> None:
        self.reverse_name = reverse_name
        self.addresses = addresses
        self.calls = 0

    def reverse(self, ip: str) -> str:
        del ip
        self.calls += 1
        return self.reverse_name

    def forward(self, hostname: str) -> set[str]:
        del hostname
        return set(self.addresses)


def test_hostname_accepts_only_real_applink_names():
    assert hostname_is_applink("applink.com.bd")
    assert hostname_is_applink("cb.applink.com.bd")
    assert hostname_is_applink("CB.AppLink.com.bd.")
    rejected = [
        "",
        ".",
        "applink.com.bd.evil.com",
        "evilapplink.com.bd",
        "notapplink.com.bd",
        "applink.com.bd.evil.com.",
        ".applink.com.bd",
        "applink.com.bd.",
        "ev.il.applink.com.bd.attacker.com",
        "applink.com",
        "com.bd",
        "127.0.0.1",
        "cb..applink.com.bd",
    ]
    # A trailing dot on the exact domain is stripped before the check.
    assert hostname_is_applink("applink.com.bd.")
    assert [name for name in rejected if hostname_is_applink(name)] == [
        "applink.com.bd.",
    ]


def test_tokens_compare_full_digests():
    token = "ab" * 32
    assert tokens_match(token, token)
    assert not tokens_match(token, "cd" * 32)
    assert not tokens_match(token, token[:-1])
    assert not tokens_match("", token)
    assert not tokens_match(token, "")


def test_suffix_and_forward_mismatch_fail_closed(caplog):
    callback_auth.clear_dns_cache()
    settings = ApplinkSettings(
        app_id="APP_019222",
        password=SecretStr("hidden-password"),
        allowed_source_ips=["127.0.0.1"],
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
    )
    app = create_app(applink_settings=settings)
    app.state.applink_dns = _ScriptedDns("evilapplink.com.bd", {"127.0.0.1"})
    client = TestClient(app, client=("127.0.0.1", 50000))
    body = {
        "applicationId": "APP_019222",
        "password": "hidden-password",
        "sourceAddress": "tel:8801912345678",
        "message": "STOP",
        "requestId": "req-suffix",
    }
    with caplog.at_level(logging.INFO):
        response = client.post(
            SMS_MO_CALLBACK,
            json=body,
            headers={"Host": "applink.com.bd", "Origin": "https://applink.com.bd"},
        )
    assert response.json() == ACK_BODY
    assert response.status_code == 200
    assert "reason=dns_rejected" in caplog.text
    assert "hidden-password" not in caplog.text
    assert CALLBACK_SMS_MO_TOKEN not in caplog.text

    callback_auth.clear_dns_cache()
    app.state.applink_dns = _ScriptedDns("cb.applink.com.bd", {"203.0.113.9"})
    spoofed = client.post(
        SMS_MO_CALLBACK,
        json=body,
        headers={"X-Forwarded-For": "203.0.113.9", "X-Real-IP": "203.0.113.9"},
    )
    assert spoofed.status_code == 200
    assert "reason=dns_rejected" in caplog.text


def test_dns_timeout_fails_closed(monkeypatch):
    callback_auth.clear_dns_cache()

    def slow(ip: str) -> str:
        del ip
        raise TimeoutError

    settings = ApplinkSettings(
        allowed_source_ips=["127.0.0.1"],
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
    )
    app = create_app(applink_settings=settings)
    app.state.applink_dns = _ScriptedDns("cb.applink.com.bd", set())
    monkeypatch.setattr(callback_auth, "_DNS_TIMEOUT_SECONDS", 0.01)
    app.state.applink_dns.reverse = slow
    client = TestClient(app, client=("127.0.0.1", 50000))
    assert client.post(SMS_MO_CALLBACK, json={"message": "STOP"}).status_code == 200


def test_missing_token_configuration_fails_closed(caplog):
    settings = ApplinkSettings(allowed_source_ips=["127.0.0.1"], callback_sms_mo_token="short")
    client = TestClient(create_app(applink_settings=settings), client=("127.0.0.1", 50000))
    with caplog.at_level(logging.WARNING):
        assert client.post(SMS_MO_CALLBACK, json={"message": "STOP"}).json() == ACK_BODY
    assert "reason=token_rejected" in caplog.text
    assert "short" not in caplog.text


@pytest.mark.parametrize(
    "name",
    ["applink.com.bd.evil.com", "evilapplink.com.bd", "notapplink.com.bd"],
)
def test_lookalike_domains_are_rejected(name):
    assert hostname_is_applink(name) is False


_BYPASS_PEER = "182.160.115.129"
_DIAG_CHALLENGE = "bridge e74c03"


def _dns_fail() -> _ScriptedDns:
    # Reverse resolves, but the forward A set does NOT include the peer, so
    # forward-confirmed reverse DNS fails. This mirrors AppLink's gateway state.
    return _ScriptedDns("applink.com.bd", {"203.0.113.9"})


def _diag_mo_body() -> dict:
    return {
        "applicationId": "APP_019222",
        "password": "hidden-password",
        "sourceAddress": "tel:8801974699334",
        "message": "orderfit bridge e74c03",
        "requestId": "req-diag-1",
    }


def test_mo_diagnostic_bypass_accepts_listed_peer_without_dns(caplog):
    callback_auth.clear_dns_cache()
    settings = ApplinkSettings(
        app_id="APP_019222",
        password=SecretStr("hidden-password"),
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
        mo_diagnostic_challenge=_DIAG_CHALLENGE,
    )
    app = create_app(applink_settings=settings)
    app.state.applink_dns = _dns_fail()
    client = TestClient(app, client=(_BYPASS_PEER, 50000))
    with caplog.at_level(logging.INFO):
        response = client.post(SMS_MO_CALLBACK, json=_diag_mo_body())
    # Auth passed; the request reached the handler. Storage may 503 in unit tests
    # because there is no engine, but auth itself must not have rejected.
    assert response.status_code in (200, 503)
    assert "reason=dns_rejected" not in caplog.text
    assert "reason=token_rejected" not in caplog.text
    assert CALLBACK_SMS_MO_TOKEN not in caplog.text
    assert "hidden-password" not in caplog.text


def test_gateway_without_ptr_only_authenticates_normal_mo(caplog):
    callback_auth.clear_dns_cache()
    settings = ApplinkSettings(
        app_id="APP_019222",
        password=SecretStr("hidden-password"),
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
        callback_subscription_token=CALLBACK_SUBSCRIPTION_TOKEN,
        callback_delivery_report_token=CALLBACK_DELIVERY_TOKEN,
    )
    app = create_app(applink_settings=settings)
    dns = _ScriptedDns("", set())
    app.state.applink_dns = dns
    client = TestClient(app, client=(_BYPASS_PEER, 50000))
    with caplog.at_level(logging.WARNING):
        client.post(SMS_MO_CALLBACK, json={})
        assert "reason=application_rejected" in caplog.text
        assert dns.calls == 0
        for route in (SUBSCRIPTION_CALLBACK, DELIVERY_CALLBACK):
            caplog.clear()
            client.post(route, json={})
            assert "reason=dns_rejected" in caplog.text
    assert dns.calls == 1


def test_mo_diagnostic_bypass_rejects_unlisted_peer(caplog):
    callback_auth.clear_dns_cache()
    settings = ApplinkSettings(
        app_id="APP_019222",
        password=SecretStr("hidden-password"),
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
        mo_diagnostic_challenge=_DIAG_CHALLENGE,
    )
    app = create_app(applink_settings=settings)
    app.state.applink_dns = _dns_fail()
    # 198.51.100.5 is neither in the bypass list nor in the DNS forward set.
    client = TestClient(app, client=("198.51.100.5", 50000))
    with caplog.at_level(logging.WARNING):
        response = client.post(SMS_MO_CALLBACK, json=_diag_mo_body())
    assert response.status_code == 200
    assert "reason=dns_rejected" in caplog.text


def test_mo_diagnostic_bypass_still_rejects_bad_token(caplog):
    callback_auth.clear_dns_cache()
    settings = ApplinkSettings(
        app_id="APP_019222",
        password=SecretStr("hidden-password"),
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
        mo_diagnostic_challenge=_DIAG_CHALLENGE,
    )
    app = create_app(applink_settings=settings)
    app.state.applink_dns = _dns_fail()
    client = TestClient(app, client=(_BYPASS_PEER, 50000))
    bad = "ff" * 32
    with caplog.at_level(logging.WARNING):
        response = client.post(
            f"/applink/callbacks/sms/mo/{bad}", json=_diag_mo_body()
        )
    assert response.status_code == 200
    assert "reason=token_rejected" in caplog.text


def test_mo_diagnostic_bypass_rejects_forwarded_header_spoof(caplog):
    callback_auth.clear_dns_cache()
    settings = ApplinkSettings(
        app_id="APP_019222",
        password=SecretStr("hidden-password"),
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
        mo_diagnostic_challenge=_DIAG_CHALLENGE,
    )
    app = create_app(applink_settings=settings)
    app.state.applink_dns = _dns_fail()
    # The real peer is NOT the bypass peer; headers must not change that.
    client = TestClient(app, client=("198.51.100.5", 50000))
    with caplog.at_level(logging.WARNING):
        response = client.post(
            SMS_MO_CALLBACK,
            json=_diag_mo_body(),
            headers={
                "X-Forwarded-For": _BYPASS_PEER,
                "X-Real-IP": _BYPASS_PEER,
                "Forwarded": f"for={_BYPASS_PEER}",
            },
        )
    assert response.status_code == 200
    assert "reason=dns_rejected" in caplog.text


def test_mo_diagnostic_bypass_does_not_apply_to_delivery_report(caplog):
    callback_auth.clear_dns_cache()
    settings = ApplinkSettings(
        app_id="APP_019222",
        password=SecretStr("hidden-password"),
        callback_sms_mo_token=CALLBACK_SMS_MO_TOKEN,
        callback_delivery_report_token=CALLBACK_DELIVERY_TOKEN,
        mo_diagnostic_challenge=_DIAG_CHALLENGE,
    )
    app = create_app(applink_settings=settings)
    app.state.applink_dns = _dns_fail()
    client = TestClient(app, client=(_BYPASS_PEER, 50000))
    with caplog.at_level(logging.WARNING):
        response = client.post(
            DELIVERY_CALLBACK,
            json={
                "applicationId": "APP_019222",
                "destinationAddress": "tel:8801974699334",
                "timeStamp": "2026-12-10T00:00:00Z",
                "requestId": "req-dlr-1",
                "deliveryStatus": "DELIVRD",
            },
        )
    assert response.status_code == 200
    assert "reason=dns_rejected" in caplog.text


@pytest.mark.parametrize(
    ("peer", "forwarded", "current", "reason"),
    [
        ("127.0.0.1", None, True, "application_rejected"),
        ("127.0.0.1", None, False, "token_rejected"),
        (_BYPASS_PEER, None, True, "dns_rejected"),
        (_BYPASS_PEER, None, False, "token_rejected"),
        ("192.0.2.7", _BYPASS_PEER, True, "dns_rejected"),
        ("192.0.2.7", "127.0.0.1", True, "dns_rejected"),
    ],
)
def test_dlr_current_token_only(peer, forwarded, current, reason, caplog):
    """No grace period. Every retired token stays invalid, even at a trusted peer."""
    settings = ApplinkSettings(
        app_id="APP_019222", callback_delivery_report_token=CALLBACK_DELIVERY_TOKEN
    )
    client = TestClient(create_app(applink_settings=settings), client=(peer, 50000))
    token = CALLBACK_DELIVERY_TOKEN if current else "ab" * 32
    path = DELIVERY_CALLBACK.replace(CALLBACK_DELIVERY_TOKEN, token)
    headers = {"X-Forwarded-For": forwarded, "X-Real-IP": forwarded} if forwarded else {}
    # Empty JSON stops a valid request at payload validation, before any storage.
    with caplog.at_level(logging.WARNING):
        response = client.post(path, headers=headers, json={})
    assert response.json() == ACK_BODY
    assert f"reason={reason}" in caplog.text
    assert token not in caplog.text
