"""Seed a synthetic demo business that matches the mobile app's demo screens.

Everything goes through the public mobile API, so the financial engine computes every verdict
and figure, and tenant isolation, validation and idempotency rules apply exactly as they do in
the app. The script never connects to the database and never needs migration credentials.

It creates (or reuses) one demo owner account and its business, then:

  * sets synthetic cash settings (opening cash, reserve, upfront limit, records coverage)
  * creates the six demo customers and orders
  * confirms and assesses five of them through the engine and accepts one (Noor Builders)
  * leaves Sarker Foods as an unconfirmed draft

Run it again with the same account to resume: orders that already exist are reused, and
nothing is created twice. It refuses to touch a business that holds orders it didn't seed.

Usage (Python 3.10+, standard library only):

    set ORDERFIT_SEED_PASSWORD=<a password of 12+ characters>
    python scripts/seed_demo_orders.py --api https://<api-host> --email owner@rahmantraders.example

The password is read from ORDERFIT_SEED_PASSWORD (or prompted) and is never printed.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta
from pathlib import Path

TAKA = 100  # minor units (paisa) per taka

# The demo data lives in seed_demo_data.json next to this script. Every figure is synthetic.
DATA = json.loads((Path(__file__).with_name("seed_demo_data.json")).read_text(encoding="utf-8"))
OPENING_CASH = DATA["business"]["opening_cash"]
RESERVE = DATA["business"]["reserve"]
MAX_ADVANCE_BPS = DATA["business"]["max_upfront_percent"] * 100
COVERAGE_DAYS = DATA["business"]["records_complete_for_days"]
ORDERS = [
    {"ref": o["ref"], "customer": o["customer"], "value": o["value"], "delivery": o["delivery_day"],
     "cost": (o["supplier_payment"]["day"], o["supplier_payment"]["amount"]), "upfront": o["upfront"],
     "remaining": o["remaining_day"], "action": o["action"], "expect": o["expect"], "note": o["screen"]}
    for o in DATA["orders"]
]
SEED_REFS = {order["ref"] for order in ORDERS}


class ApiFailure(RuntimeError):
    pass


class Api:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/") + "/api/v1"
        self.token: str | None = None

    def call(self, method: str, path: str, body: object | None = None, *, idempotent: bool = False,
             ok: tuple[int, ...] = (200, 201)) -> tuple[int, object]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        if idempotent:
            headers["Idempotency-Key"] = str(uuid.uuid4())
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read()
        payload = json.loads(raw) if raw else None
        if status not in ok:
            detail = payload.get("error") if isinstance(payload, dict) else payload
            raise ApiFailure(f"{method} {path} -> {status}: {detail}")
        return status, payload


def taka(amount: int) -> str:
    return str(amount * TAKA)


def show(amount_minor: str | None) -> str:
    if amount_minor is None:
        return "-"
    value = int(amount_minor) // TAKA
    return ("-" if value < 0 else "") + f"Tk {abs(value):,}"


def sign_in(api: Api, email: str, password: str, business_name: str) -> str:
    status, session = api.call("POST", "/auth/mobile/signin", {"email": email, "password": password},
                               ok=(200, 401))
    if status == 401:
        status, _ = api.call("POST", "/auth/mobile/signup", {
            "email": email, "password": password, "business_name": business_name,
        }, ok=(201, 409))
        if status == 409:
            raise ApiFailure(f"{email} already has an account, and this password doesn't match it.")
        print(f"Signed up a new demo account for {email}.")
        _, session = api.call("POST", "/auth/mobile/signin", {"email": email, "password": password})
    api.token = session["token"]
    owned = [m["business_id"] for m in session["session"]["memberships"] if m["role"] == "owner"]
    if len(owned) != 1:
        raise ApiFailure(f"Expected exactly one business owned by {email}; found {len(owned)}.")
    return owned[0]


def existing_orders(api: Api, business: str) -> dict[str, dict]:
    orders: dict[str, dict] = {}
    cursor = None
    while True:
        path = f"/businesses/{business}/orders" + (f"?cursor={cursor}" if cursor else "")
        _, page = api.call("GET", path)
        for order in page["items"]:
            orders[order["public_ref"]] = order
        cursor = page.get("next_cursor")
        if not cursor:
            return orders


def set_cash_settings(api: Api, business: str, today: date) -> None:
    _, current = api.call("GET", f"/businesses/{business}/cash-settings")
    api.call("PATCH", f"/businesses/{business}/cash-settings", {
        "expected_financial_revision": current["financial_revision"],
        "max_advance_bps": MAX_ADVANCE_BPS,
        "records_coverage": {"complete_through": (today + timedelta(days=COVERAGE_DAYS)).isoformat()},
        "opening_cash": {"amount_minor": taka(OPENING_CASH), "as_of_date": today.isoformat(),
                         "source": "Synthetic demo opening balance"},
        "reserve_policy": {"min_reserve_minor": taka(RESERVE), "effective_date": today.isoformat(),
                           "source": "Synthetic demo reserve policy"},
    })


def customer_ids(api: Api, business: str) -> dict[str, str]:
    _, customers = api.call("GET", f"/businesses/{business}/customers")
    ids = {c["name"]: c["id"] for c in customers}
    for name in sorted({order["customer"] for order in ORDERS} - ids.keys()):
        _, created = api.call("POST", f"/businesses/{business}/customers", {"name": name},
                              idempotent=True, ok=(201,))
        ids[name] = created["id"]
    return ids


def create_order(api: Api, business: str, spec: dict, customer: str, today: date) -> dict:
    day = lambda offset: (today + timedelta(days=offset)).isoformat()  # noqa: E731
    cost_day, cost_amount = spec["cost"]
    _, order = api.call("POST", f"/businesses/{business}/orders", {
        "public_ref": spec["ref"],
        "customer_id": customer,
        "order_date": day(0),
        "delivery_date": day(spec["delivery"]),
        "order_value_minor": taka(spec["value"]),
        "payment_terms": {"advance_amount_minor": taka(spec["upfront"]), "remaining_date": day(spec["remaining"])},
        "costs": [{"id": "supplier", "kind": "supplier_payment", "date": day(cost_day),
                   "amount_minor": taka(cost_amount)}],
    }, idempotent=True, ok=(201,))
    return order


def assess(api: Api, business: str, order_id: str) -> dict:
    """Review, confirm and evaluate the order; return the engine's evaluation."""
    base = f"/businesses/{business}/orders/{order_id}"
    _, review = api.call("GET", f"{base}/review")
    blocking = [f["code"] for f in review["findings"] if f["blocking"]]
    if blocking or not review["snapshot_hash"]:
        raise ApiFailure(f"Order {order_id} has blocking findings: {blocking or 'missing cash settings'}")
    if review["order"]["status"] == "draft":
        api.call("POST", f"{base}/confirm", {
            "expected_version": review["version"],
            "expected_input_version": review["input_version"],
            "expected_financial_revision": review["financial_revision"],
            "snapshot_hash": review["snapshot_hash"],
            "acknowledged_warning_codes": [f["code"] for f in review["findings"]],
        }, idempotent=True)
        _, review = api.call("GET", f"{base}/review")
    if review.get("latest_evaluation_id") and not review.get("is_stale"):
        _, evaluation = api.call("GET", f"/businesses/{business}/evaluations/{review['latest_evaluation_id']}")
        return evaluation
    _, operation = api.call("POST", f"{base}/evaluations", {
        "snapshot_id": review["confirmed_snapshot"]["snapshot_id"],
        "expected_version": review["version"],
        "expected_input_version": review["input_version"],
        "expected_financial_revision": review["financial_revision"],
    }, idempotent=True, ok=(200, 201, 202))
    for _ in range(120):
        if operation["status"] not in ("pending", "running"):
            break
        time.sleep(1)
        _, operation = api.call("GET", f"/businesses/{business}/operations/{operation['operation_id']}")
    if operation["status"] != "succeeded":
        raise ApiFailure(f"Assessment of order {order_id} ended as {operation['status']}")
    _, evaluation = api.call("GET", f"/businesses/{business}/evaluations/{operation['evaluation_id']}")
    return evaluation


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="Mobile API base URL, e.g. https://orderfit-api.example")
    parser.add_argument("--email", required=True, help="Demo owner email (created if it doesn't exist)")
    parser.add_argument("--business", default=DATA["business"]["name"], help="Business name for a new account")
    args = parser.parse_args()

    password = os.environ.get("ORDERFIT_SEED_PASSWORD") or getpass.getpass("Demo owner password: ")
    if len(password.encode("utf-8")) < 12:
        parser.error("Use a password of at least 12 characters.")

    api = Api(args.api)
    today = date.today()
    business = sign_in(api, args.email.strip().lower(), password, args.business)
    print(f"Business {business}")

    orders = existing_orders(api, business)
    foreign = sorted(set(orders) - SEED_REFS)
    if foreign:
        print(f"Refusing to seed: this business already has orders the seed didn't create: {foreign}.\n"
              "Use a dedicated demo account.", file=sys.stderr)
        return 2

    if not orders:
        set_cash_settings(api, business, today)
        print(f"Cash settings: opening Tk {OPENING_CASH:,}, reserve Tk {RESERVE:,}, upfront limit {MAX_ADVANCE_BPS // 100}%")
    customers = customer_ids(api, business)

    results = []
    for spec in ORDERS:
        order = orders.get(spec["ref"]) or create_order(api, business, spec, customers[spec["customer"]], today)
        if spec["action"] == "draft" or order["status"] == "accepted":
            results.append((spec, order["status"], None))
            continue
        evaluation = assess(api, business, order["id"])
        summary = evaluation["summary"]
        status = summary.get("status")
        if spec["expect"] and status != spec["expect"]:
            print(f"WARNING {spec['ref']}: engine verdict {status}, expected {spec['expect']}", file=sys.stderr)
        if spec["action"] == "accept":
            if not (summary.get("current_plan") or {}).get("eligible_to_accept"):
                raise ApiFailure(f"{spec['ref']} is not eligible to accept: {status}")
            api.call("POST", f"/businesses/{business}/orders/{order['id']}/accept",
                     {"evaluation_id": evaluation["id"]}, idempotent=True)
            status = "accepted"
        results.append((spec, status, summary))

    print()
    print(f"{'Ref':<6}{'Customer':<20}{'Value':>14}  {'Verdict':<10}{'Above reserve':>15}{'Extra needed':>15}  Demo screen")
    for spec, status, summary in results:
        plan = (summary or {}).get("current_plan") or {}
        headline = plan.get("headline") or {}
        print(f"{spec['ref']:<6}{spec['customer']:<20}{'Tk ' + format(spec['value'], ','):>14}  {status or '-':<10}"
              f"{show(headline.get('above_reserve_minor')):>15}{show(headline.get('extra_cash_needed_minor')):>15}  {spec['note']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ApiFailure as failure:
        print(f"Seed stopped: {failure}", file=sys.stderr)
        sys.exit(1)
