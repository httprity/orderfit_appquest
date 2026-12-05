"""Integration helpers (engine-0.8.0; no calculation change): read-only views over results
the engine already calculated, for the backend and the app. Nothing here simulates cash or
computes a financial figure of its own; every number is copied from an engine result.

- ``required_coverage(engine_input, adjustments=None)``: the cash-records coverage date the
  verdict depends on (P-06), with the same methodology as the coverage gate. It never sets,
  defaults or acknowledges coverage.
- ``explicit_terms(engine_input)``: the saved legacy terms as an explicit payment plan, so
  exact-plan evaluation and the minimum advance can run on a mapper-built input. Reported
  through notices; it never changes the saved plan's figures.
- ``summarize(result)``: one stable, frontend-friendly summary of an ``analyse`` result or an
  exact-plan evaluation. The user-facing conclusion comes from the separated assessment only;
  the legacy decision fields are carried along and any disagreement is reported, never shown
  as a second conclusion.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from orderfit_mobile.engine.analyse import analyse
from orderfit_mobile.engine.models import (
    AdvanceTerm,
    Date,
    EngineInput,
    Frozen,
    MinimumAdvance,
    PaymentPlan,
    PlanAssessment,
    RemainingTerm,
    Result,
    ScenarioView,
)
from orderfit_mobile.engine.plan import (
    PlanAdjustments,
    PlanEvaluation,
    PlanInputError,
    evaluate_plan,
)

SUMMARY_VERSION = "orderfit.summary.v1"


class Notice(Frozen):
    code: str
    message: str


# ---------------------------------------------------------------- A. required coverage


class CoverageRequirement(Frozen):
    """What the verdict needs from the owner's cash-records statement.

    ``status``: the P-06 coverage status of the stated coverage (``complete``,
    ``acknowledged_gap``, ``incomplete``, ``unverified``, ``missing``), or ``not_determined``
    when the evaluation stopped before coverage could be assessed (``reason``).
    ``required_through`` is the same date the gate uses; stating coverage never changes it,
    because coverage only decides whether the calculated verdict is published.
    """

    status: str
    reason: str | None
    required_through: Date | None
    required_by: str | None
    covered_through: Date | None
    acknowledged_through: Date | None
    estimated_through: Date | None
    gap_days: int | None
    blocking: bool
    scope: Literal["order_evaluation", "plan"]
    calculator_version: str
    input_hash: str


def _coverage_requirement(cov: dict | None, scope, version, digest, reason=None):
    def day(key):
        value = (cov or {}).get(key)
        return date.fromisoformat(value) if isinstance(value, str) else value

    if not cov:
        return CoverageRequirement(
            status="not_determined", reason=reason or "EVALUATION_STOPPED_BEFORE_COVERAGE",
            required_through=None, required_by=None, covered_through=None,
            acknowledged_through=None, estimated_through=None, gap_days=None, blocking=True,
            scope=scope, calculator_version=version, input_hash=digest,
        )
    return CoverageRequirement(
        status=cov["status"],
        reason=None,
        required_through=day("required_through"),
        required_by=cov.get("required_by"),
        covered_through=day("covered_through"),
        acknowledged_through=day("acknowledged_through"),
        estimated_through=day("estimated_through"),
        gap_days=cov.get("gap_days"),
        blocking=bool(cov.get("blocking")),
        scope=scope,
        calculator_version=version,
        input_hash=digest,
    )


def required_coverage(
    engine_input: EngineInput, adjustments: PlanAdjustments | None = None
) -> CoverageRequirement:
    """The coverage date the verdict depends on.

    Without ``adjustments``: the order evaluation (``analyse``: the order as offered and the
    recommended plan, across the verdict scenarios). With ``adjustments``: that exact plan
    (``evaluate_plan``). Both run the normal evaluation once; nothing extra is searched.
    """
    if adjustments is not None:
        ev = evaluate_plan(engine_input, adjustments)
        reason = ev.findings[0]["code"] if ev.coverage is None and ev.findings else None
        return _coverage_requirement(
            ev.coverage, "plan", ev.calculator_version, ev.input_hash, reason
        )
    result = analyse(engine_input)
    cov = result.diagnostics.get("coverage") if isinstance(result.diagnostics, dict) else None
    reason = None if cov else (_first_code(result) or result.decision.upper())
    return _coverage_requirement(
        cov, "order_evaluation", result.calculator_version, result.input_hash, reason
    )


def _first_code(result: Result) -> str | None:
    escalations = result.diagnostics.get("escalations") if isinstance(result.diagnostics, dict) else None
    if escalations and isinstance(escalations[0], dict):
        return escalations[0].get("code")
    return None


# ---------------------------------------------------------------- explicit terms


class ExplicitTerms(Frozen):
    engine_input: EngineInput
    converted: bool
    notices: list[Notice]


def explicit_terms(engine_input: EngineInput) -> ExplicitTerms:
    """The input with its saved customer terms as an explicit payment plan.

    Legacy terms are one receipt at ``anchor + days`` with no advance; that is exactly
    ``advance 0, remaining = anchor + days``, so the saved plan's figures do not change. A
    legacy per-advance discount rule (``deposit_discount_bps*``) applies only to advances the
    grid search creates. It has no agreed amount, so the explicit plan does not apply it to a
    new advance (approved decision: no implicit discounts); the notice
    ``LEGACY_ADVANCE_DISCOUNT_RULE_NOT_APPLIED`` says so. Raises ``PlanInputError`` when the
    saved terms cannot be represented exactly (unknown remaining-payment anchor).
    """
    engine_input = EngineInput.model_validate(engine_input.model_dump(mode="python"))
    order = engine_input.order
    if order.payment_plan is not None:
        return ExplicitTerms(engine_input=engine_input, converted=False, notices=[])
    terms = order.terms
    if terms is None or terms.anchor not in ("order", "invoice", "delivery"):
        raise PlanInputError("E-MISSING-ANCHOR", "The saved remaining-payment anchor is unknown.")
    if order.anchor_dates.get(terms.anchor) is None:
        raise PlanInputError(
            "E-MISSING-ANCHOR", f"The saved terms are relative to the {terms.anchor} date, "
            "which is not given."
        )
    notices = []
    if order.deposit_discount_bps or order.deposit_discount_bps_per_10pct:
        notices.append(Notice(
            code="LEGACY_ADVANCE_DISCOUNT_RULE_NOT_APPLIED",
            message="The input carries a discount rule for advances (not an agreed discount). "
            "The saved terms have no advance, so they are unchanged; a new advance is evaluated "
            "without a discount. A discount is applied only when it is agreed as an amount.",
        ))
    raw = engine_input.model_dump(mode="python")
    raw["order"]["terms"] = None
    raw["order"]["deposit_discount_bps"] = 0
    raw["order"]["deposit_discount_bps_per_10pct"] = 0
    raw["order"]["payment_plan"] = PaymentPlan(
        advance=AdvanceTerm(bps=0),
        remaining=RemainingTerm(anchor=terms.anchor, days=terms.days),
    ).model_dump(mode="python")
    return ExplicitTerms(
        engine_input=EngineInput.model_validate(raw), converted=True, notices=notices
    )


# ---------------------------------------------------------------- B. summary


Status = Literal["safe", "adjust", "review", "unsafe", "not_safe"]


class ScenarioFigures(Frozen):
    """One scenario of one plan, in the prototype's terms. Copied from ``ScenarioView``."""

    scenario: Literal["base", "downside", "severe"]
    label: str
    lowest_cash_minor: int
    lowest_cash_date: Date
    above_reserve_minor: int  # headroom over the effective floor; negative = below it
    extra_cash_needed_minor: int  # largest funding gap the order causes (0 = none)
    first_shortfall_date: Date | None  # first day the order causes a shortfall
    days_below_reserve: int  # days the order causes or deepens a shortfall
    reserve_protected: bool
    order_feasible: bool
    pre_existing_shortfall: bool
    final_cash_minor: int


