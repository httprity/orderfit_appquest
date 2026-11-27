from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, model_validator

from orderfit_mobile.contracts.cash_entries import CashDate
from orderfit_mobile.contracts.orders import CalendarDate, MinorUnits, NonnegativeMinorUnits
from orderfit_mobile.contracts.settlements import OptionalRef
from orderfit_mobile.engine.models import MAX_MONEY_ABS

ChequeStatus = Literal["received", "deposited", "cleared", "dishonoured"]


def engine_amount(value: str) -> str:
    if int(value) > MAX_MONEY_ABS:
        raise ValueError("Amount is outside the supported evaluation range")
    return value


ChequeAmount = Annotated[MinorUnits, AfterValidator(engine_amount)]


class RecordCheque(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_minor: ChequeAmount
    effective_date: CashDate
    reference: OptionalRef


class ChequeFee(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_minor: ChequeAmount
    effective_date: CashDate
    reference: OptionalRef


class TransitionCheque(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["deposited", "cleared", "dishonoured"]
    effective_date: CashDate
    reference: OptionalRef | None = None
    fee: ChequeFee | None = None

    @model_validator(mode="after")
    def require_fee_evidence(self):
        if self.fee and (
            self.status != "dishonoured" or self.fee.effective_date < self.effective_date
        ):
            raise ValueError("A fee requires dated dishonour evidence on or after the return date.")
        return self


class ReconcileCheque(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: OptionalRef | None = None


class ChequeTransitionView(BaseModel):
    id: UUID
    status: ChequeStatus
    effective_date: CalendarDate
    reference: str | None
    cash_posting_id: UUID | None
    fee_posting_id: UUID | None
    allocated_minor: NonnegativeMinorUnits
    reconciliation_minor: NonnegativeMinorUnits
    post_cancellation_reconciliation_required: bool = False
    reconciled_at: datetime | None = None
    reconciled_by: UUID | None = None
    reconciliation_note: str | None = None
    created_by: UUID
    created_at: datetime


class ChequeView(BaseModel):
    id: UUID
    obligation_id: UUID
    amount_minor: MinorUnits
    reference: str
    status: ChequeStatus
    reconciliation_required: bool = False
    reconciled_at: datetime | None = None
    reconciled_by: UUID | None = None
    reconciliation_note: str | None = None
    history: list[ChequeTransitionView]
