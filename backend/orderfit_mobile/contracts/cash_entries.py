from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from orderfit_mobile.contracts.orders import CalendarDate, MinorUnits
from orderfit_mobile.contracts.settlements import (
    CorrectionReason,
    OptionalNote,
    OptionalRef,
    RecordUnallocatedCash,
)


class RecordCashObligation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    direction: Literal["in", "out"]
    amount_minor: MinorUnits
    due_date: CalendarDate
    description: OptionalNote
    source: OptionalRef


class CorrectCashObligation(RecordCashObligation):
    reason: CorrectionReason


class CashObligationView(RecordCashObligation):
    id: UUID
    business_id: UUID
    corrects_obligation_id: UUID | None
    superseded_by_id: UUID | None
    correction_reason: str | None
    recorded_by: UUID
    recorded_at: datetime


class RecordCashPosting(RecordUnallocatedCash):
    reference: OptionalRef


class ReverseCashPosting(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective_date: CalendarDate
    reason: CorrectionReason
    reference: OptionalRef
