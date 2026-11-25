import re
from datetime import date, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

MinorUnits = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{0,17}$")]


def validate_date(value: object) -> object:
    if type(value) is date or (
        isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)
    ):
        return value
    raise ValueError("Use YYYY-MM-DD")


CalendarDate = Annotated[date, BeforeValidator(validate_date)]


class SupplierCost(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_minor: MinorUnits
    event_date: CalendarDate


class CreateOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    public_ref: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=64, pattern=r"^[^\x00-\x1f\x7f]+$"
        ),
    ]
    customer_id: UUID
    order_date: CalendarDate
    delivery_date: CalendarDate
    payment_days: Annotated[int, Field(strict=True, ge=0, le=999)]
    order_value_minor: MinorUnits
    supplier_cost: SupplierCost | None = None

    @model_validator(mode="after")
    def validate_timeline(self) -> "CreateOrder":
        if self.delivery_date < self.order_date:
            raise ValueError("Delivery precedes the order")
        if self.supplier_cost is not None and self.supplier_cost.event_date < self.order_date:
            raise ValueError("Supplier cost precedes the order")
        if self.order_date > date.max - timedelta(days=self.payment_days):
            raise ValueError("Payment date is outside the supported range")
        return self


class OrderView(CreateOrder):
    id: UUID
    business_id: UUID
    currency: Literal["BDT"] = "BDT"
    status: Literal["draft"] = "draft"


class OrderPage(BaseModel):
    items: list[OrderView]
    next_cursor: UUID | None


class CustomerView(BaseModel):
    id: UUID
    name: str
