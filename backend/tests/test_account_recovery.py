from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import text
from test_mobile_postgres import database as database
from test_mobile_postgres import requires_postgres

from orderfit_mobile.api.main import create_app
from orderfit_mobile.config import Settings
from orderfit_mobile.services import identity
from orderfit_mobile.services.account_mail import (
    AccountMailSettings,
    MailFailure,
    dispatch_account_mail,
)
from orderfit_mobile.services.identity import token_digest

AUTH = "/api/v1/auth"
OLD_PASSWORD = "known password for mobile"
NEW_PASSWORD = "new password longer than fifteen"


@pytest.fixture
def mail_config():
    return AccountMailSettings(
        enabled=True,
        origin="https://app.example.test",
        sender="orderfit@example.test",
        resend_api_key=SecretStr("fake-api-token"),
        token_key=SecretStr("local-test-only-" * 4),
    )


def write(client, path, body, *, bearer=None, command=None):
    headers = {"Idempotency-Key": str(command or uuid4())}
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    return client.post(AUTH + path, json=body, headers=headers)


def signup(client, email):
    response = write(
        client,
        "/mobile/signup",
        {
            "email": email,
            "password": OLD_PASSWORD,
            "business_name": "Synthetic Recovery Shop",
        },
    )
    assert response.status_code == 201
    return response.json()["user_id"]


def signin(client, email, password=OLD_PASSWORD):
    return write(client, "/mobile/signin", {"email": email, "password": password})


def token(message):
    return message.content.split("#token=")[1]


def new_password_body(raw):
    return {"token": raw, "password": NEW_PASSWORD, "password_confirmation": NEW_PASSWORD}


