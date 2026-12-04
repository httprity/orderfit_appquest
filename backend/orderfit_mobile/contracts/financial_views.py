from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, StringConstraints

from orderfit_mobile.engine.integration import (
    FinancialSummary,
    MinimumAdvanceView,
    PlanFigures,
    ScenarioFigures,
)
from orderfit_mobile.engine.models import PlanCashEvent, PolicyViolation


def _minor_units(value: object) -> object:
    return str(value) if type(value) is int else value


# Projections and comparisons can exceed the bounds of a single input amount.
ExactMinor = Annotated[
    str, StringConstraints(pattern=r"^-?(0|[1-9][0-9]*)$"), BeforeValidator(_minor_units)
]


class ScenarioFiguresResponse(ScenarioFigures):
    lowest_cash_minor: ExactMinor
    above_reserve_minor: ExactMinor
    extra_cash_needed_minor: ExactMinor
    final_cash_minor: ExactMinor


class PlanCashEventResponse(PlanCashEvent):
    amount_minor: ExactMinor


class MonetaryPolicyViolationResponse(PolicyViolation):
    unit: Literal["minor"]
    limit: ExactMinor
    actual: ExactMinor


class DaysPolicyViolationResponse(PolicyViolation):
    unit: Literal["days"]


class PlanFiguresResponse(PlanFigures):
    headline: ScenarioFiguresResponse
    scenarios: list[ScenarioFiguresResponse]
    order_value_minor: ExactMinor
    discount_minor: ExactMinor
    net_value_minor: ExactMinor
    advance_minor: ExactMinor
    remaining_minor: ExactMinor
    supplier_charges_minor: ExactMinor
    supplier_surcharge_minor: ExactMinor
    financing_minor: ExactMinor
    total_repayment_minor: ExactMinor
    net_profit_minor: ExactMinor
    financing_cost_minor: ExactMinor
    policy_violations: list[Annotated[
        MonetaryPolicyViolationResponse | DaysPolicyViolationResponse, Field(discriminator="unit")
    ]]
    cash_schedule: list[PlanCashEventResponse]


class MinimumAdvanceResponse(MinimumAdvanceView):
    policy_limit_minor: ExactMinor | None
    within_policy_minor: ExactMinor | None
    financial_minor: ExactMinor | None
    net_value_minor: ExactMinor
    received_minor: ExactMinor


class FinancialSummaryResponse(FinancialSummary):
    current_plan: PlanFiguresResponse | None
    recommended_plan: PlanFiguresResponse | None
    minimum_advance: MinimumAdvanceResponse | None
