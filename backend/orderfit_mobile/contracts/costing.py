"""Owner-reviewed quote: foreign minor units and foreign units per BDT."""

from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from orderfit_mobile.engine.models import MAX_MONEY_ABS
from orderfit_mobile.sectors import SECTORS

Amount = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{0,17}$")]
NonnegativeAmount = Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,17})$")]


class PackagingItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    units: Annotated[int, Field(strict=True, ge=0, le=99999999)]
    unit_minor: NonnegativeAmount


class PackagingItems(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: Annotated[list[PackagingItem], Field(min_length=1, max_length=100)]

    def amount_minor(self) -> int:
        return sum(row.units * int(row.unit_minor) for row in self.items)

    @model_validator(mode="after")
    def validate_items(self):
        if len({row.name for row in self.items}) != len(self.items):
            raise ValueError("Each packaging item can be entered once")
        if self.amount_minor() > MAX_MONEY_ABS:
            raise ValueError("Packaging estimate exceeds the supported amount")
        return self

    def validate_sector(self, sector: str) -> None:
        names = {item["name"] for item in SECTORS[sector]["packaging"]}
        if any(row.name not in names for row in self.items):
            raise ValueError("Packaging item is unavailable for this business sector")


class PackagingCost(PackagingItems):
    other_supplier_minor: NonnegativeAmount

    @model_validator(mode="after")
    def validate_supplier_total(self):
        if self.amount_minor() + int(self.other_supplier_minor) > MAX_MONEY_ABS:
            raise ValueError("Supplier cost exceeds the supported amount")
        return self


class PackagingEstimate(BaseModel):
    amount_minor: NonnegativeAmount


class Quote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    currency: Literal["USD", "EUR", "GBP", "INR", "CNY"]
    original_minor: Amount
    units_per_bdt: Annotated[
        str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,6})(\.[0-9]{1,15})?$")
    ]
    updated_at: AwareDatetime

    def base_minor(self, change_bps: int = 0) -> int:
        rate = Decimal(self.units_per_bdt)
        if rate <= 0:
            raise ValueError("Exchange rate must be positive")
        with localcontext() as ctx:
            ctx.prec = 55
            value = Decimal(self.original_minor) * (10000 + change_bps) / (rate * 10000)
            return int(value.to_integral_value(rounding=ROUND_HALF_UP))


class Costing(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revenue_fx: Quote | None = None
    cost_fx: Quote | None = None
    fabric_minor: Amount | None = None
    quantity: Annotated[int, Field(strict=True, ge=1, le=100000000)] | None = None
    packaging: PackagingCost | None = Field(default=None, exclude_if=lambda v: v is None)
