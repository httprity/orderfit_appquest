"""Production schema on a disposable database: 0039, and not 0036.

The database is upgraded to 0039_mobile_unregistered_local by name. That
applies 0037, 0038, and 0039. It does not apply 0036_mobile_sms_command.
"""

from __future__ import annotations

import json
import os
import urllib.request
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_applink import (
    CALLBACK_SUBSCRIPTION_TOKEN,
    DELIVERY_CALLBACK,
    SUBSCRIPTION_CALLBACK,
    _settings_for_prefix,
)
from test_applink import mock_applink_server as mock_applink_server
from test_mobile_postgres import mobile_database_at_revision, signin
from test_subscription_verification import _patch, _possess

from orderfit_mobile.api.main import create_app
from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.config import Settings
from orderfit_mobile.services.identity import PASSWORDS
from orderfit_mobile.services.pro_cancellation import reconcile_cancellation

pytestmark = pytest.mark.skipif(
    os.environ.get("ORDERFIT_MOBILE_TEST_DOCKER") != "1",
    reason="Set ORDERFIT_MOBILE_TEST_DOCKER=1 for disposable PostgreSQL",
)

VERIFY = "/api/v1/applink/subscription/verify"
ALERT = "/api/v1/applink/alerts/sms"
COMMANDS = "/api/v1/applink/alerts/sms/commands"
NUMBER = "01912345678"
ADDRESS = "tel:8801912345678"
ONLY_0039 = "0039_mobile_unregistered_local"


def _services(base: str) -> list[str]:
    with urllib.request.urlopen(f"{base}/__report", timeout=2) as response:
        records = json.load(response)
    return [entry.get("service", "") for entry in records]


def _state(admin, business: object) -> tuple[str, str | None]:
    with admin.connect() as db:
        row = (
            db.execute(
                text("""
                SELECT state, cancel_sms_address
                  FROM mobile.applink_subscription WHERE business_id = :b
            """),
                {"b": business},
            )
            .mappings()
            .one()
        )
    return row["state"], row["cancel_sms_address"]


