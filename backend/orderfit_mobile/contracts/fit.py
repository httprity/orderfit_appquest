from typing import Literal

from pydantic import BaseModel, Field

from orderfit_mobile.contracts.confirmed_context import ConfirmedContextRequest
from orderfit_mobile.contracts.financial_views import (
    ExactMinor,
    FinancialSummaryResponse,
    MinimumAdvanceResponse,
)
from orderfit_mobile.contracts.orders import CalendarDate
from orderfit_mobile.engine.fitting import FitRequest, FitResponse, PlanComparison
from orderfit_mobile.engine.models import BusinessPolicy


class ExactFitRequest(FitRequest):
    mode: Literal["preview", "minimum_advance"] = "preview"


class FitPreviewRequest(ConfirmedContextRequest):
    request: ExactFitRequest


class FitComparisonResponse(PlanComparison):
    saved_lowest_cash_minor: ExactMinor
    plan_lowest_cash_minor: ExactMinor
    lowest_cash_change_minor: ExactMinor
    saved_above_reserve_minor: ExactMinor
    plan_above_reserve_minor: ExactMinor
    saved_extra_cash_needed_minor: ExactMinor
    plan_extra_cash_needed_minor: ExactMinor
    saved_net_profit_minor: ExactMinor
    plan_net_profit_minor: ExactMinor
    net_profit_change_minor: ExactMinor


class FitPolicyResponse(BusinessPolicy):
    reserve_buffer_minor: ExactMinor | None = None


class FitSeriesPointResponse(BaseModel):
    date: CalendarDate
    trough_minor: ExactMinor
    close_minor: ExactMinor
    reserve_minor: ExactMinor
    floor_minor: ExactMinor


class FitPreviewResponse(FitResponse):
    mode: Literal["preview", "minimum_advance"]
    currency: Literal["BDT"] = "BDT"
    forecast_reference_date: CalendarDate = Field(strict=False)
    policy: FitPolicyResponse
    saved: FinancialSummaryResponse
    result: FinancialSummaryResponse | None
    minimum_advance: MinimumAdvanceResponse | None
    comparisons: list[FitComparisonResponse]
    discovery: None = None
    series: dict[str, list[FitSeriesPointResponse]] = {}
