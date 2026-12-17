"""Run the real mobile API with an in-memory mailbox for local browser tests."""

import os
from collections import deque
from ipaddress import ip_address
from threading import Lock
from urllib.parse import urlsplit

import uvicorn
from fastapi import HTTPException, Request, Response
from pydantic import SecretStr
from sqlalchemy.engine import make_url

from orderfit_mobile.api.main import create_app
from orderfit_mobile.applink.config import ApplinkService, ApplinkSettings
from orderfit_mobile.config import Settings
from orderfit_mobile.services.account_mail import AccountEmail, AccountMailSettings, MailFailure

LOOPBACK = {"127.0.0.1", "::1"}


def main() -> None:
    if os.environ.get("ORDERFIT_E2E_MAIL") != "1":
        raise SystemExit("Set ORDERFIT_E2E_MAIL=1 for the disposable browser API.")
    settings = Settings(
        web_session_csrf_key=SecretStr(os.urandom(32).hex()),
        web_session_secure=False,
    )
    database = make_url(settings.database_url.get_secret_value()) if settings.database_url else None
    if settings.on_render or database is None or database.host not in LOOPBACK:
        raise SystemExit("Browser tests require a loopback PostgreSQL database.")
    applink = ApplinkSettings()
    for service in ApplinkService:
        url = applink.url_for(service)
        if url and urlsplit(url).hostname not in LOOPBACK:
            raise SystemExit("Browser tests may only use loopback Applink endpoints.")

    web_origin = os.environ.get("ORDERFIT_E2E_WEB_ORIGIN", "http://127.0.0.1:4173")
    if urlsplit(web_origin).hostname not in LOOPBACK:
        raise SystemExit("Browser tests require a loopback web origin.")
    mail = AccountMailSettings(
        enabled=True,
        origin=web_origin,
        sender="OrderFit <synthetic@example.test>",
        resend_api_key=SecretStr("synthetic-unused"),
        token_key=SecretStr(os.urandom(32).hex()),
    )
    messages: deque[AccountEmail] = deque(maxlen=500)
    lock = Lock()

    def capture(message: AccountEmail) -> None:
        if not message.recipient.endswith("@example.test"):
            raise MailFailure(retryable=False)
        with lock:
            if not any(existing.id == message.id for existing in messages):
                messages.append(message)

    app = create_app(settings, applink, mail, capture)

    @app.get("/__e2e/mailbox", include_in_schema=False)
    def mailbox(request: Request, response: Response, recipient: str) -> list[dict[str, str]]:
        if (
            request.client is None
            or not ip_address(request.client.host).is_loopback
            or not recipient.endswith("@example.test")
        ):
            raise HTTPException(status_code=404)
        response.headers["Cache-Control"] = "no-store"
        with lock:
            return [
                {"subject": message.subject, "content": message.content}
                for message in messages
                if message.recipient == recipient
            ]

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=int(os.environ.get("ORDERFIT_MOBILE_API_PORT", "8001")),
        proxy_headers=False,
        access_log=False,
    )


if __name__ == "__main__":
    main()