class PlanFigures(Frozen):
    plan_id: str
    role: Literal["current", "recommended", "plan", "minimum_advance", "outside_policy"]
    financial_risk: Literal["safe", "existing_shortfall", "unsafe"]
    target_scenario: Literal["base", "downside", "severe"]
    headline: ScenarioFigures  # the target scenario
    scenarios: list[ScenarioFigures]
    order_value_minor: int
    discount_minor: int
    net_value_minor: int
    advance_minor: int
    advance_bps: int | None
    advance_date: Date | None
    remaining_minor: int
    remaining_date: Date | None
    supplier_extension_days: int
    supplier_charges_minor: int  # explicit fixed supplier charges of the plan
    supplier_surcharge_minor: int  # the extension rule's surcharge
    financing_kind: Literal["none", "offer", "hypothetical"]
    financing_minor: int
    total_repayment_minor: int
    repayment_date: Date | None
    net_profit_minor: int
    financing_cost_minor: int
    policy_compliant: bool
    policy_violations: list[dict]
    financially_eligible: bool
    eligibility_reasons: list[str]
    requires: list[str]
    acceptance_blockers: list[str]
    eligible_to_accept: bool
    cash_schedule: list[dict]


class MinimumAdvanceView(Frozen):
    status: str
    result_kind: str
    proven_minimum: bool
    minimum_is_lower_bound: bool
    reason: str | None
    advance_date: Date | None
    advance_date_source: str | None
    policy_limit_minor: int | None
    policy_blockers: list[str]
    # The smallest advance that works within every policy (None when none does).
    within_policy_minor: int | None
    within_policy_display_bps: int | None
    # The smallest advance that works financially, whether or not a policy allows it.
    financial_minor: int | None
    financial_display_bps: int | None
    net_value_minor: int
    received_minor: int


