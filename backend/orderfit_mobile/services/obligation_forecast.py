from datetime import date, datetime, timedelta, timezone

from orderfit_mobile.contracts.orders import ObligationForecastStatus

LATEST_OBLIGATION_DATE = """
    LEFT JOIN LATERAL (
        SELECT revision, expected_date, created_at
        FROM mobile.obligation_date_revision AS r
        WHERE r.business_id = o.business_id AND r.obligation_id = o.id
        ORDER BY revision DESC LIMIT 1
    ) AS dates ON true
"""


def cash_reference_date() -> date:
    # OrderFit's BDT cash ledger uses Bangladesh calendar dates (UTC+06:00).
    return datetime.now(timezone(timedelta(hours=6))).date()


def obligation_forecast(
    reference: date, due: date, expected: date | None, direction: str
) -> tuple[date | None, ObligationForecastStatus]:
    if expected is not None and expected >= reference:
        return expected, "revised"
    if due >= reference:
        return due, "original"
    if direction == "out":
        return reference, "immediate"
    return None, "unscheduled"
