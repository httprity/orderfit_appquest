"""Provision synthetic data on a separately authorized mobile database."""

import argparse
import os
from datetime import date, timedelta
from getpass import getpass
from uuid import uuid4

from sqlalchemy import create_engine, text

from orderfit_mobile.services.identity import PASSWORDS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email", help="A synthetic email address under example.com")
    parser.add_argument("business", help="A synthetic business name")
    args = parser.parse_args()
    email = args.email.strip().lower()
    if not email.endswith("@example.com") or not 3 <= len(email) <= 254:
        parser.error("Use a synthetic email address under example.com")
    password = getpass("Demo password: ")
    if not 12 <= len(password.encode("utf-8")) <= 1024:
        parser.error("Use a password of 12–1024 bytes")

    engine = create_engine(os.environ["ORDERFIT_MOBILE_MIGRATION_URL"], hide_parameters=True)
    user_id, business_id, customer_id = uuid4(), uuid4(), uuid4()
    try:
        with engine.begin() as db:
            db.execute(
                text("""
                INSERT INTO mobile.app_user (id, email, password_hash)
                VALUES (:id, :email, :password_hash)
            """),
                {"id": user_id, "email": email, "password_hash": PASSWORDS.hash(password)},
            )
            db.execute(
                text("""
                INSERT INTO mobile.business (
                    id, name, opening_cash_minor, opening_cash_date, opening_cash_source
                ) VALUES (
                    :id, :name, 450000000, :today, 'Synthetic opening ledger'
                )
            """),
                {
                    "id": business_id,
                    "name": args.business,
                    "today": date.today(),
                },
            )
            db.execute(
                text("""
                INSERT INTO mobile.reserve_policy (
                    id, business_id, revision, min_reserve_minor, effective_date, source
                ) VALUES (
                    :id, :business, 1, 100000000, :today, 'Synthetic owner reserve policy'
                )
            """),
                {"id": uuid4(), "business": business_id, "today": date.today()},
            )
            db.execute(
                text("""
                INSERT INTO mobile.obligation (
                    id, business_id, revision, direction, amount_minor,
                    event_date, description, source
                ) VALUES
                    (
                        :in_id, :business, 1, 'in', 120000000,
                        :in_date, 'Confirmed buyer receivable', 'Synthetic receivable'
                    ),
                    (
                        :out_id, :business, 1, 'out', 75000000,
                        :out_date, 'Scheduled supplier payment', 'Synthetic payable'
                    )
            """),
                {
                    "in_id": uuid4(),
                    "out_id": uuid4(),
                    "business": business_id,
                    "in_date": date.today() + timedelta(days=7),
                    "out_date": date.today() + timedelta(days=14),
                },
            )
            db.execute(
                text("""
                INSERT INTO mobile.membership (user_id, business_id, role)
                VALUES (:user, :business, 'owner')
            """),
                {"user": user_id, "business": business_id},
            )
            db.execute(
                text("""
                INSERT INTO mobile.customer (id, business_id, name)
                VALUES (:id, :business, 'Demo customer')
            """),
                {"id": customer_id, "business": business_id},
            )
    finally:
        engine.dispose()
    print(f"Provisioned synthetic business {business_id} and customer {customer_id}.")


if __name__ == "__main__":
    main()
