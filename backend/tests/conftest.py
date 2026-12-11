"""Shared fixtures. Callback DNS is mocked for every test."""

from __future__ import annotations

import pytest


class _LoopbackApplinkDns:
    """Confirms only the local test peers. Never performs a network lookup."""

    _PEERS = frozenset({"127.0.0.1", "testclient", "::1"})

    def reverse(self, ip: str) -> str:
        if ip not in self._PEERS:
            raise OSError("untrusted")
        return "cb.applink.com.bd"

    def forward(self, hostname: str) -> set[str]:
        if hostname == "cb.applink.com.bd":
            return set(self._PEERS)
        return set()


@pytest.fixture(autouse=True)
def mock_applink_callback_dns(monkeypatch):
    from orderfit_mobile.applink import callback_auth

    callback_auth.clear_dns_cache()
    monkeypatch.setattr(callback_auth, "SystemDns", _LoopbackApplinkDns)
    yield
    callback_auth.clear_dns_cache()
