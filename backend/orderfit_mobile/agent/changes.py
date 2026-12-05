"""What-if changes the mobile pipeline can represent exactly, and how they are applied.

A change is applied to a deep copy of the confirmed snapshot payload, the same document
``services.evaluations.compute_order_evaluation`` evaluates, so a what-if uses the single
confirmed-input pipeline and the single engine. Only the fields below can change; the
business, order identity, opening cash, cash postings and cheque facts never do.

| kind | snapshot field | meaning |
|---|---|---|
| customer_delay_days | order.payment_days += n | the customer pays n days later than agreed |
| payment_days | order.payment_days = n | the customer pays n days after the order date |
| deposit_pct | none (selects an evaluated option) | look at the plan with this customer advance |
| cost_change_bps | order.supplier_cost.amount_minor | supplier cost up (+) or down (-) |
| supplier_cost_minor | order.supplier_cost.amount_minor | supplier cost set to an amount |
| supplier_extension_days | order.supplier_cost.event_date += n | supplier paid n days later |
| reserve_minor | reserve_policy.min_reserve_minor | safety reserve set to an amount |
| reserve_change_bps | reserve_policy.min_reserve_minor | safety reserve up (+) or down (-) |
| order_value_minor | order.order_value_minor | order value set to an amount |
| order_value_change_bps | order.order_value_minor | order value up (+) or down (-) |
| receivables_delay_days | incoming obligations' dates += n | other customers pay n days late |
"""

from __future__ import annotations

import copy
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from orderfit_mobile.contracts.costing import PackagingCost, Quote
from orderfit_mobile.contracts.orders import CreateOrder
from orderfit_mobile.engine.models import MAX_PAYMENT_DAYS
from orderfit_mobile.engine.money import apply_bps

ChangeKind = Literal[
    "customer_delay_days",
    "fabric_price_bps",
    "quantity_bps",
    "exchange_rate_bps",
    "wastage_bps",
    "payment_days",
    "deposit_pct",
    "cost_change_bps",
    "supplier_cost_minor",
    "supplier_extension_days",
    "reserve_minor",
    "reserve_change_bps",
    "order_value_minor",
    "order_value_change_bps",
    "receivables_delay_days",
]
# Mirrors the deposit grid in services/evaluations.py (a drift test guards it).
DEPOSIT_GRID = (0, 10, 20, 25, 30, 40, 50)
DAY_KINDS = {
    "customer_delay_days",
    "payment_days",
    "supplier_extension_days",
    "receivables_delay_days",
}
APPAREL_CHANGES = {
    "fabric_price_bps": "Fabric price",
    "quantity_bps": "Order quantity (constant unit revenue and supplier cost)",
    "exchange_rate_bps": "BDT per foreign unit on recorded exposures",
    "wastage_bps": "Extra fabric for wastage",
}
BPS_KINDS = set(APPAREL_CHANGES) | {
    "cost_change_bps",
    "reserve_change_bps",
    "order_value_change_bps",
}
MINOR_KINDS = {"supplier_cost_minor", "reserve_minor", "order_value_minor"}
CONFLICTS = [
    {"customer_delay_days", "payment_days"},
    {"cost_change_bps", "supplier_cost_minor"},
    {"reserve_minor", "reserve_change_bps"},
    {"order_value_minor", "order_value_change_bps"},
]
MAX_CHANGES = 6


class ProposedChange(BaseModel):
    """One change as a model or the template grammar proposes it (untrusted)."""

    model_config = ConfigDict(extra="forbid")

    kind: ChangeKind
    days: int | None = None
    percent: str | None = None  # decimal string; negative means down
    amount_bdt: str | None = None  # decimal string, taka (not minor units)


