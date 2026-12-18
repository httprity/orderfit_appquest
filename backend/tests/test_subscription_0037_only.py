"""Runtime when only 0037_mobile_subscription_check is applied.

The disposable database is upgraded to that revision by name. It is never
upgraded to ``head`` or ``heads``, so migration 0036 stays absent.
"""

from __future__ import annotations

import json
import urllib.request
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from test_applink import _settings_for_prefix
from test_applink import mock_applink_server as mock_applink_server
from test_mobile_postgres import mobile_database_at_revision, requires_postgres, signin
from test_subscription_verification import _patch, _possess

from orderfit_mobile.api.main import create_app
from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.config import Settings
from orderfit_mobile.services.identity import PASSWORDS
from orderfit_mobile.services.pro_reconciliation import reconcile_subscriptions

pytestmark = requires_postgres

VERIFY = "/api/v1/applink/subscription/verify"
OTP = "/api/v1/applink/subscription/otp"
ALERT = "/api/v1/applink/alerts/sms"
COMMANDS = "/api/v1/applink/alerts/sms/commands"
NUMBER = "01912345678"
ADDRESS = "tel:8801912345678"
ONLY_0037 = "0037_mobile_subscription_check"


def _services(base: str) -> list[str]:
    with urllib.request.urlopen(f"{base}/__report", timeout=2) as response:
        records = json.load(response)
    return [entry.get("service", "") for entry in records]


def test_only_0037_links_daily_price_and_hides_sms(mock_applink_server, monkeypatch):
    responses = {
        "top": "S1000",
        "entry": "S1000",
        "state": "REGISTERED",
        "subscriber": ADDRESS,
        "amount": "2.00 BDT",
    }
    _patch(monkeypatch, responses)
    with mobile_database_at_revision(ONLY_0037) as (admin, runtime_url):
        owner = uuid4()
        business = uuid4()
        password = "synthetic-test-password"
        email = f"{owner.hex}@example.com"
        with admin.begin() as db:
            versions = (
                db.execute(text("SELECT version_num FROM public.alembic_version")).scalars().all()
            )
            assert versions == [ONLY_0037]
            assert (
                db.execute(text("SELECT to_regclass('mobile.applink_sms_command')")).scalar_one()
                is None
            )
            assert (
                db.execute(text("SELECT to_regclass('mobile.applink_sms_attempt')")).scalar_one()
                is None
            )
            assert (
                db.execute(
                    text("SELECT to_regprocedure('mobile.applink_claim_sms_attempt(uuid,uuid)')")
                ).scalar_one()
                is None
            )
            assert db.execute(
                text("SELECT to_regclass('mobile.applink_subscription_check')")
            ).scalar_one()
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
                ) VALUES (:business, 'Only 0037', DATE '2099-12-31', :owner, now())
                """),
                {"business": business, "owner": owner},
            )
            db.execute(
                text("INSERT INTO mobile.membership VALUES (:owner, :business, 'owner')"),
                {"owner": owner, "business": business},
            )
        data = {"email": email, "password": password, "owner": owner, "business": business}
        carrier = _settings_for_prefix(mock_applink_server).model_copy(
            update={"subscription_amount_bdt": "TBD", "subscription_frequency": "monthly"}
        )
        before = _services(mock_applink_server)
        with TestClient(create_app(Settings(database_url=runtime_url), carrier)) as client:
            session = signin(client, data)
            headers = {**session, "X-Business-Id": str(business), "Idempotency-Key": str(uuid4())}
            sms = client.post(ALERT, headers=headers, json={"message": "Reserve check"})
            assert sms.status_code == 409
            assert sms.json()["error"]["code"] == "APPLINK_UNAVAILABLE"
            assert "applink_sms" not in sms.text
            listed = client.get(COMMANDS, headers=session | {"X-Business-Id": str(business)})
            assert listed.status_code == 409
            assert listed.json()["error"]["code"] == "APPLINK_UNAVAILABLE"

            unproven = client.post(
                VERIFY,
                headers={
                    **session,
                    "X-Business-Id": str(business),
                    "Idempotency-Key": str(uuid4()),
                },
                json={"msisdn": NUMBER},
            )
            assert unproven.status_code == 409
            assert unproven.json()["error"]["code"] == "APPLINK_POSSESSION_REQUIRED"
            with admin.connect() as db:
                assert (
                    db.execute(
                        text(
                            "SELECT count(*) FROM mobile.applink_subscription "
                            "WHERE business_id = :b"
                        ),
                        {"b": business},
                    ).scalar_one()
                    == 0
                )

            with admin.begin() as db:
                _possess(db, business, owner)
            other = client.post(
                VERIFY,
                headers={
                    **session,
                    "X-Business-Id": str(business),
                    "Idempotency-Key": str(uuid4()),
                },
                json={"msisdn": NUMBER},
            )
            assert other.status_code == 200, other.text
            assert other.json()["plan"] == {
                "name": "OrderFit Pro",
                "amount_bdt": "1.39",
                "frequency": "daily",
            }
            assert other.json()["plan"]["amount_bdt"] != "2.00"
            with admin.begin() as db:
                db.execute(
                    text("DELETE FROM mobile.applink_subscription WHERE business_id = :b"),
                    {"b": business},
                )
            responses["amount"] = "1.39 BDT"
            key = str(uuid4())
            linked = client.post(
                VERIFY,
                headers={**session, "X-Business-Id": str(business), "Idempotency-Key": key},
                json={"msisdn": NUMBER},
            )
            assert linked.status_code == 200, linked.text
            body = linked.json()
            assert body["state"] == "REGISTERED"
            assert body["plan"] == {
                "name": "OrderFit Pro",
                "amount_bdt": "1.39",
                "frequency": "daily",
            }
            assert NUMBER not in linked.text
            assert "••••" in body["msisdn_display"]
            before_replay = _services(mock_applink_server).count("subscription-charging-info")
            replay = client.post(
                VERIFY,
                headers={**session, "X-Business-Id": str(business), "Idempotency-Key": key},
                json={"msisdn": NUMBER},
            )
            assert replay.status_code == 200
            assert replay.json() == body
            assert (
                _services(mock_applink_server).count("subscription-charging-info") == before_replay
            )
            otp = client.post(
                OTP,
                headers={
                    **session,
                    "X-Business-Id": str(business),
                    "Idempotency-Key": str(uuid4()),
                },
                json={"msisdn": NUMBER, "terms_version": "a" * 64},
            )
            assert otp.status_code == 409
            assert otp.json()["error"]["code"] == "APPLINK_PRICE_TBD"

        reconcile_subscriptions(admin, ApplinkClient(carrier))
        with admin.connect() as db:
            row = (
                db.execute(
                    text("""
                    SELECT state, amount_bdt, frequency
                      FROM mobile.applink_subscription WHERE business_id = :b
                    """),
                    {"b": business},
                )
                .mappings()
                .one()
            )
        assert (row["state"], row["amount_bdt"], row["frequency"]) == (
            "REGISTERED",
            "1.39",
            "daily",
        )
        after = _services(mock_applink_server)
        added = after[len(before) :]
        assert "sms-send" not in added
        assert "subscription-send" not in added
        assert "otp-request" not in added
        assert "caas-debit" not in added
        assert added.count("subscription-charging-info") >= 3
