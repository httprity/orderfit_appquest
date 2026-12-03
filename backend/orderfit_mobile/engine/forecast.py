"""Baseline-only cash forecast for the Home and Cash screens (engine-0.8.0).

No order is involved. The reconciled ledger (``ledger.reconcile``) gives the cash on hand and
the baseline events; the simulation is the order evaluator's own: the same event parsing,
EN-06 cancellations, scenario stress and EN-07 dishonours (``stress.apply_scenario``) and the
same daily sweep with the intraday trough (outflows before inflows, ``timeline.sweep``). An
order evaluation built from the same ledger shows the same baseline figures day by day.

Reserve rule: a day is below the reserve when its intraday trough is below ``reserve_minor``
(the absolute rule; there is no order to be baseline-relative to).

Health claims follow P-06. The forecast depends on the cash records through its last day. Only
records confirmed complete through that day give a ``final`` claim; an acknowledged gap gives a
``qualified`` claim; otherwise the claim is ``withheld`` and "no breach projected" is reported
as ``no_breach_in_recorded_data``, never as healthy. A breach in the recorded data is always
reported (missing records could make it worse or better, so it is not a proven breach either).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import Field, model_validator

from orderfit_mobile.engine import coverage
from orderfit_mobile.engine.cancellation import (
    CancellationConflict,
    apply_cancellations,
    scenario_cancellations,
)
from orderfit_mobile.engine.dishonour import scenario_dishonours
from orderfit_mobile.engine.events import parse_events
from orderfit_mobile.engine.ledger import BusinessLedger, LedgerIssue, Reconciliation, reconcile
from orderfit_mobile.engine.models import (
    BusinessPolicy,
    Cancellation,
    Date,
    Dishonour,
    Frozen,
    Nonnegative,
    Stress,
)
from orderfit_mobile.engine.revision import canonical_sha
from orderfit_mobile.engine.stress import apply_scenario
from orderfit_mobile.engine.timeline import sweep

LABELS = {"base": "Normal", "downside": "Downside", "severe": "Severe"}


class ForecastInput(Frozen):
    ledger: BusinessLedger
    reserve_minor: Nonnegative
    days: Annotated[int, Field(ge=1, le=366)] = 30
    policy: BusinessPolicy | None = None
    # Optional stress views (the same Stress model as an order evaluation). Normal is always
    # calculated.
    scenarios: dict[Literal["downside", "severe"], Stress] | None = None
    known_dishonours: Annotated[list[Dishonour], Field(max_length=50)] | None = None
    known_cancellations: Annotated[list[Cancellation], Field(max_length=50)] | None = None
    upcoming_limit: Annotated[int, Field(ge=0, le=2000)] = 50

    @model_validator(mode="after")
    def baseline_only(self):
        dishonours = list(self.known_dishonours or [])
        cancellations = list(self.known_cancellations or [])
        for s in (self.scenarios or {}).values():
            dishonours += s.dishonours or []
            cancellations += s.cancellations or []
        if any(x.target_scope == "order" for x in dishonours + cancellations):
            raise ValueError("a baseline forecast has no order: use baseline-scope targets only")
        return self


class ForecastDay(Frozen):
    date: Date
    opening_minor: int
    inflow_minor: int
    outflow_minor: int
    trough_minor: int
    closing_minor: int
    below_reserve: bool


class Movement(Frozen):
    event_id: str
    date: Date
    direction: Literal["in", "out"]
    amount_minor: int
    kind: str
    certainty: str
    origin: str | None
    source_id: str | None
    order_id: str | None


class ScenarioForecast(Frozen):
    scenario: Literal["base", "downside", "severe"]
    label: Literal["Normal", "Downside", "Severe"]
    days: list[ForecastDay]
    lowest_cash_minor: int
    lowest_cash_date: Date
    days_below_reserve: int
    first_reserve_breach: Date | None
    max_gap_below_reserve_minor: int
    closing_minor: int


class BaselineForecast(Frozen):
    calculator_version: str
    input_hash: str
    ledger_hash: str
    status: Literal["calculated", "blocked_data_conflict"]
    as_of: Date
    horizon_end: Date
    cash_on_hand_minor: int
    reserve_minor: int
    available_above_reserve_minor: int
    buffer_minor: int | None
    available_above_buffer_minor: int | None
    lowest_cash_minor: int | None
    lowest_cash_date: Date | None
    days_below_reserve: int | None
    first_reserve_breach: Date | None
    scenarios: list[ScenarioForecast]
    upcoming_movements: list[Movement]
    outstanding_receivables_minor: int
    outstanding_payables_minor: int
    overdue_receivables_minor: int
    overdue_payables_minor: int
    excluded_overdue_receivables_minor: int
    coverage: dict
    outlook: Literal[
        "no_breach_projected",
        "no_breach_in_recorded_data",
        "reserve_breach_projected",
        "below_reserve_now",
        "not_calculated",
    ]
    claim_status: Literal["final", "qualified", "withheld"]
    conditions: list[str]
    reason_codes: list[str]
    issues: list[LedgerIssue]
    reconciliation: Reconciliation


def _scenario(name, opening, events, as_of, end, reserve) -> ScenarioForecast:
    inside = [e for e in events if as_of <= e.date <= end]
    series = sweep(opening, inside, as_of, end)
    flows: dict[date, list[int]] = {}
    for e in inside:
        cell = flows.setdefault(e.date, [0, 0])
        cell[0 if e.direction == "in" else 1] += e.amount
    days, previous = [], opening
    for day, (trough, close) in series.items():
        inflow, outflow = flows.get(day, (0, 0))
        days.append(ForecastDay(
            date=day, opening_minor=previous, inflow_minor=inflow, outflow_minor=outflow,
            trough_minor=trough, closing_minor=close, below_reserve=trough < reserve,
        ))
        previous = close
    lowest = min(days, key=lambda x: (x.trough_minor, x.date))
    below = [x for x in days if x.below_reserve]
    return ScenarioForecast(
        scenario=name,
        label=LABELS[name],
        days=days,
        lowest_cash_minor=lowest.trough_minor,
        lowest_cash_date=lowest.date,
        days_below_reserve=len(below),
        first_reserve_breach=below[0].date if below else None,
        max_gap_below_reserve_minor=max((reserve - x.trough_minor for x in below), default=0),
        closing_minor=days[-1].closing_minor,
    )


def forecast_baseline(request: ForecastInput) -> BaselineForecast:
    from orderfit_mobile.engine.analyse import ENGINE_VERSION  # noqa: PLC0415 (cycle)

    request = ForecastInput.model_validate(request.model_dump(mode="python"))
    payload = request.model_dump(mode="json", exclude_none=True)
    digest = canonical_sha(payload)
    ledger = request.ledger
    rec = reconcile(ledger)
    as_of = ledger.as_of
    end = as_of + timedelta(days=request.days - 1)
    reserve = request.reserve_minor
    buffer = (request.policy.reserve_buffer_minor if request.policy else None)
    cash = rec.cash_on_hand_minor
    case = {
        "as_of": as_of.isoformat(),
        "currency": ledger.currency,
        "baseline_events": [e.model_dump(mode="json", exclude_none=True)
                            for e in rec.baseline_events],
        "baseline_coverage": (ledger.baseline_coverage.model_dump(mode="json", exclude_none=True)
                              if ledger.baseline_coverage else None),
        "known_dishonours": payload.get("known_dishonours"),
        "known_cancellations": payload.get("known_cancellations"),
    }
    cov = coverage.assess_through(case, end, "baseline forecast horizon")
    cov_out = {k: v.isoformat() if isinstance(v, date) else v for k, v in cov.items()}
    reason = coverage.escalation(cov)
    common = {
        "calculator_version": ENGINE_VERSION,
        "input_hash": digest,
        "ledger_hash": rec.ledger_hash,
        "as_of": as_of,
        "horizon_end": end,
        "cash_on_hand_minor": cash,
        "reserve_minor": reserve,
        "available_above_reserve_minor": cash - reserve,
        "buffer_minor": buffer,
        "available_above_buffer_minor": cash - reserve - buffer if buffer is not None else None,
        "outstanding_receivables_minor": rec.outstanding_receivables_minor,
        "outstanding_payables_minor": rec.outstanding_payables_minor,
        "overdue_receivables_minor": rec.overdue_receivables_minor,
        "overdue_payables_minor": rec.overdue_payables_minor,
        "excluded_overdue_receivables_minor": rec.excluded_overdue_receivables_minor,
        "coverage": cov_out,
        "issues": rec.issues,
        "reconciliation": rec,
    }
    blocked = [i for i in rec.issues if i.severity == "block"]
    known = {e.id for e in rec.baseline_events}
    targets = [
        x.get("target_event_id")
        for x in (payload.get("known_dishonours") or [])
        + [y for s in (payload.get("scenarios") or {}).values() for y in s.get("dishonours", [])]
    ] + [
        i
        for x in (payload.get("known_cancellations") or [])
        + [y for s in (payload.get("scenarios") or {}).values()
           for y in s.get("cancellations", [])]
        for i in x.get("baseline_event_ids") or []
    ]
    missing = sorted({t for t in targets if t is not None and t not in known})
    if missing:
        blocked.append(LedgerIssue(
            code="E-UNKNOWN-TARGET", severity="block",
            message=f"Dishonour or cancellation targets {', '.join(missing[:5])} are not "
            "baseline events of this forecast.", ids=missing,
        ))
    conflict = None
    scenarios: list[ScenarioForecast] = []
    if not blocked:
        stresses = {"base": {}}
        stresses.update(payload.get("scenarios") or {})
        try:
            parsed = parse_events(case["baseline_events"], "baseline", ledger.currency)
            for name, sc in stresses.items():
                dishonours = scenario_dishonours(case, sc)
                events, _ = apply_cancellations(
                    parsed, scenario_cancellations(case, sc), dishonours
                )
                events = apply_scenario(events, sc, dishonours)
                scenarios.append(_scenario(name, cash, events, as_of, end, reserve))
        except CancellationConflict as exc:
            conflict = LedgerIssue(code=exc.code, severity="block", message=exc.message)
    if blocked or conflict is not None:
        issues = list(rec.issues) + [i for i in blocked if i not in rec.issues] + (
            [conflict] if conflict else []
        )
        return BaselineForecast(
            **{**common, "issues": issues},
            status="blocked_data_conflict",
            lowest_cash_minor=None,
            lowest_cash_date=None,
            days_below_reserve=None,
            first_reserve_breach=None,
            scenarios=[],
            upcoming_movements=[],
            outlook="not_calculated",
            claim_status="withheld",
            conditions=[],
            reason_codes=[i.code for i in issues if i.severity == "block"],
        )
    normal = scenarios[0]
    conditions, codes = [], []
    if cov["status"] == "acknowledged_gap":
        conditions.append("COVERAGE_GAP_ACKNOWLEDGED")
    for i in rec.issues:
        if i.severity == "warning":
            conditions.append(i.code.removeprefix("W-").replace("-", "_"))
    if reason is not None:
        codes.append(reason["code"])
    codes += [i.code for i in rec.issues if i.severity == "warning"]
    claim = "withheld" if cov["blocking"] else ("final" if cov["status"] == "complete"
                                                else "qualified")
    if claim == "final" and conditions:
        claim = "qualified"
    if cash < reserve:
        outlook = "below_reserve_now"
    elif normal.first_reserve_breach is not None:
        outlook = "reserve_breach_projected"
    elif claim == "withheld":
        outlook = "no_breach_in_recorded_data"
    else:
        outlook = "no_breach_projected"
    if normal.first_reserve_breach is not None:
        codes.append("RESERVE_BREACH_IN_HORIZON")
    movements = [
        Movement(
            event_id=e.id, date=e.date, direction=e.direction, amount_minor=e.amount,
            kind=e.kind, certainty=e.certainty, origin=e.origin, source_id=e.source_id,
            order_id=e.order_id,
        )
        for e in rec.baseline_events
        if as_of <= e.date <= end
    ][: request.upcoming_limit]
    return BaselineForecast(
        **common,
        status="calculated",
        lowest_cash_minor=normal.lowest_cash_minor,
        lowest_cash_date=normal.lowest_cash_date,
        days_below_reserve=normal.days_below_reserve,
        first_reserve_breach=normal.first_reserve_breach,
        scenarios=scenarios,
        upcoming_movements=movements,
        outlook=outlook,
        claim_status=claim,
        conditions=conditions,
        reason_codes=codes,
    )
