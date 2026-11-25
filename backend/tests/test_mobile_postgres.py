import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_hex
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, OperationalError

from orderfit_mobile.api.main import create_app
from orderfit_mobile.config import Settings
from orderfit_mobile.services.identity import PASSWORDS, token_digest

BACKEND = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    os.environ.get("ORDERFIT_MOBILE_TEST_DOCKER") != "1",
    reason="Set ORDERFIT_MOBILE_TEST_DOCKER=1 for disposable Docker PostgreSQL",
)


def docker(*args, **kwargs):
    return subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True, **kwargs
    ).stdout.strip()


@pytest.fixture(scope="module")
def database():
    env = {
        **os.environ,
        "POSTGRES_PASSWORD": token_hex(24),
        "ORDERFIT_MOBILE_MIGRATOR_PASSWORD": token_hex(24),
        "ORDERFIT_MOBILE_RUNTIME_PASSWORD": token_hex(24),
    }
    container = docker(
        "run",
        "--detach",
        "--rm",
        "--name",
        f"orderfit-mobile-test-{uuid4().hex[:12]}",
        "--publish",
        "127.0.0.1::5432",
        "--env",
        "POSTGRES_DB=orderfit_mobile",
        "--env",
        "POSTGRES_USER=mobile_bootstrap",
        "--env",
        "POSTGRES_PASSWORD",
        "--env",
        "ORDERFIT_MOBILE_MIGRATOR_PASSWORD",
        "--env",
        "ORDERFIT_MOBILE_RUNTIME_PASSWORD",
        "postgres:17-alpine",
        env=env,
    )
    try:
        address = docker("port", container, "5432/tcp")
        assert address.startswith("127.0.0.1:") and address.split(":")[1].isdigit()

        def url(role, password_key):
            return f"postgresql+psycopg://{role}:{env[password_key]}@{address}/orderfit_mobile"

        bootstrap = create_engine(
            url("mobile_bootstrap", "POSTGRES_PASSWORD"),
            hide_parameters=True,
        )
        try:
            for attempt in range(50):
                try:
                    with bootstrap.connect() as db:
                        db.execute(text("SELECT 1"))
                    break
                except OperationalError:
                    if attempt == 49:
                        raise
                    time.sleep(0.2)
        finally:
            bootstrap.dispose()
        docker(
            "exec",
            "-i",
            container,
            "psql",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "mobile_bootstrap",
            "-d",
            "orderfit_mobile",
            input=(BACKEND / "db" / "init.sql").read_text(),
        )
        migration_url = url("mobile_migrator", "ORDERFIT_MOBILE_MIGRATOR_PASSWORD")
        subprocess.run(
            [os.sys.executable, "-m", "alembic", "upgrade", "head"],
            check=True,
            cwd=BACKEND,
            env={**env, "ORDERFIT_MOBILE_MIGRATION_URL": migration_url},
        )
        admin = create_engine(migration_url, hide_parameters=True)
        runtime_url = url("mobile_runtime", "ORDERFIT_MOBILE_RUNTIME_PASSWORD")
        try:
            yield admin, runtime_url
        finally:
            admin.dispose()
    finally:
        docker("stop", container)


@pytest.fixture
def provisioned(database):
    admin, runtime_url = database
    owner, viewer, business, other_business, customer, other_customer = [uuid4() for _ in range(6)]
    email = f"{owner.hex}@example.com"
    viewer_email = f"{viewer.hex}@example.com"
    password = token_hex(20)
    password_hash = PASSWORDS.hash(password)
    with admin.begin() as db:
        db.execute(
            text("""
            INSERT INTO mobile.app_user (id, email, password_hash)
            VALUES (:owner, :email, :password), (:viewer, :viewer_email, :password)
        """),
            {
                "owner": owner,
                "email": email,
                "viewer": viewer,
                "viewer_email": viewer_email,
                "password": password_hash,
            },
        )
        db.execute(
            text("""
            INSERT INTO mobile.business (id, name) VALUES (:business, 'Test'), (:other, 'Other')
        """),
            {"business": business, "other": other_business},
        )
        db.execute(
            text("""
            INSERT INTO mobile.membership VALUES
            (:owner, :business, 'owner'), (:viewer, :business, 'viewer')
        """),
            {"owner": owner, "viewer": viewer, "business": business},
        )
        db.execute(
            text("""
            INSERT INTO mobile.customer (id, business_id, name)
            VALUES (:customer, :business, 'Customer'), (:other_customer, :other, 'Other')
        """),
            {
                "customer": customer,
                "business": business,
                "other_customer": other_customer,
                "other": other_business,
            },
        )

    with TestClient(create_app(Settings(database_url=runtime_url))) as client:
        yield (
            client,
            {
                "email": email,
                "viewer_email": viewer_email,
                "password": password,
                "owner": owner,
                "business": business,
                "other": other_business,
                "customer": customer,
                "other_customer": other_customer,
            },
        )


