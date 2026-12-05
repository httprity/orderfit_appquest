"""Ask OrderFit v2 changes: what a question may change, validated and applied to a copy.

Payment-term changes become an exact plan (``PlanAdjustments``) evaluated by
``engine.evaluate_plan``. Amount and baseline changes (costs, reserve, order value, other
customers' payments) are applied to a copy of the saved engine input. The saved input is never
modified. Every value must be written in the question (grounding); nothing is assumed.

| kind | value | meaning |
|---|---|---|
| advance_pct | percent (2 dp, 0-100) | the customer pays this advance |
| advance_amount | amount (taka) | the customer pays this advance |
| advance_date | date | the advance is paid on this date |
| remaining_date | date | the rest is paid on this date |
| customer_delay_days | days | the rest is paid this many days later than saved |
| payment_days | days | the rest is paid this many days after the order date |
| supplier_cost_pct | percent (signed) | supplier payments up (+) or down (-) |
| supplier_cost_amount | amount (taka) | the supplier payment becomes this amount |
| cost_change_pct | percent (signed) | every known order cost up (+) or down (-) |
| supplier_date | date | supplier payments are made on this date |
| supplier_delay_days | days | supplier payments are made this many days later |
| reserve_amount / reserve_change_pct | amount / percent | the safety reserve |
| order_value_amount / order_value_change_pct | amount / percent | the order value |
| receivables_delay_days | days | other customers pay this many days later |
"""

from __future__ import annotations

import datetime as dt
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from orderfit_mobile.engine.models import (
    MAX_PAYMENT_DAYS,
    AdvanceTerm,
    EngineInput,
    RemainingTerm,
)
from orderfit_mobile.engine.money import apply_bps
from orderfit_mobile.engine.plan import PlanAdjustments

AskKind = Literal[
    "advance_pct", "advance_amount", "advance_date", "remaining_date", "customer_delay_days",
    "payment_days", "supplier_cost_pct", "supplier_cost_amount", "cost_change_pct",
    "supplier_date", "supplier_delay_days", "reserve_amount", "reserve_change_pct",
    "order_value_amount", "order_value_change_pct", "receivables_delay_days",
]
DAY_KINDS = {"customer_delay_days", "payment_days", "supplier_delay_days", "receivables_delay_days"}
PCT_KINDS = {"advance_pct", "supplier_cost_pct", "cost_change_pct", "reserve_change_pct",
             "order_value_change_pct"}
AMOUNT_KINDS = {"advance_amount", "supplier_cost_amount", "reserve_amount", "order_value_amount"}
DATE_KINDS = {"advance_date", "remaining_date", "supplier_date"}
CONFLICTS = [
    {"advance_pct", "advance_amount"},
    {"remaining_date", "customer_delay_days", "payment_days"},
    {"supplier_cost_pct", "supplier_cost_amount", "cost_change_pct"},
    {"supplier_date", "supplier_delay_days"},
    {"reserve_amount", "reserve_change_pct"},
    {"order_value_amount", "order_value_change_pct"},
]
MAX_CHANGES = 6
MAX_DATE_AHEAD_DAYS = 540


class DateParts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: int = Field(ge=1, le=31)
    month: int = Field(ge=1, le=12)
    year: int | None = Field(default=None, ge=2000, le=2100)


class ProposedAskChange(BaseModel):
    """One change as the grammar or a model proposes it (untrusted)."""

    model_config = ConfigDict(extra="forbid")

    kind: AskKind
    days: int | None = None
    percent: str | None = None  # decimal string; negative = down
    amount_bdt: str | None = None  # decimal string in taka
    date: DateParts | None = None


