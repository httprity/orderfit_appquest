from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

# Aggregate cash can exceed JavaScript's exact integer range.
MinorAmount = Annotated[str, BeforeValidator(str)]


class CashForecastDay(BaseModel):
    date: date
    opening_minor: MinorAmount
    inflow_minor: MinorAmount
    outflow_minor: MinorAmount
    trough_minor: MinorAmount
    closing_minor: MinorAmount
    below_reserve: bool


class CashForecastScenario(BaseModel):
    scenario: Literal["base", "downside", "severe"]
    label: Literal["Normal", "Downside", "Severe"]
    days: list[CashForecastDay]
    lowest_cash_minor: MinorAmount
    lowest_cash_date: date
    days_below_reserve: int
    first_reserve_breach: date | None
    max_gap_below_reserve_minor: MinorAmount
    closing_minor: MinorAmount


class CashForecastScope(BaseModel):
    financial_revision: int
    currency: str
    as_of: date
    reason_codes: list[str]


class CalculatedCashForecast(CashForecastScope):
    status: Literal["calculated"]
    horizon_end: date
    cash_on_hand_minor: MinorAmount
    reserve_minor: MinorAmount
    available_above_reserve_minor: MinorAmount
    buffer_minor: MinorAmount | None
    available_above_buffer_minor: MinorAmount | None
    claim_status: Literal["final", "qualified", "withheld"]
    outlook: Literal[
        "no_breach_projected", "no_breach_in_recorded_data",
        "reserve_breach_projected", "below_reserve_now",
    ]
    scenarios: list[CashForecastScenario]


class BlockedCashForecast(CashForecastScope):
    status: Literal["blocked_data_conflict"] = "blocked_data_conflict"


CashForecastView = Annotated[
    CalculatedCashForecast | BlockedCashForecast, Field(discriminator="status")
]