class CoverageView(Frozen):
    status: str | None
    blocking: bool
    required_through: Date | None
    required_by: str | None
    covered_through: Date | None
    acknowledged_through: Date | None
    gap_days: int | None


class LegacyView(Frozen):
    """The pre-0.6.0 fields, for clients that still read them. Never a second conclusion:
    ``consistent`` is False when they say something else, with the differences named."""

    decision: str | None
    recommended_plan_id: str | None
    consistent: bool
    differences: list[str]


class FinancialSummary(Frozen):
    schema_version: Literal["orderfit.summary.v1"] = SUMMARY_VERSION
    kind: Literal["order_evaluation", "plan_evaluation"]
    calculator_version: str
    input_hash: str
    # One user-facing conclusion. Order: safe / adjust / review / unsafe (the assessment's
    # product state). Exact plan: safe / not_safe / review (no alternative is searched).
    status: Status
    status_reason: str
    verdict: Literal["final", "qualified", "withheld", "none"]
    qualified: bool
    conditions: list[str]
    evaluation_status: str
    data_completeness: Literal["complete", "incomplete"]
    missing_inputs: list[str]
    coverage: CoverageView
    known_shortfall: bool
    shortfall_is_lower_bound: bool
    eligible_to_apply: bool
    eligibility_reasons: list[str]
    current_plan: PlanFigures | None
    recommended_plan: PlanFigures | None
    recommendation_source: str | None
    outside_policy_plan_ids: list[str]
    minimum_advance: MinimumAdvanceView | None
    messages: list[Notice]
    legacy: LegacyView | None


def _scenario(v: ScenarioView) -> ScenarioFigures:
    return ScenarioFigures(
        scenario=v.scenario,
        label=v.label,
        lowest_cash_minor=v.lowest_balance_minor,
        lowest_cash_date=v.lowest_date,
        above_reserve_minor=v.headroom_minor,
        extra_cash_needed_minor=v.max_funding_gap_minor,
        first_shortfall_date=v.first_order_caused_shortfall_date,
        days_below_reserve=v.order_caused_shortfall_days,
        reserve_protected=v.reserve_protected,
        order_feasible=v.order_feasible,
        pre_existing_shortfall=v.pre_existing_shortfall,
        final_cash_minor=v.final_balance_minor,
    )


