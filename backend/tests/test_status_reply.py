"""The SMS STATUS reply is checked with the restricted runtime login, which has no tenant scope."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from test_applink import _settings_for_prefix
from test_mobile_postgres import database as database
from test_mobile_postgres import provisioned as provisioned

from orderfit_mobile.applink.callbacks import _status_reply_allowed
from orderfit_mobile.applink.client import ApplinkClient

pytestmark = pytest.mark.skipif(
    os.environ.get("ORDERFIT_MOBILE_TEST_DOCKER") != "1",
    reason="Set ORDERFIT_MOBILE_TEST_DOCKER=1 for disposable PostgreSQL",
)


def test_status_reply_eligibility_is_visible_to_the_runtime_login(database, provisioned):
    admin, runtime_url = database
    _, data = provisioned
    subscriber = "tel:masked-status-subscriber"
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
            assert db.execute(
                text("SELECT count(*) FROM mobile.applink_subscription")
            ).scalar_one() == 0
    finally:
        runtime.dispose()
