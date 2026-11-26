from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict

from orderfit_mobile.contracts.orders import CalendarDate, MinorUnits
from orderfit_mobile.contracts.settlements import (
    CorrectionReason,
    OptionalNote,
    OptionalRef,
    RecordUnallocatedCash,
)
from orderfit_mobile.engine.models import business_date

CashDate = Annotated[CalendarDate, AfterValidator(business_date)]


class RecordCashObligation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    direction: Literal["in", "out"]
    amount_minor: MinorUnits
    due_date: CashDate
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
    effective_date: CashDate
    reference: OptionalRef


class ReverseCashPosting(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective_date: CashDate
    reason: CorrectionReason
    reference: OptionalRef