def plan_figures(plan: PlanAssessment, role: str) -> PlanFigures:
    t = plan.terms
    scenarios = [_scenario(v) for v in plan.scenarios]
    headline = next(s for s in scenarios if s.scenario == plan.target_scenario)
    charges = sum(c.amount_minor or 0 for c in t.costs if c.kind == "supplier_charge")
    return PlanFigures(
        plan_id=plan.plan_id,
        role=role,
        financial_risk=plan.financial_risk,
        target_scenario=plan.target_scenario,
        headline=headline,
        scenarios=scenarios,
        order_value_minor=t.order_value_minor,
        discount_minor=t.discount_minor,
        net_value_minor=t.net_value_minor,
        advance_minor=t.advance_minor,
        advance_bps=t.advance_bps,
        advance_date=t.advance_date,
        remaining_minor=t.remaining_minor,
        remaining_date=t.remaining_date,
        supplier_extension_days=t.supplier_extension_days,
        supplier_charges_minor=charges,
        supplier_surcharge_minor=plan.surcharge_minor,
        financing_kind=t.financing_kind,
        financing_minor=t.financing_minor,
        total_repayment_minor=t.total_repayment_minor,
        repayment_date=t.repayment_date,
        net_profit_minor=plan.net_profit_minor,
        financing_cost_minor=plan.financing_cost_minor,
        policy_compliant=plan.policy_compliant,
        policy_violations=[v.model_dump(mode="json") for v in plan.policy_violations],
        financially_eligible=plan.financially_eligible,
        eligibility_reasons=list(plan.eligibility_reasons),
        requires=list(plan.requires),
        acceptance_blockers=list(plan.acceptance_blockers),
        eligible_to_accept=plan.eligible_to_accept,
        cash_schedule=[e.model_dump(mode="json") for e in plan.cash_schedule],
    )


def minimum_view(m: MinimumAdvance | None) -> MinimumAdvanceView | None:
    if m is None:
        return None
    pol, fin = m.policy_minimum, m.financial_minimum
    return MinimumAdvanceView(
        status=m.status,
        result_kind=m.result_kind,
        proven_minimum=m.proven_minimum,
        minimum_is_lower_bound=m.minimum_is_lower_bound,
        reason=m.reason,
        advance_date=m.advance_date,
        advance_date_source=m.advance_date_source,
        policy_limit_minor=m.policy_limit_minor,
        policy_blockers=list(m.policy_blockers),
        within_policy_minor=pol.amount_minor if pol else None,
        within_policy_display_bps=pol.display_bps if pol else None,
        financial_minor=fin.amount_minor if fin else None,
        financial_display_bps=fin.display_bps if fin else None,
        net_value_minor=m.net_value_minor,
        received_minor=m.received_minor,
    )


def _coverage_view(cov: dict | None) -> CoverageView:
    cov = cov or {}

    def day(key):
        value = cov.get(key)
        return date.fromisoformat(value) if isinstance(value, str) else value

    return CoverageView(
        status=cov.get("status"),
        blocking=bool(cov.get("blocking")) if cov else False,
        required_through=day("required_through"),
        required_by=cov.get("required_by"),
        covered_through=day("covered_through"),
        acknowledged_through=day("acknowledged_through"),
        gap_days=cov.get("gap_days"),
    )


def _messages(items) -> list[Notice]:
    out, seen = [], set()
    for item in items or []:
        if not isinstance(item, dict) or "code" not in item:
            continue
        key = (item["code"], item.get("message"))
        if key in seen:
            continue
        seen.add(key)
        out.append(Notice(code=str(item["code"]), message=str(item.get("message") or item["code"])))
    return out


LEGACY_FOR_STATE = {
    "Safe": {"accept_as_is"},
    "Adjust": {"accept_with_changes"},
    "Unsafe": {"decline_or_renegotiate"},
}


