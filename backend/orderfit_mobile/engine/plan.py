"""Exact-plan evaluation (engine-0.6.0, extended in 0.7.0): one plan, no search, through the
same pipeline.

``evaluate_plan(engine_input, adjustments)`` evaluates the order's saved terms, or those terms
with the stated adjustments, exactly as given. It never optimises, replaces or rounds a
requested term. The cash simulation, scenarios, coverage rule, metrics and candidate form are
the ones ``analyse`` uses, so the same plan has identical figures from either entry point.

Terms outside a business policy, and terms that are financially unsafe, are still evaluated and
reported; they are never eligible to apply. Only payment terms change here. Changes to amounts
(order value, costs, reserve) are a different input and belong to the caller's what-if copy.

engine-0.7.0 adds combined changes: supplier payment dates and installments, explicit supplier
charges and hypothetical financing, each validated; an adjustment that cannot be represented
exactly raises ``PlanInputError`` and nothing is dropped silently. ``minimum_advance`` solves
for the exact smallest advance under the same plan (see ``fit.py``).
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Annotated, Literal

from pydantic import Field, JsonValue

from orderfit_mobile.engine import coverage
from orderfit_mobile.engine.analyse import ENGINE_VERSION, build_candidate
from orderfit_mobile.engine.cancellation import CancellationConflict
from orderfit_mobile.engine.diagnostics import coverage_and_duplicate_warnings
from orderfit_mobile.engine.evaluation import evaluate
from orderfit_mobile.engine.fit import minimum_advance_case
from orderfit_mobile.engine.horizon import AnalysisLimit
from orderfit_mobile.engine.models import (
    AdvanceTerm,
    Candidate,
    Date,
    EngineInput,
    Extension,
    Frozen,
    HypotheticalFinancing,
    MinimumAdvance,
    PaymentPlan,
    PlanAssessment,
    Positive,
    RemainingTerm,
    Strategy,
)
from orderfit_mobile.engine.status import (
    base_conditions,
    missing_costs,
    plan_assessment,
    plan_conditions,
)
from orderfit_mobile.engine.tolerance import delay_scan
from orderfit_mobile.engine.validation import (
    Budget,
    NeedsInput,
    Unsupported,
    admit,
    validate_case,
)


class PlanFinancing(Frozen):
    """A draw on one of the input's financing offers (its verified terms and grid)."""

    offer_id: str
    amount_minor: Positive


class Installment(Frozen):
    date: Date
    amount_minor: Positive


