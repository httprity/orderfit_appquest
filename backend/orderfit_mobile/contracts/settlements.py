from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from orderfit_mobile.contracts.orders import (
    CalendarDate,
    MinorUnits,
    NonnegativeMinorUnits,
    ObligationForecastStatus,
)
from orderfit_mobile.engine.models import business_date

CashDate = Annotated[CalendarDate, AfterValidator(business_date)]

PostingKind = Literal[
    "settlement",
    "unallocated",
    "cash_entry",
    "cheque_clearance",
    "cheque_return",
    "cheque_fee",
    "cancellation_flow",
]
OptionalRef = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
OptionalNote = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=240, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
CorrectionReason = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=240, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]


class CashPostingView(BaseModel):
    id: UUID
    business_id: UUID
    kind: PostingKind
    direction: Literal["in", "out"]
    amount_minor: MinorUnits
    effective_date: CalendarDate
    reference: str | None = None
    note: str | None = None
    corrects_posting_id: UUID | None = None
    correction_reason: str | None = None
    replacement_cheque_id: UUID | None = None
    cancellation_flow_id: UUID | None = None
    reconciliation_minor: NonnegativeMinorUnits | None = None
    created_by: UUID
    created_at: datetime


class CashPostingSearchView(CashPostingView):
    reversed: bool


class CashPostingPage(BaseModel):
    items: list[CashPostingSearchView]
    next_cursor: UUID | None


class SettlementView(BaseModel):
    id: UUID
    business_id: UUID
    obligation_id: UUID
    cash_posting_id: UUID
    cash_posting_kind: PostingKind | None = None
    delta_minor: str
    effective_date: CalendarDate
    corrects_settlement_id: UUID | None = None
    reason: str | None = None
    created_by: UUID
    created_at: datetime


class ObligationSummaryView(BaseModel):
    id: UUID
    business_id: UUID
    direction: Literal["in", "out"]
    original_amount_minor: MinorUnits
    settled_minor: NonnegativeMinorUnits
    remaining_minor: NonnegativeMinorUnits
    due_date: CalendarDate
    description: str
    source: str
    accepted_order_id: UUID | None = None
    status: Literal["open", "partial", "settled", "cancelled", "avoided"]
    cancelled_minor: NonnegativeMinorUnits = "0"
    cancellation_status: Literal["cancelled", "committed", "avoided"] | None = None
    settlements: list[SettlementView]
    expected_date: CalendarDate | None = None
    date_revision: int = 0
    forecast_reference_date: CalendarDate | None = None
    forecast_date: CalendarDate | None = None
    forecast_status: ObligationForecastStatus | None = None


class ObligationSummaryPage(BaseModel):
    items: list[ObligationSummaryView]
    next_cursor: UUID | None


class RecordSettlement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_minor: MinorUnits
    effective_date: CashDate
    reference: OptionalRef | None = None
    note: OptionalNote | None = None


class RecordUnallocatedCash(BaseModel):
    model_config = ConfigDict(extra="forbid")

    direction: Literal["in", "out"]
    amount_minor: MinorUnits
    effective_date: CashDate
    reference: OptionalRef | None = None
    note: OptionalNote | None = None


class CorrectSettlement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    corrected_amount_minor: NonnegativeMinorUnits
    effective_date: CashDate
    reason: CorrectionReason
    reference: OptionalRef | None = None
    note: OptionalNote | None = None


class SettlementReceiptView(BaseModel):
    settlement: SettlementView
    cash_posting: CashPostingView
    obligation: ObligationSummaryView

class ReplacementPaymentView(BaseModel):
    settlement: SettlementView | None
    cash_posting: CashPostingView
    reconciliation_minor: NonnegativeMinorUnits