def _summarize_result(result: Result) -> FinancialSummary:
    a = result.assessment
    diag = result.diagnostics if isinstance(result.diagnostics, dict) else {}
    if a is None:  # pre-0.6.0 results never reach here; kept total for safety
        raise ValueError("result has no assessment")
    state = a.product_state
    status = state.lower()
    publication = diag.get("decision_status")
    if a.evaluation_status != "verdict":
        verdict = "withheld" if a.evaluation_status == "withheld" else "none"
    else:
        verdict = publication if publication in ("final", "qualified") else "final"
    current = plan_figures(a.current_plan, "current") if a.current_plan else None
    recommended = plan_figures(a.alternative, "recommended") if a.alternative else None
    differences = []
    legacy_ok = LEGACY_FOR_STATE.get(state)
    if state == "Review":
        if result.decision in ("accept_as_is", "accept_with_changes", "decline_or_renegotiate"):
            differences.append("LEGACY_DECISION_PUBLISHED_WHILE_UNDER_REVIEW")
    elif legacy_ok is not None and result.decision not in legacy_ok:
        differences.append("LEGACY_DECISION_DIFFERS")
    if state == "Adjust" and result.recommended and recommended is not None:
        if result.recommended != recommended.plan_id:
            differences.append("LEGACY_RECOMMENDATION_DIFFERS")
    expected_ids = {"Safe": {None, "accept_as_is"}}.get(state, {None, "decline"})
    if state != "Adjust" and result.recommended not in expected_ids:
        differences.append("LEGACY_RECOMMENDATION_DIFFERS")
    return FinancialSummary(
        kind="order_evaluation",
        calculator_version=result.calculator_version,
        input_hash=result.input_hash,
        status=status,
        status_reason=a.state_reason,
        verdict=verdict,
        qualified=a.qualified,
        conditions=list(a.conditions),
        evaluation_status=a.evaluation_status,
        data_completeness=a.data_completeness,
        missing_inputs=list(a.missing_inputs),
        coverage=_coverage_view(diag.get("coverage")),
        known_shortfall=a.known_shortfall,
        shortfall_is_lower_bound=a.shortfall_is_lower_bound,
        eligible_to_apply=a.eligible_to_apply,
        eligibility_reasons=list(a.eligibility_reasons),
        current_plan=current,
        recommended_plan=recommended,
        recommendation_source=a.alternative_source,
        outside_policy_plan_ids=list(a.outside_policy_plan_ids),
        minimum_advance=minimum_view(a.minimum_advance),
        messages=_messages(diag.get("escalations")),
        legacy=LegacyView(
            decision=result.decision,
            recommended_plan_id=result.recommended,
            consistent=not differences,
            differences=differences,
        ),
    )


def _summarize_plan(ev: PlanEvaluation) -> FinancialSummary:
    status = {"safe": "safe", "not_safe": "not_safe", "review": "review"}[ev.plan_verdict]
    if ev.plan_verdict == "review":
        reason = {
            "withheld": "missing_input" if ev.missing_inputs else "coverage_withheld",
            "needs_input": "unresolved_input",
            "blocked_data_conflict": "data_conflict",
            "unsupported": "unsupported",
            "analysis_limit": "analysis_limit",
        }.get(ev.evaluation_status, "unresolved_input")
    elif ev.plan_verdict == "safe":
        reason = "plan_safe"
    else:
        unsafe = ev.plan is not None and ev.plan.financial_risk == "unsafe"
        reason = "financially_unsafe" if unsafe else "policy_prohibited"
    if ev.evaluation_status == "verdict":
        verdict = ev.decision_status or "final"
    elif ev.evaluation_status == "withheld":
        verdict = "withheld"
    else:
        verdict = "none"
    return FinancialSummary(
        kind="plan_evaluation",
        calculator_version=ev.calculator_version,
        input_hash=ev.input_hash,
        status=status,
        status_reason=reason,
        verdict=verdict,
        qualified=ev.qualified,
        conditions=list(ev.conditions),
        evaluation_status=ev.evaluation_status,
        data_completeness=ev.data_completeness,
        missing_inputs=list(ev.missing_inputs),
        coverage=_coverage_view(ev.coverage),
        known_shortfall=ev.known_shortfall,
        shortfall_is_lower_bound=ev.shortfall_is_lower_bound,
        eligible_to_apply=ev.eligible_to_apply,
        eligibility_reasons=list(ev.eligibility_reasons),
        current_plan=plan_figures(ev.plan, "plan") if ev.plan else None,
        recommended_plan=None,
        recommendation_source=None,
        outside_policy_plan_ids=[],
        minimum_advance=None,
        messages=_messages(ev.findings),
        legacy=None,
    )


def summarize(result: Result | PlanEvaluation) -> FinancialSummary:
    """The frontend summary of an order evaluation (``analyse``) or of one exact plan."""
    if isinstance(result, PlanEvaluation):
        return _summarize_plan(result)
    if isinstance(result, Result):
        return _summarize_result(result)
    raise TypeError("summarize takes an analyse Result or a PlanEvaluation")
