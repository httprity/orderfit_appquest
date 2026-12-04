from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Connection, text

from orderfit_mobile.contracts.cash_forecast import (
    BlockedCashForecast,
    CalculatedCashForecast,
    CashForecastView,
)
from orderfit_mobile.engine.forecast import ProjectedForecastInput, forecast_projection
from orderfit_mobile.engine.ledger import LedgerIssue
from orderfit_mobile.engine.models import BaselineCoverage
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services import obligation_forecast
from orderfit_mobile.services.baseline_events import baseline_events, baseline_stresses
from orderfit_mobile.services.business_cash_projection import project_business_cash


def read_cash_forecast(db: Connection, business_id: UUID, days: int) -> CashForecastView:
    today = obligation_forecast.cash_reference_date()
    # READ COMMITTED can observe a writer between projection reads. The financial revision
    # is monotonic and updated by the same transactions as their business cash records.
    for _ in range(3):
        projection = project_business_cash(db, business_id, today, today=today)
        revision = db.execute(
            text("SELECT financial_revision FROM mobile.business WHERE id = :business"),
            {"business": business_id},
        ).scalar_one()
        if revision == projection.financial_revision:
            break
    else:
        raise ApiError(409, "CASH_FORECAST_CHANGED", "Cash records changed. Refresh the forecast.")

    scope = {"financial_revision": revision, "currency": projection.currency, "as_of": today}
    opening = projection.opening_cash
    reserve = projection.reserve_policy
    blocking = [f.code for f in projection.findings if f.blocking]
    if opening is not None and opening.as_of_date > today:
        blocking.append("OPENING_CASH_AFTER_FORECAST_DATE")
    if reserve is not None and reserve.effective_date > today:
        blocking.append("RESERVE_POLICY_AFTER_FORECAST_DATE")
    if blocking or opening is None or reserve is None:
        return BlockedCashForecast(**scope, reason_codes=blocking)

    complete_through = projection.records_coverage.complete_through
    try:
        events = baseline_events(
            [ob.model_dump(mode="json") for ob in projection.obligations],
            [posting.model_dump(mode="json") for posting in projection.cash_postings],
            [event.model_dump(mode="json") for event in projection.cheque_events],
        )
        reconciled = projection.opening_reconciliation
        result = forecast_projection(ProjectedForecastInput(
            as_of=today,
            balance_date=opening.as_of_date,
            opening_balance_minor=int(
                reconciled.engine_amount_minor if reconciled else opening.amount_minor
            ),
            currency=projection.currency,
            baseline_events=events,
            baseline_coverage=(
                BaselineCoverage(complete_through=complete_through) if complete_through else None
            ),
            known_cancellations=projection.known_cancellations or None,
            known_dishonours=projection.known_dishonours or None,
            reserve_minor=int(reserve.min_reserve_minor),
            policy=projection.policy,
            scenarios=baseline_stresses(),
            days=days,
            issues=[
                LedgerIssue(code=f.code, severity="warning", message=f.message)
                for f in projection.findings
            ],
        ))
    except ValidationError:
        return BlockedCashForecast(**scope, reason_codes=["UNSUPPORTED_CASH_PROJECTION"])

    if result.status == "blocked_data_conflict":
        return BlockedCashForecast(**scope, reason_codes=result.reason_codes)
    return CalculatedCashForecast.model_validate(result.model_dump() | scope)