class AskChange(BaseModel):
    """A validated change in engine units: days, signed bps, minor units or an ISO date."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: AskKind
    value: int | None = None
    date: dt.date | None = None


class ChangeProblem(Exception):
    def __init__(self, code: str, message: str, **detail):
        super().__init__(message)
        self.code, self.message, self.detail = code, message, detail


def _decimal(raw: str | None) -> Decimal:
    try:
        value = Decimal(str(raw).replace(",", "").strip())
    except (InvalidOperation, TypeError) as exc:
        raise ChangeProblem("INVALID_VALUE", "A value is not a number.") from exc
    if not value.is_finite():
        raise ChangeProblem("INVALID_VALUE", "A value is not a number.")
    return value


def _grounded(value: Decimal, allowed: set[Decimal]) -> None:
    if abs(value).normalize() not in allowed:
        raise ChangeProblem(
            "UNGROUNDED_VALUE", "A proposed figure does not appear in the question."
        )


def resolve_date(parts: DateParts, as_of: dt.date) -> dt.date:
    """A stated day and month; without a year, the first such date on or after ``as_of``."""
    years = [parts.year] if parts.year else [as_of.year, as_of.year + 1]
    for year in years:
        try:
            value = dt.date(year, parts.month, parts.day)
        except ValueError as exc:
            raise ChangeProblem("INVALID_DATE", "That date does not exist.") from exc
        if parts.year or value >= as_of:
            return value
    raise ChangeProblem("INVALID_DATE", "That date does not exist.")  # pragma: no cover


def validate(
    proposed: list[ProposedAskChange], allowed: set[Decimal], months: set[int], as_of: dt.date
) -> list[AskChange]:
    """Typed, ranged, grounded, conflict-free changes, or ``ChangeProblem``.

    ``allowed``: numbers written in the question; ``months``: months named in it."""
    if not proposed:
        raise ChangeProblem("NO_CHANGES", "No supported change was found.")
    if len(proposed) > MAX_CHANGES:
        raise ChangeProblem("TOO_MANY_CHANGES", f"At most {MAX_CHANGES} changes at a time.")
    kinds = [p.kind for p in proposed]
    if len(set(kinds)) != len(kinds):
        raise ChangeProblem("CONFLICTING_CHANGES", "The same thing is changed twice.")
    for group in CONFLICTS:
        if len(group & set(kinds)) > 1:
            raise ChangeProblem("CONFLICTING_CHANGES", "Two changes set the same figure.")
    return [_one(p, allowed, months, as_of) for p in proposed]


def _one(p: ProposedAskChange, allowed, months, as_of) -> AskChange:
    filled = [x is not None for x in (p.days, p.percent, p.amount_bdt, p.date)]
    if sum(filled) != 1:
        raise ChangeProblem("INVALID_CHANGE", "Each change needs exactly one value.")
    if p.kind in DAY_KINDS:
        if p.days is None:
            raise ChangeProblem("INVALID_CHANGE", "This change needs a number of days.")
        _grounded(Decimal(p.days), allowed)
        low = 0 if p.kind == "payment_days" else 1
        if not low <= p.days <= MAX_PAYMENT_DAYS:
            raise ChangeProblem("OUT_OF_RANGE", f"Days must be from {low} to {MAX_PAYMENT_DAYS}.")
        return AskChange(kind=p.kind, value=p.days)
    if p.kind in DATE_KINDS:
        if p.date is None:
            raise ChangeProblem("INVALID_CHANGE", "This change needs a date.")
        _grounded(Decimal(p.date.day), allowed)
        if p.date.month not in months:
            raise ChangeProblem("UNGROUNDED_VALUE", "The month is not named in the question.")
        if p.date.year is not None:
            _grounded(Decimal(p.date.year), allowed)
        when = resolve_date(p.date, as_of)
        if when < as_of:
            raise ChangeProblem("DATE_IN_PAST", "That date is before the evaluation date.",
                                as_of=as_of)
        if (when - as_of).days > MAX_DATE_AHEAD_DAYS:
            raise ChangeProblem("OUT_OF_RANGE", "That date is too far ahead.")
        return AskChange(kind=p.kind, date=when)
    if p.kind in PCT_KINDS:
        if p.percent is None:
            raise ChangeProblem("INVALID_CHANGE", "This change needs a percentage.")
        value = _decimal(p.percent)
        _grounded(value, allowed)
        bps = value * 100
        if bps != bps.to_integral_value():
            raise ChangeProblem("INVALID_VALUE", "Percentages may have at most two decimals.")
        bps = int(bps)
        if p.kind == "advance_pct":
            if not 0 <= bps <= 10000:
                raise ChangeProblem("OUT_OF_RANGE", "An advance is from 0% to 100%.")
        elif not -10000 < bps <= 50000 or bps == 0:
            raise ChangeProblem(
                "OUT_OF_RANGE", "The change must be above -100% and at most +500%, not zero."
            )
        return AskChange(kind=p.kind, value=bps)
    if p.amount_bdt is None:
        raise ChangeProblem("INVALID_CHANGE", "This change needs an amount.")
    value = _decimal(p.amount_bdt)
    _grounded(value, allowed)
    minor = value * 100
    if minor != minor.to_integral_value():
        raise ChangeProblem("INVALID_VALUE", "Amounts may have at most two decimals.")
    minor = int(minor)
    zero_ok = p.kind in ("reserve_amount", "advance_amount")
    if minor < 0 or (minor == 0 and not zero_ok) or minor > 10**17:
        raise ChangeProblem("OUT_OF_RANGE", "The amount is outside the supported range.")
    return AskChange(kind=p.kind, value=minor)


def _scaled(amount: int, bps: int) -> int:
    return amount + apply_bps(amount, bps) if bps > 0 else amount - apply_bps(amount, -bps)


class Applied(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    engine_input: EngineInput
    adjustments: PlanAdjustments
    advance_date_defaulted: bool = False


def apply(saved: EngineInput, changes: list[AskChange], default_advance_date) -> Applied:
    """The changed copy and the plan adjustments. ``saved`` has explicit payment terms.

    ``default_advance_date()`` -> (date, source): the date a new advance is paid when the
    question names none (the saved advance date, else the engine's default)."""
    raw = saved.model_dump(mode="python")
    order = raw["order"]
    plan = order["payment_plan"]
    by = {c.kind: c for c in changes}
    costs = order["costs"]
    suppliers = [c for c in costs if c["kind"] == "supplier_payment"]

    def need_suppliers():
        if not suppliers:
            raise ChangeProblem("NOT_APPLICABLE", "This order has no supplier payment.")

    for c in changes:
        if c.kind in ("supplier_cost_pct", "supplier_cost_amount"):
            need_suppliers()
            if c.kind == "supplier_cost_amount" and len(suppliers) != 1:
                raise ChangeProblem(
                    "AMBIGUOUS_COST", "This order has several supplier payments; give a percentage."
                )
            for cost in suppliers:
                if cost["amount"] is None:
                    raise ChangeProblem("NOT_APPLICABLE", "The supplier cost is not entered yet.")
                cost["amount"] = c.value if c.kind == "supplier_cost_amount" else _scaled(
                    cost["amount"], c.value)
                if cost["amount"] <= 0:
                    raise ChangeProblem("OUT_OF_RANGE", "The supplier cost would not be positive.")
        elif c.kind == "cost_change_pct":
            known = [x for x in costs if x["amount"]]
            if not known:
                raise ChangeProblem("NOT_APPLICABLE", "This order has no entered cost to change.")
            for cost in known:
                cost["amount"] = _scaled(cost["amount"], c.value)
        elif c.kind in ("reserve_amount", "reserve_change_pct"):
            raw["reserve"] = max(0, c.value if c.kind == "reserve_amount" else _scaled(
                raw["reserve"], c.value))
        elif c.kind in ("order_value_amount", "order_value_change_pct"):
            value = (c.value if c.kind == "order_value_amount"
                     else _scaled(order["revenue"], c.value))
            if value <= 0:
                raise ChangeProblem("OUT_OF_RANGE", "The order value would not be positive.")
            order["revenue"] = value
        elif c.kind == "receivables_delay_days":
            moved = 0
            for e in raw["baseline_events"]:
                if (e["direction"] == "in" and e["kind"] == "ar_collection"
                        and e.get("origin") != "actual_transaction"):
                    e["date"] = e["date"] + timedelta(days=c.value)
                    moved += 1
            if not moved:
                raise ChangeProblem(
                    "NOT_APPLICABLE", "There are no other customer payments to delay."
                )
    try:
        changed = EngineInput.model_validate(raw)
    except ValueError as exc:
        raise ChangeProblem("INVALID_SCENARIO", "The changed order is not valid: "
                            + str(exc).splitlines()[0]) from exc

    advance = None
    defaulted = False
    saved_adv = plan["advance"]
    if "advance_pct" in by or "advance_amount" in by:
        c = by.get("advance_pct") or by["advance_amount"]
        when = by["advance_date"].date if "advance_date" in by else None
        nonzero = bool(c.value)
        if nonzero and when is None:
            when, _ = default_advance_date()
            defaulted = True
            if when is None:
                raise ChangeProblem("MISSING_ADVANCE_DATE", "On what date is the advance paid?")
        kwargs = {"bps": c.value} if c.kind == "advance_pct" else {"amount_minor": c.value}
        advance = AdvanceTerm(**kwargs, date=when if nonzero else None)
    elif "advance_date" in by:
        if not (saved_adv.get("amount_minor") or saved_adv.get("bps")):
            raise ChangeProblem(
                "NOT_APPLICABLE", "The saved terms have no advance to move; say how much."
            )
        form = ({"amount_minor": saved_adv["amount_minor"]}
                if saved_adv.get("amount_minor") is not None else {"bps": saved_adv["bps"]})
        advance = AdvanceTerm(**form, date=by["advance_date"].date)
    remaining = None
    rem = plan["remaining"]
    if "remaining_date" in by:
        remaining = RemainingTerm(date=by["remaining_date"].date)
    elif "payment_days" in by:
        remaining = RemainingTerm(anchor="order", days=by["payment_days"].value)
    elif "customer_delay_days" in by:
        n = by["customer_delay_days"].value
        if rem.get("date"):
            remaining = RemainingTerm(date=rem["date"] + timedelta(days=n))
        else:
            days = rem["days"] + n
            if days > MAX_PAYMENT_DAYS:
                raise ChangeProblem("OUT_OF_RANGE", "The payment would be too far after the order.")
            remaining = RemainingTerm(anchor=rem["anchor"], days=days)
    cost_dates = {}
    if "supplier_date" in by or "supplier_delay_days" in by:
        need_suppliers()
        for cost in suppliers:
            cost_dates[cost["id"]] = (
                by["supplier_date"].date if "supplier_date" in by
                else cost["date"] + timedelta(days=by["supplier_delay_days"].value)
            )
    return Applied(
        engine_input=changed,
        adjustments=PlanAdjustments(advance=advance, remaining=remaining, cost_dates=cost_dates),
        advance_date_defaulted=defaulted,
    )
