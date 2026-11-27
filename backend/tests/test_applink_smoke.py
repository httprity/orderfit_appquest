import sys

import pytest

from orderfit_mobile.applink import smoke
from orderfit_mobile.applink.status import ApplinkPlatformError


@pytest.mark.parametrize(
    ("app_id", "url", "provider_code", "expected"),
    [
        ("APP_TEST", "https://api.applink.com.bd/subscription/query-base", "S1000", 0),
        ("APP_TEST", "https://api.applink.com.bd/subscription/query-base", "E1303", 1),
        ("APP_TEST", "https://api.applink.com.bd/subscription/query-base", "test-secret", 1),
        ("APP_OTHER", "https://api.applink.com.bd/subscription/query-base", None, 1),
        ("APP_TEST", "https://example.test/subscription/query-base", None, 1),
    ],
)
def test_smoke_reports_sanitized_status(
    monkeypatch, capsys, app_id, url, provider_code, expected
):
    monkeypatch.setenv("APPLINK_APP_ID", app_id)
    monkeypatch.setenv("APPLINK_PASSWORD", "test-secret")
    monkeypatch.setenv("APPLINK_SUBSCRIPTION_QUERY_BASE_URL", url)
    monkeypatch.setattr(sys, "argv", ["smoke", "--expected-app-id", "APP_TEST"])
    calls = []

    def base_size(_client):
        calls.append(True)
        if provider_code != "S1000":
            raise ApplinkPlatformError(
                status_code=provider_code,
                status_detail="test-secret",
                service="subscription_query_base",
                raw={},
            )

    monkeypatch.setattr(smoke.ApplinkClient, "base_size", base_size)
    assert smoke.main() == expected
    assert bool(calls) is (provider_code is not None)
    output = capsys.readouterr().out
    assert "test-secret" not in output
    if provider_code:
        assert ("UNKNOWN" if provider_code == "test-secret" else provider_code) in output
