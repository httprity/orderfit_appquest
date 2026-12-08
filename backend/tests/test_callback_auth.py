"""Callback token and forward-confirmed reverse DNS. No network lookups."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_applink import ACK_BODY, CALLBACK_SMS_MO_TOKEN, SMS_MO_CALLBACK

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
