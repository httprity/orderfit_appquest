"""The SMS STATUS reply is checked with the restricted runtime login, which has no tenant scope."""

import os
from unittest.mock import patch
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from test_applink import SMS_MO_CALLBACK, _settings_for_prefix
from test_mobile_postgres import database as database
from test_mobile_postgres import mobile_database_at_revision
from test_mobile_postgres import provisioned as provisioned
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from orderfit_mobile.api.main import create_app
from orderfit_mobile.applink.callbacks import _status_reply_allowed
from orderfit_mobile.applink.client import ApplinkClient

pytestmark = pytest.mark.skipif(
    os.environ.get("ORDERFIT_MOBILE_TEST_DOCKER") != "1",
    reason="Set ORDERFIT_MOBILE_TEST_DOCKER=1 for disposable PostgreSQL",
)


def test_status_reply_eligibility_is_visible_to_the_runtime_login(database, provisioned):
    admin, runtime_url = database
    _, data = provisioned
    subscriber = "tel:" + "Ab3z" * 25
    activation = uuid4()
    with admin.begin() as db:
        db.execute(
            text("""
                INSERT INTO mobile.applink_otp_attempt (
                    attempt_id, business_id, user_id, command_key, request_digest, subscriber_id,
                    msisdn_display, consent_text, expires_at
                ) VALUES (:id, :business, :owner, :id, ''::bytea, :subscriber,
                          'masked', 'Synthetic consent', now())
            """),
            {**data, "id": activation, "subscriber": subscriber},
        )
        db.execute(
            text("""
                INSERT INTO mobile.applink_subscription (
                    business_id, state, subscriber_id, activation_id, consented_by,
                    consented_at, confirmed_at
                ) VALUES (:business, 'REGISTERED', :subscriber, :id, :owner, now(), now())
            """),
            {**data, "id": activation, "subscriber": subscriber},
        )
    settings = _settings_for_prefix("https://api.applink.com.bd").model_copy(
        update={"sms_part_amount_bdt": "0.50"}
    )
    client = ApplinkClient(settings)
    runtime = create_engine(runtime_url, hide_parameters=True)
    try:
        # No mobile.business_id / mobile.user_id scope, as in a carrier callback.
        assert _status_reply_allowed(runtime, client, subscriber) is True
        assert _status_reply_allowed(runtime, client, "tel:masked-unknown") is False
        app = create_app(applink_settings=settings)
        app.state.engine = runtime
        proxy = "172.28.0.10"
        gateway = "182.160.115.129"
        api = TestClient(ProxyHeadersMiddleware(app, trusted_hosts=proxy), client=(proxy, 50000))
        body = {
            "applicationId": settings.app_id,
            "sourceAddress": subscriber,
            "message": "orderfit STATUS",
            "requestId": uuid4().hex,
        }
        with patch.object(ApplinkClient, "send_sms", autospec=True) as send:
            # A forged leftmost hop must not hide the actual untrusted client.
            api.post(
                SMS_MO_CALLBACK, json=body, headers={"X-Forwarded-For": gateway + ", 192.0.2.1"}
            )
            send.assert_not_called()
            for _ in range(2):
                response = api.post(
                    SMS_MO_CALLBACK, json=body, headers={"X-Forwarded-For": gateway}
                )
                assert response.status_code == 200
            send.assert_called_once()
            assert send.call_args.args[1].destinationAddresses == [subscriber]
            assert send.call_args.kwargs["preserve_addresses"] is True
        with admin.begin() as db:
            db.execute(
                text(
                    "UPDATE mobile.applink_subscription SET state = 'UNREGISTERED' "
                    "WHERE subscriber_id = :subscriber"
                ),
                {"subscriber": subscriber},
            )
        assert _status_reply_allowed(runtime, client, subscriber) is False
        with runtime.connect() as db:
            # The runtime login still cannot read subscriptions directly.
            assert (
                db.execute(text("SELECT count(*) FROM mobile.applink_subscription")).scalar_one()
                == 0
            )
    finally:
        runtime.dispose()


def test_status_migration_round_trip(monkeypatch):
    previous = "0042_merge_mobile_heads"
    target = "0043_mobile_status_reply"
    with mobile_database_at_revision(previous) as (admin, _):
        monkeypatch.setenv(
            "ORDERFIT_MOBILE_MIGRATION_URL", admin.url.render_as_string(hide_password=False)
        )
        config = Config("alembic.ini")
        for migrate, revision in (
            (command.upgrade, target),
            (command.downgrade, previous),
            (command.upgrade, target),
        ):
            migrate(config, revision)
            with admin.connect() as db:
                assert db.scalar(text("SELECT version_num FROM alembic_version")) == revision
                exists = db.scalar(
                    text("SELECT to_regprocedure('mobile.applink_status_reply_allowed(text)')")
                )
                assert (exists is not None) == (revision == target)