def signin(client, data, *, viewer=False):
    result = client.post(
        "/api/v1/auth/mobile/signin",
        json={
            "email": data["viewer_email" if viewer else "email"],
            "password": data["password"],
        },
    )
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "no-store"
    return {"Authorization": "Bearer " + result.json()["token"]}


def draft(data):
    return {
        "public_ref": "PO-841",
        "customer_id": str(data["customer"]),
        "order_date": "2026-11-25",
        "delivery_date": "2026-12-14",
        "payment_days": 45,
        "order_value_minor": "360000000",
        "supplier_cost": {"amount_minor": "90000000", "event_date": "2026-12-01"},
    }


def post_draft(client, orders, headers, body):
    return client.post(
        orders,
        headers={"Idempotency-Key": str(uuid4())} | headers,
        json=body,
    )


def test_order_access_and_idempotency(database, provisioned):
    admin, _runtime_url = database
    client, data = provisioned
    token = signin(client, data)
    second_token = signin(client, data)
    key = {"Idempotency-Key": str(uuid4())}
    orders = f"/api/v1/businesses/{data['business']}/orders"
    body = draft(data)
    foreign_orders = f"/api/v1/businesses/{data['other']}/orders"

    assert client.post(orders, headers=key, json=body).status_code == 401
    bad_token = {"Authorization": "Bearer " + "x" * 43}
    assert post_draft(client, orders, bad_token, body).status_code == 401
    assert client.post(foreign_orders, headers=key | token, json=body).status_code == 403
    viewer = signin(client, data, viewer=True)
    assert client.post(orders, headers=key | viewer, json=body).status_code == 403
    foreign = body | {"customer_id": str(data["other_customer"])}
    assert client.post(orders, headers=key | token, json=foreign).status_code == 404
    assert (
        client.post(
            orders,
            headers=key | token,
            json=body | {"opening_cash_minor": "1000"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            orders,
            headers=key | token,
            json=body | {"order_date": 1795564800},
        ).status_code
        == 422
    )
    for amount in (500, "0", "050", "1" * 19):
        assert (
            post_draft(client, orders, token, body | {"order_value_minor": amount}).status_code
            == 422
        )
    with admin.begin() as db:
        assert (
            db.execute(
                text("SELECT count(*) FROM mobile.order_draft WHERE business_id = :b"),
                {"b": data["business"]},
            ).scalar_one()
            == 0
        )

    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(client.post, orders, headers=key | token, json=body)
        second = workers.submit(client.post, orders, headers=key | second_token, json=body)
        first, second = first.result(), second.result()

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json() == second.json()
    order_id = first.json()["id"]
    assert first.json()["status"] == "draft"
    assert client.get(f"{orders}/{order_id}", headers=viewer).json() == first.json()
    assert (
        client.post(
            orders,
            headers=key | token,
            json=body | {"order_value_minor": "500"},
        ).status_code
        == 409
    )


def test_saved_drafts_are_pageable_and_business_scoped(database, provisioned, monkeypatch):
    from orderfit_mobile.services import orders as order_service

    monkeypatch.setattr(order_service, "PAGE_SIZE", 2)
    admin, _runtime_url = database
    client, data = provisioned
    owner = signin(client, data)
    viewer = signin(client, data, viewer=True)
    path = f"/api/v1/businesses/{data['business']}/orders"
    other_path = f"/api/v1/businesses/{data['other']}/orders"
    assert client.get(path, headers=viewer).json() == {"items": [], "next_cursor": None}

    body = draft(data) | {"order_value_minor": "1250"}
    drafts = []
    for order_date in ("2026-11-24", "2026-11-25", "2026-11-25"):
        saved = post_draft(client, path, owner, body | {"order_date": order_date})
        assert saved.status_code == 201
        drafts.append(saved.json())
    with admin.begin() as db:
        db.execute(
            text("INSERT INTO mobile.membership VALUES (:owner, :other, 'owner')"),
            {"owner": data["owner"], "other": data["other"]},
        )
    foreign = post_draft(
        client, other_path, owner, body | {"customer_id": str(data["other_customer"])}
    )
    assert foreign.status_code == 201
    assert client.get(other_path, headers=viewer).status_code == 403
    assert (
        client.get(path, headers=owner, params={"cursor": foreign.json()["id"]}).status_code == 404
    )

    drafts.sort(key=lambda item: (item["order_date"], item["id"]), reverse=True)
    first = client.get(path, headers=viewer)
    assert first.json() == {"items": drafts[:2], "next_cursor": drafts[1]["id"]}
    second = client.get(path, headers=viewer, params={"cursor": drafts[1]["id"]})
    assert second.json() == {"items": drafts[2:], "next_cursor": None}
    assert client.get(f"{path}/{drafts[2]['id']}", headers=viewer).json() == drafts[2]


def test_sessions_expire_revoke_and_use_current_membership(database, provisioned):
    admin, runtime_url = database
    client, data = provisioned
    headers = signin(client, data)
    assert client.get("/api/v1/auth/me", headers=headers).json()["memberships"] == [
        {"business_id": str(data["business"]), "role": "owner"}
    ]
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": "Bearer " + "x" * 43,
            },
        ).status_code
        == 401
    )

    digest = token_digest(headers["Authorization"].split()[1])
    orders = f"/api/v1/businesses/{data['business']}/orders"
    base = f"/api/v1/businesses/{data['business']}"
    assert client.get(f"{base}/customers", headers=headers).json() == [
        {"id": str(data["customer"]), "name": "Customer"}
    ]
    with client.app.state.engine.connect() as pooled:
        assert pooled.execute(
            text("""
            SELECT nullif(current_setting('mobile.user_id', true), ''),
                   nullif(current_setting('mobile.business_id', true), '')
        """)
        ).one() == (None, None)

    for column, interval in (("last_seen_at", "-31 minutes"), ("expires_at", "-1 second")):
        with admin.begin() as db:
            db.execute(
                text(f"""
                UPDATE mobile.session SET {column} = now() + CAST(:delta AS interval)
                WHERE token_digest = :digest
            """),
                {"digest": digest, "delta": interval},
            )
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
        assert post_draft(client, orders, headers, draft(data)).status_code == 401
        headers = signin(client, data)
        digest = token_digest(headers["Authorization"].split()[1])

    with admin.begin() as db:
        db.execute(
            text("UPDATE mobile.membership SET role = 'viewer' WHERE user_id = :owner"),
            {"owner": data["owner"]},
        )
    assert post_draft(client, orders, headers, draft(data)).status_code == 403
    assert client.get(orders, headers=headers).status_code == 200

    with admin.begin() as db:
        db.execute(
            text("DELETE FROM mobile.membership WHERE user_id = :owner"),
            {
                "owner": data["owner"],
            },
        )
    assert client.get(f"{base}/customers", headers=headers).status_code == 403
    assert post_draft(client, orders, headers, draft(data)).status_code == 403
    assert client.get("/api/v1/auth/me", headers=headers).json()["memberships"] == []
    assert client.post("/api/v1/auth/signout", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert post_draft(client, orders, headers, draft(data)).status_code == 401
    assert client.post("/api/v1/auth/signout", headers=headers).status_code == 204

    runtime = create_engine(runtime_url, hide_parameters=True)
    try:
        with runtime.begin() as db:
            assert db.execute(text("SELECT count(*) FROM mobile.customer")).scalar_one() == 0
            assert db.execute(text("SELECT count(*) FROM mobile.order_draft")).scalar_one() == 0
            assert db.execute(
                text("""
                SELECT NOT rolsuper AND NOT rolbypassrls
                FROM pg_roles WHERE rolname = current_user
            """)
            ).scalar_one()
    finally:
        runtime.dispose()


def test_failed_signin_admission_and_sanitized_validation(provisioned):
    client, data = provisioned
    path = "/api/v1/auth/mobile/signin"
    unknown = client.post(path, json={"email": "missing@example.com", "password": "wrong"})
    assert unknown.status_code == 401
    assert unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"
    credentials = {"email": data["email"], "password": "a-bad-demo-password"}
    for _ in range(10):
        result = client.post(path, json=credentials)
        assert result.status_code == 401
        assert result.json()["error"]["code"] == "INVALID_CREDENTIALS"
    result = client.post(path, json=credentials)
    assert result.status_code == 429
    assert result.headers["retry-after"] == "300"
    result = client.post(path, json=credentials | {"extra": "secret-extra"})
    assert result.status_code == 422
    assert "secret-extra" not in result.text


def test_order_review_and_missing_inputs(database, provisioned):
    admin, _ = database
    client, data = provisioned
    headers = signin(client, data)
    orders_path = f"/api/v1/businesses/{data['business']}/orders"
    created = post_draft(client, orders_path, headers, draft(data))
    assert created.status_code == 201
    order_id = created.json()["id"]
    review_path = f"{orders_path}/{order_id}/review"

    # Cross-business denial
    assert (
        client.get(
            f"/api/v1/businesses/{data['other']}/orders/{order_id}/review", headers=headers
        ).status_code
        == 403
    )

    # Missing opening cash & reserve policy -> blocking findings and null snapshot_hash
    missing = client.get(review_path, headers=headers)
    assert missing.status_code == 200
    missing_body = missing.json()
    assert missing_body["order_id"] == order_id
    assert missing_body["snapshot_hash"] is None
    assert missing_body["opening_cash"] is None
    assert missing_body["reserve_policy"] is None
    codes = {f["code"]: f for f in missing_body["findings"]}
    assert codes["MISSING_OPENING_CASH"]["blocking"] is True
    assert codes["MISSING_RESERVE_POLICY"]["blocking"] is True

    # Provision opening cash, reserve policy, and obligations
    policy_id, ob_in_id, ob_out_id = uuid4(), uuid4(), uuid4()
    with admin.begin() as db:
        db.execute(
            text("""
            UPDATE mobile.business
            SET opening_cash_minor = 450000000,
                opening_cash_date = DATE '2026-11-25',
                opening_cash_source = 'Synthetic opening ledger'
            WHERE id = :business
        """),
            {"business": data["business"]},
        )
        db.execute(
            text("""
            INSERT INTO mobile.reserve_policy (
                id, business_id, revision, min_reserve_minor, effective_date, source
            )
            VALUES (
                :id, :business, 1, 100000000,
                DATE '2026-11-25', 'Synthetic owner reserve policy'
            )
        """),
            {"id": policy_id, "business": data["business"]},
        )
        db.execute(
            text("""
            INSERT INTO mobile.obligation (
                id, business_id, revision, direction, amount_minor,
                event_date, description, source
            )
            VALUES
                (
                    :in_id, :business, 1, 'in', 120000000,
                    DATE '2026-12-03', 'Confirmed receivable', 'Synthetic receivable'
                ),
                (
                    :out_id, :business, 1, 'out', 75000000,
                    DATE '2026-12-10', 'Scheduled supplier payment', 'Synthetic payable'
                )
        """),
            {"in_id": ob_in_id, "out_id": ob_out_id, "business": data["business"]},
        )

    ready = client.get(review_path, headers=headers)
    assert ready.status_code == 200
    body = ready.json()
    assert body["order_id"] == order_id
    assert body["version"] == 1
    assert body["input_version"] == 1
    assert body["financial_revision"] >= 1
    assert isinstance(body["snapshot_hash"], str) and len(body["snapshot_hash"]) == 64
    assert body["opening_cash"] == {
        "amount_minor": "450000000",
        "as_of_date": "2026-11-25",
        "currency": "BDT",
        "source": "Synthetic opening ledger",
    }
    assert body["reserve_policy"] == {
        "id": str(policy_id),
        "revision": 1,
        "min_reserve_minor": "100000000",
        "effective_date": "2026-11-25",
        "currency": "BDT",
        "source": "Synthetic owner reserve policy",
    }
    assert len(body["obligations"]) == 2
    assert [o["direction"] for o in body["obligations"]] == ["in", "out"]
    assert body["findings"] == []
    assert len(body["assumptions"]) >= 1
    assert body["confirmed_snapshot"] is None

    with admin.begin() as db:
        db.execute(
            text("""
            UPDATE mobile.business SET opening_cash_source = NULL WHERE id = :business
        """),
            {"business": data["business"]},
        )
    missing_source = client.get(review_path, headers=headers)
    assert missing_source.status_code == 200
    assert missing_source.json()["snapshot_hash"] is None
    assert [
        finding["code"] for finding in missing_source.json()["findings"] if finding["blocking"]
    ] == ["MISSING_OPENING_CASH_SOURCE"]


def test_confirm_inputs_idempotency_staleness_and_concurrency(database, provisioned):
    admin, _ = database
    client, data = provisioned
    owner_headers = signin(client, data)
    viewer_headers = signin(client, {"email": data["viewer_email"], "password": data["password"]})
    orders_path = f"/api/v1/businesses/{data['business']}/orders"
    created = post_draft(client, orders_path, owner_headers, draft(data))
    assert created.status_code == 201
    order_id = created.json()["id"]
    review_path = f"{orders_path}/{order_id}/review"
    confirm_path = f"{orders_path}/{order_id}/confirm"

    policy_id = uuid4()
    with admin.begin() as db:
        db.execute(
            text("""
            UPDATE mobile.business
            SET opening_cash_minor = 450000000,
                opening_cash_date = DATE '2026-11-24',
                opening_cash_source = 'Synthetic opening ledger'
            WHERE id = :business
        """),
            {"business": data["business"]},
        )
        db.execute(
            text("""
            INSERT INTO mobile.reserve_policy (
                id, business_id, revision, min_reserve_minor, effective_date, source
            )
            VALUES (
                :id, :business, 1, 100000000,
                DATE '2026-11-24', 'Synthetic owner reserve policy'
            )
        """),
            {"id": policy_id, "business": data["business"]},
        )

    review = client.get(review_path, headers=owner_headers).json()
    assert [f["code"] for f in review["findings"]] == ["OPENING_CASH_PRIOR_DATE"]
    confirm_body = {
        "expected_version": review["version"],
        "expected_input_version": review["input_version"],
        "expected_financial_revision": review["financial_revision"],
        "snapshot_hash": review["snapshot_hash"],
        "acknowledged_warning_codes": [],
    }
    key = str(uuid4())

    # Viewer denied (403)
    assert (
        client.post(
            confirm_path,
            headers=viewer_headers | {"Idempotency-Key": key},
            json=confirm_body | {"acknowledged_warning_codes": ["OPENING_CASH_PRIOR_DATE"]},
        ).status_code
        == 403
    )
    # Cross-business denied (403)
    assert (
        client.post(
            f"/api/v1/businesses/{data['other']}/orders/{order_id}/confirm",
            headers=owner_headers | {"Idempotency-Key": key},
            json=confirm_body | {"acknowledged_warning_codes": ["OPENING_CASH_PRIOR_DATE"]},
        ).status_code
        == 403
    )
    # Unacknowledged warning (422)
    unack = client.post(
        confirm_path,
        headers=owner_headers | {"Idempotency-Key": key},
        json=confirm_body,
    )
    assert unack.status_code == 422
    assert unack.json()["error"]["code"] == "UNACKNOWLEDGED_WARNINGS"

    # Successful confirmation
    ack_body = confirm_body | {"acknowledged_warning_codes": ["OPENING_CASH_PRIOR_DATE"]}
    def send_confirmation():
        return client.post(
            confirm_path,
            headers=owner_headers | {"Idempotency-Key": key},
            json=ack_body,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(send_confirmation)
        second = pool.submit(send_confirmation)
        confirmed, concurrent_retry = first.result(), second.result()
    assert confirmed.status_code == 200
    assert concurrent_retry.status_code == 200
    assert concurrent_retry.json() == confirmed.json()
    snap = confirmed.json()
    assert snap["order_id"] == order_id
    assert snap["snapshot_hash"] == review["snapshot_hash"]
    assert snap["order_version"] == 1
    assert snap["input_version"] == 1
    assert snap["financial_revision"] == review["financial_revision"]
    assert snap["confirmed_by"] == str(data["owner"])

    # Exact retry recovers original confirmation
    retry = client.post(
        confirm_path,
        headers=owner_headers | {"Idempotency-Key": key},
        json=ack_body,
    )
    assert retry.status_code == 200
    assert retry.json() == snap

    # Same key with different payload -> 409
    assert (
        client.post(
            confirm_path,
            headers=owner_headers | {"Idempotency-Key": key},
            json=ack_body | {"expected_version": 99},
        ).status_code
        == 409
    )

    # Persisted readback on order and review
    order_read = client.get(f"{orders_path}/{order_id}", headers=owner_headers).json()
    assert order_read["status"] == "confirmed"
    assert order_read["version"] == 2
    assert order_read["confirmed_snapshot_id"] == snap["snapshot_id"]
    review_after = client.get(review_path, headers=owner_headers).json()
    assert review_after["confirmed_snapshot"] == snap

    another = post_draft(client, orders_path, owner_headers, draft(data))
    assert another.status_code == 201
    with pytest.raises(IntegrityError), admin.begin() as db:
        db.execute(
            text("""
            UPDATE mobile.order_draft SET status = 'confirmed', confirmed_snapshot_id = :snapshot
            WHERE id = :order_id
        """),
            {"snapshot": snap["snapshot_id"], "order_id": another.json()["id"]},
        )

    with admin.begin() as db:
        audit_count = db.execute(
            text("""
            SELECT count(*) FROM mobile.audit_log
            WHERE business_id = :business
              AND order_id = :order_id
              AND action = 'confirm_order_inputs'
        """),
            {"business": data["business"], "order_id": order_id},
        ).scalar_one()
        assert audit_count == 1

    # Changing opening cash bumps financial_revision and invalidates old review.
    with admin.begin() as db:
        db.execute(
            text("""
            UPDATE mobile.business
            SET opening_cash_minor = opening_cash_minor + 1
            WHERE id = :business
        """),
            {"business": data["business"]},
        )

    fresh_review = client.get(review_path, headers=owner_headers).json()
    assert fresh_review["financial_revision"] == review["financial_revision"] + 1
    assert fresh_review["confirmed_snapshot"] is None
    assert fresh_review["is_stale"] is True
    assert fresh_review["order"]["status"] == "draft"
    assert fresh_review["snapshot_hash"] != review["snapshot_hash"]
    retry = send_confirmation()
    assert retry.status_code == 200
    assert retry.json() == snap

    # Confirming with stale versions -> 409
    stale = client.post(
        confirm_path,
        headers=owner_headers | {"Idempotency-Key": str(uuid4())},
        json=ack_body,
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_INPUT_VERSION"

    # Concurrent confirmation vs reserve edit cannot confirm mismatched evidence
    def do_confirm():
        return client.post(
            confirm_path,
            headers=owner_headers | {"Idempotency-Key": str(uuid4())},
            json={
                "expected_version": fresh_review["version"],
                "expected_input_version": fresh_review["input_version"],
                "expected_financial_revision": fresh_review["financial_revision"],
                "snapshot_hash": fresh_review["snapshot_hash"],
                "acknowledged_warning_codes": ["OPENING_CASH_PRIOR_DATE"],
            },
        )

    def do_edit():
        with admin.begin() as db:
            db.execute(
                text("""
                UPDATE mobile.reserve_policy
                SET min_reserve_minor = 200000000, revision = revision + 1
                WHERE id = :id
            """),
                {"id": policy_id},
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_confirm = pool.submit(do_confirm)
        f_edit = pool.submit(do_edit)
        r_confirm = f_confirm.result()
        f_edit.result()

    assert r_confirm.status_code in (200, 409)
    if r_confirm.status_code == 200:
        assert r_confirm.json()["snapshot_hash"] == fresh_review["snapshot_hash"]
        assert r_confirm.json()["financial_revision"] == fresh_review["financial_revision"]


def test_evaluate_confirmed_order_persists_verdict_and_handles_recovery_and_staleness(
    database, provisioned, monkeypatch
):
    admin, _runtime_url = database
    client, data = provisioned
    owner_token = client.post(
        "/api/v1/auth/mobile/signin",
        json={"email": data["email"], "password": data["password"]},
    ).json()["token"]
    viewer_token = client.post(
        "/api/v1/auth/mobile/signin",
        json={"email": data["viewer_email"], "password": data["password"]},
    ).json()["token"]
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}

    # Set tight financial inputs so as_is breaches reserve and counter-terms are produced.
    with admin.begin() as db:
        db.execute(
            text("""
            UPDATE mobile.business
            SET opening_cash_minor = 100000000,
                opening_cash_date = DATE '2026-11-25',
                opening_cash_source = 'Synthetic opening ledger'
            WHERE id = :business
        """),
            {"business": data["business"]},
        )
        db.execute(
            text("""
            INSERT INTO mobile.reserve_policy (
                id, business_id, revision, min_reserve_minor, effective_date, source
            ) VALUES (
                :id, :business, 1, 60000000, DATE '2026-11-25', 'Synthetic reserve'
            )
        """),
            {"id": uuid4(), "business": data["business"]},
        )
        db.execute(
            text("""
            INSERT INTO mobile.obligation (
                id, business_id, revision, direction, amount_minor,
                event_date, description, source
            ) VALUES (
                :id, :business, 1, 'out', 45000000,
                DATE '2026-11-30', 'Payroll', 'Synthetic payroll'
            )
        """),
            {"id": uuid4(), "business": data["business"]},
        )

    order = client.post(
        f"/api/v1/businesses/{data['business']}/orders",
        headers=owner_headers | {"Idempotency-Key": str(uuid4())},
        json={
            "public_ref": "PO-EVAL-01",
            "customer_id": str(data["customer"]),
            "order_date": "2026-11-25",
            "delivery_date": "2026-12-10",
            "payment_days": 45,
            "order_value_minor": "200000000",
            "supplier_cost": {"amount_minor": "80000000", "event_date": "2026-12-03"},
        },
    ).json()
    order_id = order["id"]
    review_path = f"/api/v1/businesses/{data['business']}/orders/{order_id}/review"
    confirm_path = f"/api/v1/businesses/{data['business']}/orders/{order_id}/confirm"
    eval_path = f"/api/v1/businesses/{data['business']}/orders/{order_id}/evaluations"

    unsupported_draft = post_draft(
        client,
        f"/api/v1/businesses/{data['business']}/orders",
        owner_headers,
        {**draft(data), "public_ref": "PO-EVAL-LONG", "payment_days": 366},
    )
    assert unsupported_draft.status_code == 201
    unsupported_id = unsupported_draft.json()["id"]
    unsupported_review = client.get(
        f"/api/v1/businesses/{data['business']}/orders/{unsupported_id}/review",
        headers=owner_headers,
    ).json()
    assert any(
        finding["code"] == "UNSUPPORTED_PAYMENT_TERM" and finding["blocking"]
        for finding in unsupported_review["findings"]
    )
    assert unsupported_review["snapshot_hash"] is None

    # Evaluating an unconfirmed draft returns 409 ORDER_NOT_CONFIRMED
    unconfirmed = client.post(
        eval_path,
        headers=owner_headers | {"Idempotency-Key": str(uuid4())},
        json={
            "snapshot_id": str(uuid4()),
            "expected_version": 1,
            "expected_input_version": 1,
            "expected_financial_revision": 1,
        },
    )
    assert unconfirmed.status_code == 409
    assert unconfirmed.json()["error"]["code"] == "ORDER_NOT_CONFIRMED"

    review = client.get(review_path, headers=owner_headers).json()
    snap = client.post(
        confirm_path,
        headers=owner_headers | {"Idempotency-Key": str(uuid4())},
        json={
            "expected_version": review["version"],
            "expected_input_version": review["input_version"],
            "expected_financial_revision": review["financial_revision"],
            "snapshot_hash": review["snapshot_hash"],
            "acknowledged_warning_codes": [],
        },
    ).json()

    # Viewer cannot trigger evaluation -> 403
    confirmed_review = client.get(review_path, headers=owner_headers).json()
    eval_body = {
        "snapshot_id": snap["snapshot_id"],
        "expected_version": confirmed_review["version"],
        "expected_input_version": confirmed_review["input_version"],
        "expected_financial_revision": confirmed_review["financial_revision"],
    }
    forbidden = client.post(
        eval_path,
        headers=viewer_headers | {"Idempotency-Key": str(uuid4())},
        json=eval_body,
    )
    assert forbidden.status_code == 403

    from orderfit_mobile.services import evaluations as eval_svc

    # Simulate a failure after admission, before the result transaction can commit.
    eval_key = str(uuid4())
    original_find_operation = eval_svc._find_operation

    def interrupt_finalization(db, business_id, actor, key):
        result = original_find_operation(db, business_id, actor, key)
        if result is not None:
            raise RuntimeError("Interrupted finalization")
        return result

    with monkeypatch.context() as interrupted:
        interrupted.setattr(eval_svc, "_find_operation", interrupt_finalization)
        with pytest.raises(RuntimeError, match="Interrupted finalization"):
            client.post(
                eval_path,
                headers=owner_headers | {"Idempotency-Key": eval_key},
                json=eval_body,
            )

    with admin.connect() as db:
        admitted = db.execute(
            text("SELECT id, status FROM mobile.evaluation_operation WHERE command_key = :key"),
            {"key": eval_key},
        ).one()
        assert admitted.status == "running"

    # Concurrent exact retries both resume, but only one publishes a verdict.
    ready = Barrier(2, timeout=10)
    original_compute = eval_svc.compute_order_evaluation

    def concurrent_compute(payload):
        ready.wait()
        return original_compute(payload)

    def resume():
        return client.post(
            eval_path,
            headers=owner_headers | {"Idempotency-Key": eval_key},
            json=eval_body,
        )

    with monkeypatch.context() as concurrent:
        concurrent.setattr(eval_svc, "compute_order_evaluation", concurrent_compute)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.submit(resume), pool.submit(resume)
            op_resp, concurrent_retry = first.result(), second.result()

    assert op_resp.status_code == 202
    op = op_resp.json()
    assert concurrent_retry.status_code == 202
    assert concurrent_retry.json() == op
    assert op["operation_id"] == str(admitted.id)
    assert op["status"] == "succeeded"
    eval_id = op["evaluation_id"]
    assert eval_id is not None

    # Retry with same Idempotency-Key recovers the exact same operation & evaluation
    retry_op = client.post(
        eval_path,
        headers=owner_headers | {"Idempotency-Key": eval_key},
        json=eval_body,
    )
    assert retry_op.status_code == 202
    assert retry_op.json() == op

    # Same key with different payload -> 409 IDEMPOTENCY_CONFLICT
    conflict_op = client.post(
        eval_path,
        headers=owner_headers | {"Idempotency-Key": eval_key},
        json={**eval_body, "expected_version": eval_body["expected_version"] + 1},
    )
    assert conflict_op.status_code == 409

    # Operation readback & cross-business isolation
    assert (
        client.get(
            f"/api/v1/businesses/{data['business']}/operations/{op['operation_id']}",
            headers=owner_headers,
        ).json()
        == op
    )
    assert (
        client.get(
            f"/api/v1/businesses/{uuid4()}/operations/{op['operation_id']}",
            headers=owner_headers,
        ).status_code
        == 403
    )

    # Readback persisted evaluation, series, and review.latest_evaluation_id (app restart)
    ev = client.get(
        f"/api/v1/businesses/{data['business']}/evaluations/{eval_id}",
        headers=owner_headers,
    ).json()
    assert ev["engine_version"] == "engine-0.2.1"
    assert ev["snapshot_id"] == snap["snapshot_id"]
    assert ev["decision"] == "accept_with_changes"
    assert ev["risk_level"] == "unsafe"
    assert ev["is_stale"] is False
    assert len(ev["counter_terms"]) > 0
    as_is_base = next(s for s in ev["as_is"]["scenarios"] if s["scenario"] == "base")
    assert int(as_is_base["shortfall_minor"]) > 0
    # Payroll breaches the absolute reserve before the order adds a new shortfall.
    assert as_is_base["first_breach_date"] == "2026-11-30"

    series = client.get(
        f"/api/v1/businesses/{data['business']}/evaluations/{eval_id}/series",
        params={"option_key": "accept_as_is", "scenario": "base"},
        headers=owner_headers,
    ).json()
    assert series["evaluation_id"] == eval_id
    assert len(series["points"]) > 0

    restarted_review = client.get(review_path, headers=owner_headers).json()
    assert restarted_review["latest_evaluation_id"] == eval_id

    # Non-verdict engine outcome (analysis_limit) -> failed operation, never a decline verdict
    from orderfit_mobile.services.evaluations import EvaluationNonVerdictError

    def fail_limit(_payload):
        raise EvaluationNonVerdictError("analysis_limit", "ANALYSIS_LIMIT", "Budget exceeded")

    monkeypatch.setattr(
        "orderfit_mobile.services.evaluations.compute_order_evaluation", fail_limit
    )
    limit_op = client.post(
        eval_path,
        headers=owner_headers | {"Idempotency-Key": str(uuid4())},
        json=eval_body,
    ).json()
    assert limit_op["status"] == "failed"
    assert limit_op["evaluation_id"] is None
    assert limit_op["error_code"] == "ANALYSIS_LIMIT"
    restarted = client.get(review_path, headers=owner_headers).json()
    assert restarted["latest_evaluation_id"] == eval_id

    # Input change DURING work prevents superseded result from becoming current
    monkeypatch.undo()
    orig_compute = eval_svc.compute_order_evaluation

    def mutate_during_compute(payload):
        with admin.begin() as db:
            db.execute(
                text("""
                UPDATE mobile.business
                SET opening_cash_minor = opening_cash_minor + 5000000
                WHERE id = :business
            """),
                {"business": data["business"]},
            )
        return orig_compute(payload)

    monkeypatch.setattr(
        "orderfit_mobile.services.evaluations.compute_order_evaluation", mutate_during_compute
    )
    superseded_op = client.post(
        eval_path,
        headers=owner_headers | {"Idempotency-Key": str(uuid4())},
        json=eval_body,
    ).json()
    assert superseded_op["status"] == "failed"
    assert superseded_op["error_code"] == "STALE_INPUT_VERSION"
    assert superseded_op["evaluation_id"] is None

    # Prior evaluation is now marked stale on readback
    stale_ev = client.get(
        f"/api/v1/businesses/{data['business']}/evaluations/{eval_id}",
        headers=owner_headers,
    ).json()
    assert stale_ev["is_stale"] is True

    stale_retry = client.post(
        eval_path,
        headers=owner_headers | {"Idempotency-Key": eval_key},
        json=eval_body,
    )
    assert stale_retry.status_code == 202
    assert stale_retry.json() == op
