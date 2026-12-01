"""Operator-only, read-only connectivity check for the Applink carrier."""

import argparse
import re

from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkService, ApplinkSettings
from orderfit_mobile.applink.status import (
    SUCCESS,
    ApplinkPlatformError,
    ApplinkTimeoutError,
    ApplinkTransportError,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-app-id", required=True)
    args = parser.parse_args()
    try:
        settings = ApplinkSettings()
        service = ApplinkService.SUBSCRIPTION_QUERY_BASE
        if not settings.is_enabled(service):
            print("FAIL: configure application ID, password, and query-base URL")
            return 1
        if settings.app_id != args.expected_app_id:
            print("FAIL: configured application ID differs from the expected application")
            return 1
        if settings.url_for(service) != "https://api.applink.com.bd/subscription/query-base":
            print("FAIL: query-base URL must be the Applink HTTPS endpoint")
            return 1
        ApplinkClient(settings).base_size()
    except ApplinkPlatformError as exc:
        code = exc.status_code
        if not re.fullmatch(r"[A-Z][0-9]{4}", code):
            code = "UNKNOWN"
        print(f"FAIL: Applink status {code}")
        return 1
    except (ApplinkTimeoutError, ApplinkTransportError, OSError, ValueError) as exc:
        print(f"FAIL: {type(exc).__name__}")
        return 1
    print(f"PASS: Applink status {SUCCESS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
