from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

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
    superseded_by_reason: str | None = None


class CashObligationPage(BaseModel):
    items: list[CashObligationView]
    next_cursor: UUID | None


class RecordCashPosting(RecordUnallocatedCash):
    effective_date: CashDate
    reference: OptionalRef


class ReverseCashPosting(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective_date: CashDate
    reason: CorrectionReason
    reference: OptionalRef

class RecordObligationDateRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: Annotated[int, Field(strict=True, ge=0, lt=2_147_483_647)]
    expected_date: CashDate
    reason: CorrectionReason


class ObligationDateRevisionView(BaseModel):
    obligation_id: UUID
    revision: int
    expected_date: CashDate
    reason: str
    created_by: UUID
    created_at: datetime
