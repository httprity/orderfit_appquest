"""Provision synthetic data on a separately authorized mobile database."""

import argparse
import os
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
                text("INSERT INTO mobile.business (id, name) VALUES (:id, :name)"),
                {
                    "id": business_id,
                    "name": args.business,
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
