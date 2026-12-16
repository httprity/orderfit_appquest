"""Production path: a database at 0041 (SMS branch) upgrades to 0042 by name.

0042_merge_mobile_heads joins 0039 and 0041. Upgrading from 0041 must add the
owner subscription-check objects from 0037-0039 and keep one two-argument
applink_note_unregistered function.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_mobile_postgres import (
    mobile_database_at_revision,
    requires_postgres,
    upgrade_mobile_database,
)

from orderfit_mobile.api.main import create_app
from orderfit_mobile.config import Settings

pytestmark = requires_postgres

CHECK_OBJECTS = """
    SELECT to_regclass('mobile.applink_subscription_check') IS NOT NULL,
           to_regclass('mobile.applink_check_window') IS NOT NULL,
           to_regprocedure(
               'mobile.applink_link_verified_subscription(uuid, uuid, text, text, text, text)'
           ) IS NOT NULL
"""
NOTE_OVERLOADS = """
    SELECT pg_get_function_identity_arguments(p.oid)
      FROM pg_proc AS p JOIN pg_namespace AS n ON n.oid = p.pronamespace
     WHERE n.nspname = 'mobile' AND p.proname = 'applink_note_unregistered'
"""


@pytest.mark.parametrize(
    "start", ["0041_mobile_carrier_stop", "0039_mobile_unregistered_local"]
)
def test_branch_upgrades_to_merge(start):
    with mobile_database_at_revision(start) as (admin, _runtime):
        with admin.connect() as db:
            before = tuple(db.execute(text(CHECK_OBJECTS)).one())
        expected_before = (False, False, False) if start.startswith("0041") else (True,) * 3
        assert before == expected_before

        upgrade_mobile_database(
            admin.url.render_as_string(hide_password=False), "0042_merge_mobile_heads"
        )
        with admin.connect() as db:
            assert tuple(db.execute(text(CHECK_OBJECTS)).one()) == (True, True, True)
            overloads = [row[0] for row in db.execute(text(NOTE_OVERLOADS))]
            assert overloads == ["p_subscriber text, p_stamp text"]
            assert db.execute(text("SELECT version_num FROM alembic_version")).scalars().all() == [
                "0042_merge_mobile_heads"
            ]
            assert db.execute(
                text("""
                    SELECT has_table_privilege(
                        'mobile_runtime', 'mobile.applink_subscription_check', 'INSERT'
                    )
                """)
            ).scalar_one()


def test_readiness_requires_the_current_register_and_recovery_schema():
    with mobile_database_at_revision("0042_merge_mobile_heads") as (admin, runtime):
        with TestClient(create_app(Settings(database_url=runtime))) as client:
            assert client.get("/health").status_code == 200
            assert client.get("/ready").status_code == 503
            upgrade_mobile_database(
                admin.url.render_as_string(hide_password=False), "0044_mobile_account_recovery"
            )
            assert client.get("/ready").status_code == 200