class WhatIfChange(BaseModel):
    """A validated change in engine units: days, signed basis points or minor units."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: ChangeKind
    value: int
    description: str


class ChangeProblem(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _decimal(raw: str | None, what: str) -> Decimal:
    if raw is None:
        raise ChangeProblem("MISSING_VALUE", f"The {what} is missing.")
    try:
        value = Decimal(str(raw).replace(",", "").strip())
    except InvalidOperation as exc:
        raise ChangeProblem("INVALID_VALUE", f"The {what} is not a number.") from exc
    if not value.is_finite():
        raise ChangeProblem("INVALID_VALUE", f"The {what} is not a number.")
    return value


def _grounded(value: Decimal, allowed: set[Decimal]) -> None:
    if abs(value).normalize() not in allowed:
        raise ChangeProblem(
            "UNGROUNDED_VALUE",
            "A proposed figure does not appear in the question; nothing was assumed.",
        )


def bdt(minor: int) -> str:
    whole, frac = divmod(abs(minor), 100)
    text = f"{whole:,}" + (f".{frac:02d}" if frac else "")
    return ("-" if minor < 0 else "") + "BDT " + text


def _pct(bps: int) -> str:
    whole, frac = divmod(abs(bps), 100)
    return f"{whole}.{frac:02d}".rstrip("0").rstrip(".") + "%" if frac else f"{whole}%"


def validate(proposed: list[ProposedChange], allowed: set[Decimal]) -> list[WhatIfChange]:
    """Typed, ranged, grounded and conflict-free changes, or ``ChangeProblem``."""
    if not proposed:
        raise ChangeProblem("NO_CHANGES", "No supported change was found in the question.")
    if len(proposed) > MAX_CHANGES:
        raise ChangeProblem("TOO_MANY_CHANGES", f"At most {MAX_CHANGES} changes at a time.")
    kinds = [p.kind for p in proposed]
    if len(set(kinds)) != len(kinds):
        raise ChangeProblem("CONFLICTING_CHANGES", "The same thing is changed twice.")
    if set(kinds) & APPAREL_CHANGES.keys() and len(kinds) > 1:
        raise ChangeProblem("CONFLICTING_CHANGES", "Preview one apparel variable at a time.")
    for group in CONFLICTS:
        if len(group & set(kinds)) > 1:
            raise ChangeProblem("CONFLICTING_CHANGES", "Two changes set the same figure.")
    return [_one(p, allowed) for p in proposed]


def _one(p: ProposedChange, allowed: set[Decimal]) -> WhatIfChange:
    filled = [x is not None for x in (p.days, p.percent, p.amount_bdt)]
    if sum(filled) != 1:
        raise ChangeProblem("INVALID_CHANGE", "Each change needs exactly one value.")
    if p.kind in DAY_KINDS:
        if p.days is None:
            raise ChangeProblem("INVALID_CHANGE", "This change needs a number of days.")
        _grounded(Decimal(p.days), allowed)
        low = 0 if p.kind == "payment_days" else 1
        if not low <= p.days <= MAX_PAYMENT_DAYS:
            raise ChangeProblem(
                "OUT_OF_RANGE", f"Days must be between {low} and {MAX_PAYMENT_DAYS}."
            )
        text = {
            "customer_delay_days": f"The customer pays {p.days} days later than agreed.",
            "payment_days": f"The customer pays {p.days} days after the order date.",
            "supplier_extension_days": f"The supplier is paid {p.days} days later.",
            "receivables_delay_days": f"Other customers pay you {p.days} days later.",
        }[p.kind]
        return WhatIfChange(kind=p.kind, value=p.days, description=text)
    if p.kind == "deposit_pct" or p.kind in BPS_KINDS:
        value = _decimal(p.percent, "percentage")
        _grounded(value, allowed)
        bps = value * 100
        if bps != bps.to_integral_value():
            raise ChangeProblem("INVALID_VALUE", "Percentages may have at most two decimals.")
        bps = int(bps)
        if p.kind == "deposit_pct":
            if bps % 100 or not 0 <= bps // 100 <= 100:
                raise ChangeProblem(
                    "OUT_OF_RANGE", "An advance is a whole percentage from 0 to 100."
                )
            pct = bps // 100
            if pct not in DEPOSIT_GRID:
                raise ChangeProblem(
                    "UNSUPPORTED_DEPOSIT_LEVEL",
                    "The engine evaluates advances of "
                    + ", ".join(f"{x}%" for x in DEPOSIT_GRID)
                    + " only.",
                )
            return WhatIfChange(
                kind=p.kind, value=pct, description=f"The customer pays a {pct}% advance."
            )
        if not -10000 < bps <= 50000 or bps == 0:
            raise ChangeProblem(
                "OUT_OF_RANGE", "The change must be above -100% and at most +500%, and not zero."
            )
        if p.kind == "reserve_change_bps" and bps <= -10000:
            raise ChangeProblem("OUT_OF_RANGE", "The reserve cannot go below zero.")
        subject = {
            **APPAREL_CHANGES,
            "cost_change_bps": "Supplier cost",
            "reserve_change_bps": "The safety reserve",
            "order_value_change_bps": "The order value",
        }[p.kind]
        way = "goes up" if bps > 0 else "goes down"
        return WhatIfChange(kind=p.kind, value=bps, description=f"{subject} {way} by {_pct(bps)}.")
    value = _decimal(p.amount_bdt, "amount")
    _grounded(value, allowed)
    minor = value * 100
    if minor != minor.to_integral_value():
        raise ChangeProblem("INVALID_VALUE", "Amounts may have at most two decimals.")
    minor = int(minor)
    if minor < 0 or (minor == 0 and p.kind != "reserve_minor") or minor > 10**17:
        raise ChangeProblem("OUT_OF_RANGE", "The amount is outside the supported range.")
    subject = {
        "supplier_cost_minor": "Supplier cost",
        "reserve_minor": "The safety reserve",
        "order_value_minor": "The order value",
    }[p.kind]
    return WhatIfChange(kind=p.kind, value=minor, description=f"{subject} is {bdt(minor)}.")


def _shift(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _scaled(amount: int, bps: int) -> int:
    return amount + apply_bps(amount, bps) if bps > 0 else amount - apply_bps(amount, -bps)


def _change_explicit_receipt(order: dict, change: WhatIfChange) -> None:
    terms = order["payment_terms"]
    if not terms.get("remaining_date"):
        raise ChangeProblem("NOT_APPLICABLE", "This order has no remaining payment.")
    anchor = (
        terms["remaining_date"] if change.kind == "customer_delay_days" else order["order_date"]
    )
    terms["remaining_date"] = _shift(anchor, change.value)


def _supplier_line(order: dict) -> tuple[dict, str]:
    if order.get("payment_terms") is None:
        if cost := order.get("supplier_cost"):
            return cost, "event_date"
    else:
        suppliers = [line for line in order["costs"] if line["kind"] == "supplier_payment"]
        if len(suppliers) == 1:
            return suppliers[0], "date"
        if suppliers:
            raise ChangeProblem("NOT_APPLICABLE", "Specify which supplier payment to change.")
    raise ChangeProblem("NOT_APPLICABLE", "This order has no supplier cost to change.")


def _costed_supplier(order: dict) -> dict | None:
    """The single supplier payable apparel costing describes (legacy or explicit), or None."""
    try:
        cost, _ = _supplier_line(order)
    except ChangeProblem:
        return None
    return cost if cost.get("amount_minor") is not None else None


def _apparel(order: dict, change: WhatIfChange) -> None:
    inputs = order.get("costing") or {}
    cost = _costed_supplier(order)
    kind, bps = change.kind, change.value
    if kind in {"fabric_price_bps", "wastage_bps"}:
        fabric = int(inputs.get("fabric_minor") or 0)
        if not fabric or not cost:
            raise ChangeProblem("NOT_APPLICABLE", "Record the fabric share of supplier cost first.")
        if kind == "wastage_bps" and bps < 0:
            raise ChangeProblem("OUT_OF_RANGE", "Extra fabric for wastage must be positive.")
        cost["amount_minor"] = str(
            int(cost["amount_minor"]) - fabric + apply_bps(fabric, 10000 + bps)
        )
    elif kind == "quantity_bps":
        quantity = inputs.get("quantity")
        if not quantity or quantity * (10000 + bps) % 10000:
            raise ChangeProblem(
                "NOT_APPLICABLE", "Record a quantity and choose a whole-piece result."
            )
        order["order_value_minor"] = str(apply_bps(int(order["order_value_minor"]), 10000 + bps))
        if cost:
            cost["amount_minor"] = str(apply_bps(int(cost["amount_minor"]), 10000 + bps))
    else:
        if not any(inputs.get(k) for k in ("revenue_fx", "cost_fx")):
            raise ChangeProblem("NOT_APPLICABLE", "Record a foreign-currency order or cost first.")
        if inputs.get("revenue_fx"):
            quote = Quote.model_validate(inputs["revenue_fx"])
            order["order_value_minor"] = str(quote.base_minor(bps))
        if inputs.get("cost_fx") and cost:
            quote = Quote.model_validate(inputs["cost_fx"])
            packaging = inputs.get("packaging")
            fixed_cost = PackagingCost.model_validate(packaging).amount_minor() if packaging else 0
            cost["amount_minor"] = str(quote.base_minor(bps) + fixed_cost)
    for amount in [order["order_value_minor"], *([cost["amount_minor"]] if cost else [])]:
        if not 0 < int(amount) < 10**18:
            raise ChangeProblem("OUT_OF_RANGE", "Scenario amount is outside supported limits.")


def apply(snapshot: dict, changes: list[WhatIfChange]) -> tuple[dict, int | None]:
    """Return (modified deep copy, selected deposit %). The input is never touched."""
    data = copy.deepcopy(snapshot)
    order = data["order"]
    deposit = None
    for c in changes:
        if c.kind in APPAREL_CHANGES:
            _apparel(order, c)
        elif c.kind == "deposit_pct":
            deposit = c.value
        elif c.kind in ("customer_delay_days", "payment_days") and order.get("payment_terms"):
            _change_explicit_receipt(order, c)
        elif c.kind in ("customer_delay_days", "payment_days"):
            days = order["payment_days"] + c.value if c.kind == "customer_delay_days" else c.value
            if days > MAX_PAYMENT_DAYS:
                raise ChangeProblem(
                    "OUT_OF_RANGE",
                    f"Payment would be more than {MAX_PAYMENT_DAYS} days after the order.",
                )
            order["payment_days"] = days
        elif c.kind in ("cost_change_bps", "supplier_cost_minor", "supplier_extension_days"):
            cost, date_key = _supplier_line(order)
            if c.kind == "supplier_extension_days":
                cost[date_key] = _shift(cost[date_key], c.value)
            else:
                if c.kind == "cost_change_bps" and cost["amount_minor"] is None:
                    raise ChangeProblem(
                        "NOT_APPLICABLE", "Enter the supplier cost before scaling it."
                    )
                amount = (
                    c.value
                    if c.kind == "supplier_cost_minor"
                    else _scaled(int(cost["amount_minor"]), c.value)
                )
                if amount <= 0:
                    raise ChangeProblem("OUT_OF_RANGE", "The supplier cost would not be positive.")
                cost["amount_minor"] = str(amount)
        elif c.kind in ("reserve_minor", "reserve_change_bps"):
            policy = data["reserve_policy"]
            amount = (
                c.value
                if c.kind == "reserve_minor"
                else _scaled(int(policy["min_reserve_minor"]), c.value)
            )
            policy["min_reserve_minor"] = str(max(amount, 0))
        elif c.kind in ("order_value_minor", "order_value_change_bps"):
            amount = (
                c.value
                if c.kind == "order_value_minor"
                else _scaled(int(order["order_value_minor"]), c.value)
            )
            if amount <= 0:
                raise ChangeProblem("OUT_OF_RANGE", "The order value would not be positive.")
            order["order_value_minor"] = str(amount)
        elif c.kind == "receivables_delay_days":
            moved = 0
            for ob in data.get("obligations", []):
                if ob.get("direction") != "in":
                    continue
                ob["event_date"] = _shift(ob["event_date"], c.value)
                if ob.get("forecast_date"):
                    ob["forecast_date"] = _shift(ob["forecast_date"], c.value)
                moved += 1
            if not moved:
                raise ChangeProblem(
                    "NOT_APPLICABLE", "There are no other customer payments to delay."
                )
    if order.get("payment_terms") is not None:
        try:
            # Recorded costing is evidence for the confirmed amounts; a scenario deliberately
            # departs from it, so only the scenario's terms and cost lines are revalidated.
            CreateOrder.model_validate({
                key: value
                for key, value in order.items()
                if key in CreateOrder.model_fields and key != "costing"
            })
        except ValidationError as exc:
            raise ChangeProblem(
                "OUT_OF_RANGE", str(exc.errors()[0]["msg"])
            ) from exc
    return data, deposit


ProposalStatus = Literal["changes", "clarify", "unsupported"]
UnsupportedReason = Literal[
    "installments", "production_timing", "financing", "action_request", "other"
]


class ModelIntent(BaseModel):
    """The JSON object the model (or template grammar) must return."""

    model_config = ConfigDict(extra="forbid")

    status: ProposalStatus
    changes: list[ProposedChange] = Field(default_factory=list, max_length=MAX_CHANGES)
    clarification: str | None = Field(default=None, max_length=300)
    unsupported_reason: UnsupportedReason | None = None
