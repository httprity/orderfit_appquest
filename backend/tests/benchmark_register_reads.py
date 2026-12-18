"""Measure local register reads against a synthetic, disposable PostgreSQL database."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from statistics import median, quantiles
from time import perf_counter
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event, text
from test_mobile_postgres import mobile_database_at_revision

from orderfit_mobile.api.main import create_app
from orderfit_mobile.applink.config import ApplinkService, ApplinkSettings
from orderfit_mobile.config import Settings
from orderfit_mobile.services.account_mail import AccountMailSettings
from orderfit_mobile.services.identity import set_scope, token_digest


def seed(admin, user, business, token):
    params = {"user": user, "business": business, "digest": token_digest(token)}
    with admin.begin() as db:
        db.execute(text("""
            INSERT INTO mobile.app_user (id, email, password_hash)
            VALUES (:user, 'register-benchmark@example.test', 'synthetic-unused')
        """), params)
        db.execute(text("""
            INSERT INTO mobile.business (id, name) VALUES (:business, 'Synthetic benchmark')
        """), params)
        db.execute(text("""
            INSERT INTO mobile.membership VALUES (:user, :business, 'owner')
        """), params)
        db.execute(text("""
            INSERT INTO mobile.session (token_digest, user_id, expires_at, last_seen_at)
            VALUES (:digest, :user, now() + interval '8 hours', now())
        """), params)
        db.execute(text("""
            INSERT INTO mobile.customer (id, business_id, name)
            SELECT md5('buyer-' || n)::uuid, :business,
                CASE WHEN n % 251 = 0 THEN 'Needle ' ELSE 'Buyer ' END || n
            FROM generate_series(1, 12000) n
        """), params)
        db.execute(text("""
            INSERT INTO mobile.order_draft (id, business_id, created_by, command_key,
                request_digest, customer_id, public_ref, order_date, delivery_date,
                payment_days, order_value_minor)
            SELECT md5('order-' || n)::uuid, :business, :user, md5('key-' || n)::uuid,
                :digest, md5('buyer-' || ((n - 1) % 12000 + 1))::uuid,
                'PO-' || n, DATE '2026-01-01' + n % 365, DATE '2027-01-01', 30, 1000000
            FROM generate_series(1, 36000) n
        """), params)
        db.execute(text("""
            INSERT INTO mobile.cash_posting (id, business_id, kind, direction, amount_minor,
                effective_date, reference, note, created_by, created_at, command_key,
                request_digest)
            SELECT md5('posted-' || n)::uuid, :business, 'cash_entry', 'in', 100000,
                DATE '2026-01-01' + n % 365,
                CASE WHEN n % 251 = 0 THEN 'Needle ' ELSE 'Posting ' END || n,
                'Synthetic bank reference', :user, now() + n * interval '1 second',
                md5('posting-key-' || n)::uuid, :digest
            FROM generate_series(1, 4000) n
        """), params)
        for table in ("customer", "order_draft", "cash_posting"):
            db.exec_driver_sql(f"ANALYZE mobile.{table}")


def summary(latencies):
    percentiles = quantiles(latencies, n=100, method="inclusive")
    return {
        "p50_ms": round(median(latencies), 2),
        "p95_ms": round(percentiles[94], 2),
        "p99_ms": round(percentiles[98], 2),
    }


def measure(client, user, business, token):
    route = f"/api/v1/businesses/{business}"
    headers = {"Authorization": f"Bearer {token}"}

    def request(path, params=None):
        start = perf_counter()
        response = client.get(route + path, headers=headers, params=params)
        response.raise_for_status()
        return (perf_counter() - start) * 1000, response

    _, first = request("/orders")
    cases = [
        ("orders", "/orders", {}),
        ("next_orders", "/orders", {"cursor": first.json()["next_cursor"]}),
        ("customers", "/customers/search", {}),
        ("cash", "/cash-postings/search", {}),
        ("order_search", "/orders", {"q": "needle"}),
        ("customer_search", "/customers/search", {"q": "needle"}),
        ("cash_search", "/cash-postings/search", {"q": "needle"}),
    ]
    engine = client.app.state.engine
    statements = []

    def capture(_db, _cursor, statement, params, *_):
        statements.append((statement, params))

    for name, path, params in cases:
        with event_listener(engine, capture):
            samples = []
            for index in range(35):
                statements.clear()
                elapsed, response = request(path, params)
                if index >= 5:
                    samples.append((elapsed, len(response.content), len(statements)))
        sql, bindings = statements[-1]
        with engine.begin() as db:
            set_scope(db, "user_id", user)
            set_scope(db, "business_id", business)
            explained = db.exec_driver_sql(
                "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, bindings
            ).scalar_one()[0]
        print(json.dumps({
            "case": name,
            **summary([sample[0] for sample in samples]),
            "json_bytes": median(sample[1] for sample in samples),
            "sql_statements": sorted({sample[2] for sample in samples}),
            "data_query_ms": explained["Execution Time"],
            "shared_hit_blocks": explained["Plan"]["Shared Hit Blocks"],
        }))
    start = perf_counter()
    with ThreadPoolExecutor(max_workers=4) as workers:
        latencies = list(workers.map(lambda _: request("/orders", {"q": "needle"})[0], range(60)))
    print(json.dumps({
        "case": "four_concurrent_order_searches",
        **summary(latencies),
        "requests_per_second": round(len(latencies) / (perf_counter() - start), 2),
    }))


def main():
    telco = ApplinkSettings()
    if any(telco.url_for(service) for service in ApplinkService):
        raise SystemExit("Remove configured Applink endpoints from the benchmark environment.")
    with mobile_database_at_revision("heads") as (admin, runtime):
        user, business = uuid4(), uuid4()
        token = str(uuid4()).replace("-", "") + "benchmark01"
        seed(admin, user, business, token)
        app = create_app(Settings(database_url=runtime), telco, AccountMailSettings(enabled=False))
        with TestClient(app) as client:
            measure(client, user, business, token)


@contextmanager
def event_listener(engine, capture):
    event.listen(engine, "before_cursor_execute", capture)
    try:
        yield
    finally:
        event.remove(engine, "before_cursor_execute", capture)


if __name__ == "__main__":
    main()