class SupplierCharge(Frozen):
    """A separately agreed fixed supplier charge (for example an extension fee). It is a cost of
    the order and is never inflated by a cost-overrun stress."""

    id: Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[^#:]+$")]
    date: Date
    amount_minor: Positive


class PlanAdjustments(Frozen):
    """Payment-term changes to evaluate together. Anything not stated keeps its saved value.

    - ``advance`` / ``remaining``: the customer's terms.
    - ``cost_dates``: a new date for a saved supplier or other cost (earlier or later).
    - ``cost_schedule``: a saved cost paid in installments that add up to its amount exactly.
    - ``supplier_charges``: explicit fixed charges the supplier asks for.
    - ``supplier_extension``: the search's extension rule (deferrable costs move by ``days`` with
      a ``surcharge_bps`` charge), applied once.
    - ``supplier_agreed``: the supplier has agreed to the later dates and charges stated here.
    - ``financing``: a draw on an input offer; ``hypothetical_financing``: explicit terms.
    """

    advance: AdvanceTerm | None = None
    remaining: RemainingTerm | None = None
    cost_dates: Annotated[dict[str, Date], Field(max_length=2000)] = {}
    cost_schedule: Annotated[
        dict[str, Annotated[list[Installment], Field(min_length=1, max_length=60)]],
        Field(max_length=200),
    ] = {}
    supplier_charges: Annotated[list[SupplierCharge], Field(max_length=20)] = []
    supplier_extension: Extension | None = None
    supplier_agreed: bool = False
    financing: PlanFinancing | None = None
    hypothetical_financing: HypotheticalFinancing | None = None


class PlanEvaluation(Frozen):
    """Result of one exact plan.

    ``plan_verdict``: ``safe`` (financially eligible: feasible up to the target scenario and
    within every policy), ``not_safe`` (evaluated; ``plan`` says why) or ``review`` (missing
    input, withheld coverage, a data conflict, an unsupported input or an analysis limit).
    No alternative is searched, so this is never Adjust or Unsafe: those need ``analyse``.
    """

    calculator_version: str
    input_hash: str
    base_input_hash: str
    horizon_end: Date | None
    plan_verdict: Literal["safe", "not_safe", "review"]
    evaluation_status: Literal[
        "verdict", "withheld", "needs_input", "blocked_data_conflict", "unsupported",
        "analysis_limit",
    ]
    decision_status: Literal["final", "qualified", "withheld"] | None
    qualified: bool
    conditions: list[str]
    data_completeness: Literal["complete", "incomplete"]
    missing_inputs: list[str]
    coverage: dict[str, JsonValue] | None
    known_shortfall: bool
    shortfall_is_lower_bound: bool
    eligible_to_apply: bool
    eligibility_reasons: list[str]
    findings: list[dict[str, JsonValue]]
    plan: PlanAssessment | None
    # engine-0.7.0: agreements the plan needs and what blocks accepting it (also in ``plan``).
    requires: list[str] = []
    acceptance_blockers: list[str] = []
    candidate: Candidate | None
    evaluated_input: EngineInput
    work_units: int


class PlanInputError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _digest(model: EngineInput) -> str:
    payload = model.model_dump(mode="json", exclude_none=True)
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def apply_adjustments(engine_input: EngineInput, adj: PlanAdjustments | None) -> EngineInput:
    """The input with the adjusted payment terms. Raises PlanInputError for an adjustment
    that cannot be represented exactly."""
    if adj is None:
        return engine_input
    raw = engine_input.model_dump(mode="python")
    order = raw["order"]
    if adj.advance is not None or adj.remaining is not None:
        plan = order.get("payment_plan")
        if plan is None:
            if order["deposit_discount_bps"] or order["deposit_discount_bps_per_10pct"]:
                raise PlanInputError(
                    "E-IMPLICIT-DISCOUNT",
                    "The saved terms carry a discount derived from the advance. An explicit "
                    "payment plan accepts only an agreed discount amount.",
                )
            terms = order["terms"]
            if adj.remaining is None and terms["anchor"] not in ("order", "invoice", "delivery"):
                raise PlanInputError(
                    "E-MISSING-ANCHOR", "The saved remaining-payment anchor is unknown."
                )
            plan = PaymentPlan(
                advance=AdvanceTerm(bps=0),
                remaining=RemainingTerm(anchor=terms["anchor"], days=terms["days"]),
            ).model_dump(mode="python")
            order["terms"] = None
        if adj.advance is not None:
            plan["advance"] = adj.advance.model_dump(mode="python")
        if adj.remaining is not None:
            plan["remaining"] = adj.remaining.model_dump(mode="python")
        order["payment_plan"] = plan
    _apply_supplier_changes(order, adj)
    space = raw["strategy_space"]
    if adj.supplier_extension is not None and not any(
        e["days"] == adj.supplier_extension.days for e in space["extensions"]
    ):
        # Only so the complete horizon covers the extended payment; nothing is searched.
        space["extensions"].append(adj.supplier_extension.model_dump(mode="python"))
    if adj.supplier_agreed and adj.supplier_extension is not None:
        for e in space["extensions"]:
            if e["days"] == adj.supplier_extension.days:
                e["agreed"] = True
    if adj.financing is not None and (
        adj.hypothetical_financing is not None or raw.get("hypothetical_financing")
    ):
        raise PlanInputError(
            "E-FINANCING-CONFLICT", "Give one financing: an input offer or hypothetical terms."
        )
    if adj.financing is not None:
        if adj.financing.offer_id not in {o["offer_id"] for o in raw["financing_offers"]}:
            raise PlanInputError("E-UNKNOWN-OFFER", "The financing offer is not in the input.")
        if adj.financing.offer_id not in space["offer_ids"]:
            space["offer_ids"].append(adj.financing.offer_id)
    if adj.hypothetical_financing is not None:
        if space["offer_ids"]:
            raise PlanInputError(
                "E-FINANCING-CONFLICT",
                "Hypothetical financing is evaluated without the financing-offer search.",
            )
        raw["hypothetical_financing"] = adj.hypothetical_financing.model_dump(mode="python")
    try:
        return EngineInput.model_validate(raw)
    except ValueError as exc:
        raise PlanInputError("E-INVALID-PLAN", str(exc)) from exc


def _apply_supplier_changes(order: dict, adj: PlanAdjustments) -> None:
    costs = order["costs"]
    by_id = {c["id"]: c for c in costs}
    named = set(adj.cost_dates) | set(adj.cost_schedule)
    unknown = sorted(named - set(by_id))
    if unknown:
        raise PlanInputError("E-UNKNOWN-COST", f"No order cost has id {', '.join(unknown)}.")
    both = sorted(set(adj.cost_dates) & set(adj.cost_schedule))
    if both:
        raise PlanInputError(
            "E-AMBIGUOUS-SUPPLIER-DATE", f"Cost {', '.join(both)} has a new date and a schedule."
        )
    if adj.supplier_extension is not None and adj.supplier_extension.days:
        moved = sorted(i for i in named if by_id[i]["deferrable"])
        if moved:
            raise PlanInputError(
                "E-AMBIGUOUS-SUPPLIER-DATE",
                f"Cost {', '.join(moved)} would move by its own date and by the extension.",
            )
    for cost_id, when in adj.cost_dates.items():
        by_id[cost_id]["date"] = when
    for cost_id, parts in adj.cost_schedule.items():
        cost = by_id[cost_id]
        if cost["amount"] is None:
            raise PlanInputError(
                "E-MISSING-COST", f"Cost {cost_id} has no amount, so it cannot be scheduled."
            )
        if sum(p.amount_minor for p in parts) != cost["amount"]:
            raise PlanInputError(
                "E-SCHEDULE-MISMATCH",
                f"The installments of cost {cost_id} do not add up to its amount exactly.",
            )
        index = costs.index(cost)
        costs[index : index + 1] = [
            {**cost, "id": f"{cost_id}#{k}", "date": part.date, "amount": part.amount_minor}
            for k, part in enumerate(parts, 1)
        ]
    ids = {c["id"] for c in costs}
    for charge in adj.supplier_charges:
        if charge.id in ids:
            raise PlanInputError("E-DUPLICATE-ID", f"A cost already has id {charge.id}.")
        ids.add(charge.id)
        costs.append(
            {
                "id": charge.id,
                "date": charge.date,
                "amount": charge.amount_minor,
                "kind": "supplier_charge",
                "incremental": True,
                "deferrable": False,
                "ccy": None,
                "invoice_ref": None,
            }
        )


def plan_requirements(engine_input: EngineInput, adj: PlanAdjustments | None) -> dict:
    """``extra`` for ``plan_assessment``: what the stated changes need, and the saved dates."""
    saved = {c.id: c.date for c in engine_input.order.costs}
    extra = {"requires": [], "blockers": [], "changed": set(), "saved_cost_dates": saved}
    if adj is None:
        return extra
    if adj.advance is not None or adj.remaining is not None:
        extra["requires"].append("CUSTOMER_TERMS_CHANGE")
        extra["changed"] |= {"order_deposit", "order_receipt_1"}
    later = [i for i, when in adj.cost_dates.items() if when > saved[i]]
    later += [
        i for i, parts in adj.cost_schedule.items() if any(p.date > saved[i] for p in parts)
    ]
    extra["changed"] |= set(adj.cost_dates) | set(adj.cost_schedule)
    extra["changed"] |= {c.id for c in adj.supplier_charges}
    if later or adj.supplier_charges or (adj.supplier_extension and adj.supplier_extension.days):
        extra["requires"].append("SUPPLIER_AGREEMENT")
        if not adj.supplier_agreed:
            extra["blockers"].append("SUPPLIER_AGREEMENT_NOT_CONFIRMED")
    return extra


def _strategy(adj: PlanAdjustments | None) -> Strategy:
    ext = adj.supplier_extension if adj else None
    fin = adj.financing if adj else None
    return Strategy(
        kind="plan",
        ext_days=ext.days if ext else 0,
        ext_surcharge_bps=ext.surcharge_bps if ext else 0,
        offer_id=fin.offer_id if fin else None,
        loan_minor=fin.amount_minor if fin else 0,
    )


def _review(base_hash, effective, digest, evaluation, findings, budget, missing=None):
    missing = missing if missing is not None else missing_costs(
        effective.model_dump(mode="json", exclude_none=True)
    )
    return PlanEvaluation(
        calculator_version=ENGINE_VERSION,
        input_hash=digest,
        base_input_hash=base_hash,
        horizon_end=None,
        plan_verdict="review",
        evaluation_status=evaluation,
        decision_status=None,
        qualified=False,
        conditions=[],
        data_completeness="incomplete" if missing else "complete",
        missing_inputs=missing,
        coverage=None,
        known_shortfall=False,
        shortfall_is_lower_bound=False,
        eligible_to_apply=False,
        eligibility_reasons=["EVALUATION_NOT_FINAL"],
        findings=findings,
        plan=None,
        candidate=None,
        evaluated_input=effective,
        work_units=budget.used,
    )


def evaluate_plan(
    engine_input: EngineInput, adjustments: PlanAdjustments | None = None
) -> PlanEvaluation:
    """Evaluate exactly one plan. Raises PlanInputError only for an adjustment that cannot be
    represented (unknown cost or offer, an implicit discount, an invalid combination)."""
    engine_input = EngineInput.model_validate(engine_input.model_dump(mode="python"))
    base_hash = _digest(engine_input)
    effective = apply_adjustments(engine_input, adjustments)
    digest = _digest(effective)
    budget = Budget(effective.max_work_units)
    payload = effective.model_dump(mode="json", exclude_none=True)
    # Simulate terms outside the owner's search caps too; the caps are reported as policy.
    sim = json.loads(json.dumps(payload))
    sim["owner"]["max_supplier_extension_days"] = None
    sim["_budget"] = budget
    strategy = _strategy(adjustments)
    try:
        flags, blocks = validate_case(sim)
    except Unsupported as e:
        evaluation = "needs_input" if isinstance(e, NeedsInput) else "unsupported"
        return _review(
            base_hash, effective, digest, evaluation, [{"code": e.code, "message": e.message}], budget
        )
    flags = flags + coverage_and_duplicate_warnings(sim)
    if blocks:
        return _review(base_hash, effective, digest, "blocked_data_conflict", blocks + flags, budget)
    try:
        admit(sim)
        row = evaluate(sim, strategy, {}, False)
        baseline_row = evaluate(sim, Strategy(kind="decline"), {}, False)
        if row is None:
            raise Unsupported(
                "E-PLAN-NOT-EVALUABLE",
                "This plan cannot be evaluated: the financing offer is not available for it.",
            )
        scan = delay_scan(sim, strategy, effective.scan_days, {})
    except CancellationConflict as e:
        return _review(
            base_hash, effective, digest, "blocked_data_conflict",
            [{"code": e.code, "message": e.message}], budget,
        )
    except Unsupported as e:
        return _review(
            base_hash, effective, digest, "unsupported", [{"code": e.code, "message": e.message}],
            budget,
        )
    except AnalysisLimit as e:
        return _review(
            base_hash, effective, digest, "analysis_limit", [{"code": str(e), "message": str(e)}],
            budget,
        )
    candidate = build_candidate(sim, row, baseline_row, scan, None, effective.scan_days)
    assessed = plan_assessment(payload, row, baseline_row, plan_requirements(engine_input, adjustments))
    c = coverage.assess(payload, [row])
    cov = {k: v.isoformat() if isinstance(v, date) else v for k, v in c.items()}
    findings = list(flags)
    reason = coverage.escalation(c)
    if reason is not None:
        findings.insert(0, reason)
    missing = missing_costs(payload)
    if missing:
        findings.insert(
            0,
            {
                "code": "E-MISSING-COST",
                "message": "No amount is entered for order cost "
                + ", ".join(m.split(":", 1)[1] for m in missing)
                + ". Enter every amount (0 if there is no such cost).",
            },
        )
    gates = (["DATA_INCOMPLETE"] if missing else []) + (
        ["COVERAGE_WITHHELD"] if c["blocking"] else []
    )
    withheld = bool(gates)
    conditions = base_conditions(payload, c)
    if withheld:
        verdict = "review"
    elif assessed["financially_eligible"]:
        verdict = "safe"
        conditions += plan_conditions(assessed)
    else:
        verdict = "not_safe"
    blockers = assessed["acceptance_blockers"]
    unsafe = assessed["financial_risk"] == "unsafe"
    return PlanEvaluation(
        calculator_version=ENGINE_VERSION,
        input_hash=digest,
        base_input_hash=base_hash,
        horizon_end=sim["_horizon"],
        plan_verdict=verdict,
        evaluation_status="withheld" if withheld else "verdict",
        decision_status="withheld"
        if withheld
        else ("final" if c["status"] == "complete" else "qualified"),
        qualified=verdict == "safe" and bool(conditions),
        conditions=conditions,
        data_completeness="incomplete" if missing else "complete",
        missing_inputs=missing,
        coverage=cov,
        known_shortfall=unsafe,
        shortfall_is_lower_bound=unsafe and bool(missing),
        eligible_to_apply=verdict == "safe" and not blockers,
        eligibility_reasons=gates
        + (["EVALUATION_NOT_FINAL"] if withheld else [])
        + assessed["eligibility_reasons"]
        + list(blockers),
        findings=findings,
        plan=assessed,
        requires=assessed["requires"],
        acceptance_blockers=blockers,
        candidate=candidate,
        evaluated_input=effective,
        work_units=budget.used,
    )


def minimum_advance(
    engine_input: EngineInput,
    adjustments: PlanAdjustments | None = None,
    advance_date: date | None = None,
) -> MinimumAdvance:
    """The exact smallest customer advance for the saved plan (with any other stated changes),
    paid on ``advance_date`` (default: the saved advance date, else order date +
    ``deposit_lead_days`` from the input; the source is reported). Raises PlanInputError for an
    adjustment that cannot be represented, including a stated advance (it is what is solved)."""
    if adjustments is not None and adjustments.advance is not None:
        raise PlanInputError("E-ADVANCE-IS-SOLVED", "The advance is what this calculation finds.")
    engine_input = EngineInput.model_validate(engine_input.model_dump(mode="python"))
    effective = apply_adjustments(engine_input, adjustments)
    payload = effective.model_dump(mode="json", exclude_none=True)
    sim = json.loads(json.dumps(payload))
    sim["owner"]["max_supplier_extension_days"] = None
    target = effective.owner.target_scenario

    def review(code):
        missing = missing_costs(payload)
        return MinimumAdvance.model_validate(
            {
                "status": "review", "reason": code, "method": "none", "monotonic": False,
                "monotonicity_notes": [], "proven_minimum": False, "target_scenario": target,
                "net_value_minor": 0, "advance_date": None, "advance_date_source": None,
                "policy_limit_minor": None, "policy_blockers": [], "financial_minimum": None,
                "policy_minimum": None, "one_unit_below_feasible": None,
                "policy_one_unit_below_ok": None, "evaluations": 0, "amounts_evaluated": [],
                "data_completeness": "incomplete" if missing else "complete",
                "missing_inputs": missing, "minimum_is_lower_bound": False,
            }
        )

    try:
        _, blocks = validate_case(sim)
        if blocks:
            return review(blocks[0]["code"])
        admit(sim)
        result = minimum_advance_case(
            payload, _strategy(adjustments), advance_date, plan_requirements(engine_input, adjustments)
        )
    except (CancellationConflict, Unsupported) as e:
        return review(e.code)
    except AnalysisLimit as e:
        return review(str(e))
    return MinimumAdvance.model_validate(result)
