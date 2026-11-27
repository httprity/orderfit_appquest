from datetime import date, datetime, timedelta, timezone

from orderfit_mobile.contracts.orders import ObligationForecastStatus
from orderfit_mobile.errors import ApiError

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


def validate_actual_cash_date(effective_date: date, today: date | None = None) -> None:
    """Reject actual cash dates after Bangladesh business today."""
    ref = cash_reference_date() if today is None else today
    if effective_date > ref:
        raise ApiError(
            422,
            "FUTURE_CASH_DATE",
            f"Actual cash date cannot be after Bangladesh business today ({ref.isoformat()}).",
        )


def review_forecast_reference(order_date: date) -> date:
    return max(cash_reference_date(), order_date)


def _has_legacy_accepted_receivable_certainty(ob: dict) -> bool:
    if ob.get("direction") != "in" or ob.get("source") != "Accepted order":
        return False
    if ob.get("certainty", "confirmed") == "expected":
        return False
    forecast_date = ob.get("forecast_date", ob.get("event_date"))
    forecast_amount = int(ob.get("forecast_amount_minor") or ob["amount_minor"])
    return forecast_date is not None and forecast_amount > 0


def snapshot_forecast_is_current(payload: dict, reference: date | None = None) -> bool:
    if any(_has_legacy_accepted_receivable_certainty(ob) for ob in payload.get("obligations", [])):
        return False
    if reference is None:
        reference = review_forecast_reference(date.fromisoformat(payload["order"]["order_date"]))
    recorded = payload.get("forecast_reference_date")
    if recorded is None:
        # Older snapshots forecasted from the order date.
        return reference.isoformat() == payload["order"]["order_date"]
    current = reference.isoformat()
    # An unscheduled receivable cannot become forecastable just by waiting.
    # Scheduled cash can change after its date passes, including immediate payables.
    return current >= recorded and all(
        ob["forecast_date"] is None or ob["forecast_date"] >= current
        for ob in payload["obligations"]
    )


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
