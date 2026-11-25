import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_hex
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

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
