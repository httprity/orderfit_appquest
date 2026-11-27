from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

from orderfit_mobile.contracts.orders import CalendarDate, MinorUnits, NonnegativeMinorUnits
from orderfit_mobile.contracts.settlements import CashDate

CancellationEvidence = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=500, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]


class CancellationCostStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    obligation_id: UUID
    status: Literal["committed", "avoided"]


class RecordOrderCancellation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: Annotated[StrictInt, Field(ge=1)]
    expected_financial_revision: Annotated[StrictInt, Field(ge=1)]
    cancellation_date: CashDate
    evidence: CancellationEvidence
    cost_statuses: list[CancellationCostStatus] = Field(default_factory=list, max_length=20)
    unrecovered_spend: Literal["open", "partly_written_off", "written_off"] = "open"
    written_off_amount_minor: NonnegativeMinorUnits | None = None


class CancellationObligationStatusView(BaseModel):
    obligation_id: UUID
    direction: Literal["in", "out"]
    status: Literal["settled", "unpaid", "committed", "avoided"]
    original_amount_minor: MinorUnits
    settled_minor: NonnegativeMinorUnits
    cancelled_minor: NonnegativeMinorUnits
    remaining_minor: NonnegativeMinorUnits


class PendingCancellationChequeView(BaseModel):
    cheque_id: UUID
    obligation_id: UUID
    reference: str
    amount_minor: MinorUnits
    status: Literal["received", "deposited"]
    effective_date: CalendarDate


class OrderCancellationView(BaseModel):
    id: UUID
    business_id: UUID
    order_id: UUID
    revision: int
    cancellation_date: CalendarDate
    evidence: str
    correction_reason: str | None = None
    advance_outcome: Literal["retained", "refunded"]
    unrecovered_spend: Literal["open", "partly_written_off", "written_off"]
    written_off_amount_minor: NonnegativeMinorUnits | None = None
    statuses: list[CancellationObligationStatusView]
    pending_cheques: list[PendingCancellationChequeView] = Field(default_factory=list)
    recorded_by: UUID
    recorded_at: datetime
    financial_revision: int
    order_version: int