def test_unregistered_revokes_locally_without_a_second_cancel(mock_applink_server, monkeypatch):
    responses = {
        "top": "S1000",
        "entry": "S1000",
        "state": "REGISTERED",
        "subscriber": ADDRESS,
        "amount": "2.00 BDT",
    }
    _patch(monkeypatch, responses)
    with mobile_database_at_revision(ONLY_0039) as (admin, runtime_url):
        owner = uuid4()
        business = uuid4()
        password = "synthetic-test-password"
        email = f"{owner.hex}@example.com"
        with admin.begin() as db:
            version_sql = text("SELECT version_num FROM public.alembic_version")
            versions = db.execute(version_sql).scalars().all()
            assert versions == [ONLY_0039]
            sms_command = text("SELECT to_regclass('mobile.applink_sms_command')")
            sms_attempt = text("SELECT to_regclass('mobile.applink_sms_attempt')")
            assert db.execute(sms_command).scalar_one() is None
            assert db.execute(sms_attempt).scalar_one() is None
            assert (
                db.execute(
                    text("SELECT to_regprocedure('mobile.applink_note_unregistered(text)')")
                ).scalar_one()
                is None
            )
            present = db.execute(
                text("SELECT to_regprocedure('mobile.applink_note_unregistered(text,text)')")
            ).scalar_one()
            assert present is not None
            db.execute(
                text("""
                INSERT INTO mobile.app_user (id, email, password_hash)
                VALUES (:owner, :email, :password)
                """),
                {"owner": owner, "email": email, "password": PASSWORDS.hash(password)},
            )
            db.execute(
                text("""
                INSERT INTO mobile.business (
                    id, name, records_complete_through,
                    records_coverage_recorded_by, records_coverage_recorded_at
                ) VALUES (:business, 'Only 0039', DATE '2099-12-31', :owner, now())
                """),
                {"business": business, "owner": owner},
            )
            db.execute(
                text("INSERT INTO mobile.membership VALUES (:owner, :business, 'owner')"),
                {"owner": owner, "business": business},
            )
        data = {"email": email, "password": password, "owner": owner, "business": business}
        carrier = _settings_for_prefix(mock_applink_server).model_copy(
            update={"subscription_amount_bdt": "TBD", "allowed_source_ips": []}
        )
        before = _services(mock_applink_server)
        with TestClient(create_app(Settings(database_url=runtime_url), carrier)) as client:
            session = signin(client, data)
            headers = {**session, "X-Business-Id": str(business), "Idempotency-Key": str(uuid4())}
            sms = client.post(ALERT, headers=headers, json={"message": "Reserve check"})
            assert sms.status_code == 409
            assert sms.json()["error"]["code"] == "APPLINK_UNAVAILABLE"
            listed = client.get(COMMANDS, headers=session | {"X-Business-Id": str(business)})
            assert listed.status_code == 409
            assert listed.json()["error"]["code"] == "APPLINK_UNAVAILABLE"
            with admin.begin() as db:
                _possess(db, business, owner)
            linked = client.post(
                VERIFY,
                headers={
                    **session,
                    "X-Business-Id": str(business),
                    "Idempotency-Key": str(uuid4()),
                },
                json={"msisdn": NUMBER},
            )
            assert linked.status_code == 200, linked.text
            assert linked.json()["plan"]["amount_bdt"] == "1.39"
            assert linked.json()["plan"]["amount_bdt"] != "2.00"
            assert linked.json()["plan"]["frequency"] == "daily"
            notice = {
                "applicationId": "APP_019222",
                "password": carrier.password.get_secret_value(),
                "subscriberId": ADDRESS,
                "status": "REGISTERED",
                "timeStamp": "20261208140000",
            }
            assert client.post(SUBSCRIPTION_CALLBACK, json=notice).status_code == 200
            stale = {**notice, "status": "UNREGISTERED", "timeStamp": "20261208130000"}
            assert client.post(SUBSCRIPTION_CALLBACK, json=stale).status_code == 200
            assert _state(admin, business)[0] == "REGISTERED"
            current = {**notice, "status": "UNREGISTERED", "timeStamp": "20261208150000"}
            assert client.post(SUBSCRIPTION_CALLBACK, json=current).status_code == 200
            assert client.post(SUBSCRIPTION_CALLBACK, json=current).status_code == 200
            state, sms_address = _state(admin, business)
            assert state == "UNREGISTERED"
            assert sms_address is None
            later = {**notice, "timeStamp": "20261208160000"}
            assert client.post(SUBSCRIPTION_CALLBACK, json=later).status_code == 200
            assert _state(admin, business)[0] == "UNREGISTERED"
            stranger = {
                **current,
                "subscriberId": "tel:8801999999999",
                "timeStamp": "20261208170000",
            }
            assert client.post(SUBSCRIPTION_CALLBACK, json=stranger).status_code == 200
            with admin.connect() as db:
                count_sql = text("SELECT count(*) FROM mobile.applink_subscription")
                count = db.execute(count_sql).scalar_one()
            assert count == 1
            report = {"requestId": f"dlr-{uuid4().hex}", "deliveryStatus": "E1951"}
            assert client.post(DELIVERY_CALLBACK, json=report).status_code == 200
            delivered = text(
                "SELECT count(*) FROM mobile.applink_sms_log WHERE delivery_status = 'DELIVERED'"
            )
            with admin.connect() as db:
                stored = db.execute(delivered).scalar_one()
            assert stored == 0
            assert CALLBACK_SUBSCRIPTION_TOKEN not in linked.text
        reconcile_cancellation(admin, ApplinkClient(carrier))
        added = _services(mock_applink_server)[len(before) :]
        assert "subscription-send" not in added
        assert "sms-send" not in added
        assert "otp-request" not in added
        assert "caas-debit" not in added