def test_disabled_config_and_invalid_inputs_do_not_echo_password_or_token(monkeypatch):
    monkeypatch.delenv("ORDERFIT_MOBILE_ACCOUNT_MAIL_ENABLED", raising=False)
    app = create_app()
    with TestClient(app) as client:
        app.state.engine = object()  # disabled recovery exits before any database work
        response = write(client, "/password-reset/request", {"email": "unknown@example.test"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "ACCOUNT_EMAIL_UNAVAILABLE"
        raw = "raw-synthetic-value".ljust(43, "_")
        response = write(
            client,
            "/password-reset/confirm",
            {
                "token": raw,
                "password": "private",
                "password_confirmation": "different",
            },
        )
        assert response.status_code == 422
        assert "private" not in response.text and raw not in response.text


def test_account_mail_requires_a_configured_origin_and_stable_key():
    with pytest.raises(ValidationError, match="trusted HTTPS"):
        AccountMailSettings(enabled=True, origin="http://example.test")
    with pytest.raises(ValidationError, match="stable secret"):
        AccountMailSettings(
            enabled=True,
            origin="https://app.example.test",
            sender="local@example.test",
            resend_api_key=SecretStr("synthetic"),
        )


@requires_postgres
def test_verified_email_and_reset_use_digest_only_and_revoke_all_sessions(
    database, mail_config, monkeypatch
):
    owner = f"owner-{uuid4().hex}@example.test"
    other = f"other-{uuid4().hex}@example.test"
    admin, runtime_url = database
    app = create_app(
        Settings(database_url=runtime_url), account_mail_settings=AccountMailSettings()
    )
    messages = []
    with TestClient(app) as client:
        app.state.account_mail_settings = mail_config
        engine = app.state.engine
        owner_id = signup(client, owner)
        signup(client, other)
        owner_session = signin(client, owner).json()["token"]
        second_session = signin(client, owner).json()["token"]
        other_session = signin(client, other).json()["token"]
        unverified = write(client, "/password-reset/request", {"email": owner})
        unknown = write(client, "/password-reset/request", {"email": "missing@example.test"})
        assert unverified.status_code == unknown.status_code == 202
        assert unverified.json() == unknown.json() == {"status": "accepted"}
        assert unverified.headers["Cache-Control"] == "no-store"
        assert dispatch_account_mail(engine, mail_config, messages.append)
        assert dispatch_account_mail(engine, mail_config, messages.append)
        assert not messages

        request = {"password": OLD_PASSWORD, "lang": "bn"}
        assert (
            write(
                client,
                "/email-verification/request",
                request,
                bearer=owner_session,
            ).status_code
            == 202
        )
        assert dispatch_account_mail(engine, mail_config, messages.append)
        assert messages[-1].subject == "OrderFit ইমেইল যাচাই করুন"
        verify_token = token(messages[-1])
        assert messages[-1].content.endswith(f"/auth/verify-email#token={verify_token}")
        first = write(
            client,
            "/email-verification/confirm",
            {"token": verify_token},
            bearer=other_session,
        )
        assert first.status_code == 400
        command = uuid4()
        for _ in range(2):
            confirmation = write(
                client,
                "/email-verification/confirm",
                {"token": verify_token},
                bearer=owner_session,
                command=command,
            )
            assert confirmation.status_code == 204
        assert client.get(
            AUTH + "/email-verification",
            headers={"Authorization": f"Bearer {owner_session}"},
        ).json() == {"verified": True}
        with admin.begin() as db:
            db.execute(
                text("""
                UPDATE mobile.account_mail SET created_at = created_at - interval '2 minutes'
                WHERE recipient = :owner AND kind = 'reset'
            """),
                {"owner": owner},
            )

        command = uuid4()
        for _ in range(2):
            assert (
                write(
                    client,
                    "/password-reset/request",
                    {"email": owner.upper()},
                    command=command,
                ).status_code
                == 202
            )
        assert dispatch_account_mail(engine, mail_config, messages.append)
        assert not dispatch_account_mail(engine, mail_config, messages.append)
        reset_token = token(messages[-1])
        assert messages[-1].content.endswith(f"/auth/reset-password#token={reset_token}")
        with admin.connect() as db:
            assert db.scalar(
                text("SELECT token_digest FROM mobile.account_mail WHERE id = :job"),
                {"job": messages[-1].id},
            ) == token_digest(reset_token)
            assert reset_token not in db.scalar(
                text("SELECT row_to_json(m)::text FROM mobile.account_mail m WHERE id = :job"),
                {"job": messages[-1].id},
            )

        barrier = Barrier(2)
        commands = [uuid4(), uuid4()]
        checked_old_password = Event()
        continue_signin = Event()

        def reset(command):
            barrier.wait(timeout=5)
            return write(
                client,
                "/password-reset/confirm",
                new_password_body(reset_token),
                command=command,
            ).status_code

        original_lock = identity.lock_account_credentials

        def delayed_signin_lock(db, user_id):
            checked_old_password.set()
            assert continue_signin.wait(timeout=10)
            original_lock(db, user_id)

        with monkeypatch.context() as patch, ThreadPoolExecutor(3) as workers:
            patch.setattr(identity, "lock_account_credentials", delayed_signin_lock)
            stale_signin = workers.submit(signin, client, owner)
            try:
                assert checked_old_password.wait(timeout=5)
                outcomes = list(workers.map(reset, commands))
            finally:
                continue_signin.set()
            assert stale_signin.result().status_code == 401
        assert sorted(outcomes) == [204, 400]
        winning_key = commands[outcomes.index(204)]
        assert (
            write(
                client,
                "/password-reset/confirm",
                new_password_body(reset_token),
                command=winning_key,
            ).status_code
            == 204
        )
        for previous in (owner_session, second_session):
            response = client.get(AUTH + "/me", headers={"Authorization": f"Bearer {previous}"})
            assert response.status_code == 401
        unrelated = client.get(AUTH + "/me", headers={"Authorization": f"Bearer {other_session}"})
        assert unrelated.status_code == 200
        assert signin(client, owner).status_code == 401
        assert signin(client, owner, NEW_PASSWORD).status_code == 200
        assert dispatch_account_mail(engine, mail_config, messages.append)
        assert messages[-1].subject == "Your OrderFit password changed"
        assert "#token=" not in messages[-1].content
        assert not dispatch_account_mail(engine, mail_config, messages.append)
        with admin.connect() as db:
            assert (
                db.scalar(
                    text("""
                SELECT count(*) FROM mobile.account_mail
                WHERE user_id = :user AND kind = 'password_changed'
            """),
                    {"user": owner_id},
                )
                == 1
            )


@requires_postgres
def test_outbox_retries_same_link_and_expired_token_cannot_change_password(database, mail_config):
    owner = f"expired-{uuid4().hex}@example.test"
    admin, runtime_url = database
    app = create_app(
        Settings(database_url=runtime_url), account_mail_settings=AccountMailSettings()
    )
    attempts = []
    with TestClient(app) as client:
        app.state.account_mail_settings = mail_config
        engine = app.state.engine
        owner_id = signup(client, owner)
        with admin.begin() as db:
            db.execute(
                text("""
                UPDATE mobile.app_user SET email_verified_at = now() WHERE id = :id
            """),
                {"id": owner_id},
            )
        assert write(client, "/password-reset/request", {"email": owner}).status_code == 202

        def transient(message):
            attempts.append(message)
            raise MailFailure(retryable=True)

        assert dispatch_account_mail(engine, mail_config, transient)
        assert not dispatch_account_mail(engine, mail_config, transient)
        with admin.begin() as db:
            db.execute(
                text("""
                UPDATE mobile.account_mail SET next_attempt_at = clock_timestamp()
                WHERE id = :id
            """),
                {"id": attempts[0].id},
            )
        assert dispatch_account_mail(engine, mail_config, attempts.append)
        assert attempts[0] == attempts[1]
        with admin.begin() as db:
            db.execute(
                text("""
                UPDATE mobile.account_mail SET created_at = now() - interval '31 minutes',
                    expires_at = now() - interval '1 minute' WHERE id = :id
            """),
                {"id": attempts[0].id},
            )
        response = write(client, "/password-reset/confirm", new_password_body(token(attempts[1])))
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "RECOVERY_LINK_INVALID"
        assert signin(client, owner).status_code == 200
