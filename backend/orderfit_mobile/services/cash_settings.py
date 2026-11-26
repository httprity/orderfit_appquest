from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from orderfit_mobile.contracts.cash_settings import (
    CashReserve,
    CashSettingsInput,
    CashSettingsView,
    OpeningCash,
)
from orderfit_mobile.errors import ApiError


def read_cash_settings(db: Connection, business_id: UUID) -> CashSettingsView:
    rows = (
        db.execute(
            text("""
            SELECT b.financial_revision, b.opening_cash_minor, b.opening_cash_date,
                   b.opening_cash_source, r.min_reserve_minor, r.effective_date, r.source
            FROM mobile.business AS b
            LEFT JOIN mobile.reserve_policy AS r ON r.business_id = b.id AND r.is_active
            WHERE b.id = :business
            LIMIT 2
        """),
            {"business": business_id},
        )
        .mappings()
        .all()
    )
    row = rows[0]
    opening = None
    if (
        row["opening_cash_minor"] is not None
        and row["opening_cash_date"] is not None
        and (row["opening_cash_source"] or "").strip()
    ):
        opening = OpeningCash(
            amount_minor=str(row["opening_cash_minor"]),
            as_of_date=row["opening_cash_date"],
            source=row["opening_cash_source"],
        )
    reserve = None
    if len(rows) == 1 and row["min_reserve_minor"] is not None and row["source"].strip():
        reserve = CashReserve(
            min_reserve_minor=str(row["min_reserve_minor"]),
            effective_date=row["effective_date"],
            source=row["source"],
        )
    return CashSettingsView(
        financial_revision=row["financial_revision"], opening_cash=opening, reserve_policy=reserve
    )


def save_cash_settings(
    db: Connection, business_id: UUID, settings: CashSettingsInput, expected_revision: int
) -> CashSettingsView:
    params = {"business": business_id}
    revision = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        params,
    ).scalar_one()
    if revision != expected_revision:
        raise ApiError(
            409, "STALE_CASH_SETTINGS", "Business financial inputs changed. Reload settings."
        )

    current = read_cash_settings(db, business_id).model_dump()
    opening = settings.opening_cash
    if opening is not None and opening.model_dump() != current["opening_cash"]:
        db.execute(
            text("""
                UPDATE mobile.business
                SET opening_cash_minor = :amount, opening_cash_date = :day,
                    opening_cash_source = :source
                WHERE id = :business
            """),
            params
            | {
                "amount": int(opening.amount_minor),
                "day": opening.as_of_date,
                "source": opening.source,
            },
        )
    reserve = settings.reserve_policy
    if reserve is not None and reserve.model_dump() != current["reserve_policy"]:
        db.execute(
            text(
                "UPDATE mobile.reserve_policy SET is_active = false "
                "WHERE business_id = :business AND is_active"
            ),
            params,
        )
        db.execute(
            text("""
                INSERT INTO mobile.reserve_policy
                    (id, business_id, revision, min_reserve_minor, effective_date, source)
                SELECT :id, :business, COALESCE(MAX(revision), 0) + 1, :amount, :day, :source
                FROM mobile.reserve_policy WHERE business_id = :business
            """),
            params
            | {
                "id": uuid4(),
                "amount": int(reserve.min_reserve_minor),
                "day": reserve.effective_date,
                "source": reserve.source,
            },
        )
    return read_cash_settings(db, business_id)
