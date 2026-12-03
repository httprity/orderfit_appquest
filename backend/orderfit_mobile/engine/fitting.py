"""Order-fitting adapter (engine-0.8.0): the payment-adjustment screen in one call.

``fit_order(engine_input, request, policy=None) -> FitResponse``

The revised OrderFit prototype's Order details screen lets the owner change the customer
advance (an amount or a percentage), the advance date, the remaining-payment date, supplier
payment dates and hypothetical financing, see the result against the saved terms, and ask for
the recommended (minimum) advance. This adapter offers exactly those levers:

- ``preview``: one exact plan (``evaluate_plan``), nothing searched;
- ``minimum_advance``: the exact smallest advance with the other stated changes
  (``minimum_advance``), then that plan evaluated exactly;
- ``recommend``: bounded combined-plan discovery (``recommend_plans``) over alternatives the
  backend supplies. It is never run as part of a normal evaluation or preview: the caller asks
  for it, and its combination limit (default 32, at most 256) bounds the work.

Supported levers only. Production staging, work milestones and collecting unrelated
receivables early (an older app mock) are not engine levers and are not offered.

Every figure comes from the engine. The adapter applies no discount (the approved decision:
a discount exists only as an agreed amount, see ``explicit_terms``), assumes no financing and
never changes the saved terms it is given. The saved plan is always evaluated alongside, so
the comparison is original versus hypothetical. Invalid changes raise ``PlanInputError``.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from orderfit_mobile.engine.discover import PlanAlternatives, recommend_plans
from orderfit_mobile.engine.fit import advance_date as engine_advance_date
from orderfit_mobile.engine.fit import as_plan_case
from orderfit_mobile.engine.integration import (
    FinancialSummary,
    MinimumAdvanceView,
    Notice,
    PlanFigures,
    explicit_terms,
    minimum_view,
    plan_figures,
    summarize,
)
from orderfit_mobile.engine.models import (
    AdvanceTerm,
    Bps,
    BusinessPolicy,
    Date,
    EngineInput,
    Extension,
    Frozen,
    HypotheticalFinancing,
    Nonnegative,
    RemainingTerm,
)
from orderfit_mobile.engine.plan import (
    PlanAdjustments,
    PlanEvaluation,
    PlanInputError,
    SupplierCharge,
    evaluate_plan,
    minimum_advance,
)
from orderfit_mobile.engine.revision import input_digest

FIT_VERSION = "orderfit.fit.v1"
Mode = Literal["preview", "minimum_advance", "recommend"]


class AdvanceRequest(Frozen):
    """The customer advance to preview: an exact amount or a percentage (two decimals, half
    up on the net order value). Without ``date`` a non-zero advance is paid on the saved
    advance date, else the order date plus the input's advance lead days (reported)."""

    amount_minor: Nonnegative | None = None
    bps: Bps | None = None
    date: Date | None = None

    @model_validator(mode="after")
    def one_form(self):
        if (self.amount_minor is None) == (self.bps is None):
            raise ValueError("give the advance as either amount_minor or bps, not both")
        return self


class FitRequest(Frozen):
    mode: Mode = "preview"
    advance: AdvanceRequest | None = None
    # minimum_advance / recommend: the date the solved advance is paid (default as above).
    advance_date: Date | None = None
    remaining: RemainingTerm | None = None
    cost_dates: Annotated[dict[str, Date], Field(max_length=200)] = {}
    supplier_extension: Extension | None = None
    supplier_charges: Annotated[list[SupplierCharge], Field(max_length=20)] = []
    supplier_agreed: bool = False
    hypothetical_financing: HypotheticalFinancing | None = None
    alternatives: PlanAlternatives | None = None
    include_series: bool = False

    @model_validator(mode="after")
    def per_mode(self):
        if self.mode != "recommend" and self.alternatives is not None:
            raise ValueError("alternatives are only used in recommend mode")
        if self.mode == "minimum_advance" and self.advance is not None:
            raise ValueError("the advance is what minimum_advance finds; do not give one")
        if self.mode == "preview" and self.advance_date is not None:
            raise ValueError("in preview mode give the advance date inside advance")
        if self.mode == "recommend":
            if self.alternatives is None:
                raise ValueError("recommend mode needs the permitted alternatives")
            changed = (
                self.advance or self.remaining or self.cost_dates or self.supplier_extension
                or self.supplier_charges or self.hypothetical_financing or self.supplier_agreed
            )
            if changed:
                raise ValueError(
                    "in recommend mode every option is given in alternatives; the saved terms "
                    "are the starting point"
                )
        return self


class PlanComparison(Frozen):
    """Saved terms versus the evaluated plan in one scenario. Each change is the difference of
    two engine figures (plan minus saved)."""

    scenario: Literal["base", "downside", "severe"]
    saved_lowest_cash_minor: int
    plan_lowest_cash_minor: int
    lowest_cash_change_minor: int
    saved_above_reserve_minor: int
    plan_above_reserve_minor: int
    saved_days_below_reserve: int
    plan_days_below_reserve: int
    saved_extra_cash_needed_minor: int
    plan_extra_cash_needed_minor: int
    saved_net_profit_minor: int
    plan_net_profit_minor: int
    net_profit_change_minor: int


class DiscoveredPlanView(Frozen):
    rank: int
    combination_id: str
    supplier_option_id: str
    financing_option_id: str
    advance_result_kind: str
    plan: PlanFigures


class DiscoveryView(Frozen):
    status: Literal["found", "none_found_complete", "none_found_incomplete"]
    search_complete: bool
    optimality: str
    advance_negotiable: bool
    combinations_total: int
    combinations_evaluated: int
    limitations: list[str]
    plans: list[DiscoveredPlanView]
    outcomes: list[dict]


class FitResponse(Frozen):
    schema_version: Literal["orderfit.fit.v1"] = FIT_VERSION
    mode: Mode
    calculator_version: str
    source_input_hash: str  # the input as given (before explicit terms)
    notices: list[Notice]
    saved: FinancialSummary  # the saved terms, evaluated exactly
    result: FinancialSummary | None
    result_role: Literal["preview", "minimum_within_policy", "minimum_outside_policy"] | None
    minimum_advance: MinimumAdvanceView | None
    comparisons: list[PlanComparison]
    discovery: DiscoveryView | None
    # Daily cash points (date, trough, close, reserve, floor) of the result plan, or of the
    # saved plan without a result; base and target scenario. Empty unless requested.
    series: dict[str, list[dict]] = {}


def with_policy(engine_input: EngineInput, policy: BusinessPolicy | None) -> EngineInput:
    if policy is None:
        return engine_input
    if engine_input.policy is not None and engine_input.policy != policy:
        raise PlanInputError(
            "E-POLICY-CONFLICT", "The input already carries a different business policy."
        )
    raw = engine_input.model_dump(mode="python")
    raw["policy"] = policy.model_dump(mode="python")
    return EngineInput.model_validate(raw)


def default_advance_date(engine_input: EngineInput):
    case = as_plan_case(engine_input.model_dump(mode="json", exclude_none=True))
    return engine_advance_date(case)


def _adjustments(req: FitRequest, advance: AdvanceTerm | None) -> PlanAdjustments:
    return PlanAdjustments(
        advance=advance,
        remaining=req.remaining,
        cost_dates=dict(req.cost_dates),
        supplier_charges=list(req.supplier_charges),
        supplier_extension=req.supplier_extension,
        supplier_agreed=req.supplier_agreed,
        hypothetical_financing=req.hypothetical_financing,
    )


def compare_plans(saved: PlanEvaluation, plan: PlanEvaluation) -> list[PlanComparison]:
    if saved.plan is None or plan.plan is None:
        return []
    out = []
    for a, b in zip(saved.plan.scenarios, plan.plan.scenarios, strict=True):
        out.append(PlanComparison(
            scenario=a.scenario,
            saved_lowest_cash_minor=a.lowest_balance_minor,
            plan_lowest_cash_minor=b.lowest_balance_minor,
            lowest_cash_change_minor=b.lowest_balance_minor - a.lowest_balance_minor,
            saved_above_reserve_minor=a.headroom_minor,
            plan_above_reserve_minor=b.headroom_minor,
            saved_days_below_reserve=a.order_caused_shortfall_days,
            plan_days_below_reserve=b.order_caused_shortfall_days,
            saved_extra_cash_needed_minor=a.max_funding_gap_minor,
            plan_extra_cash_needed_minor=b.max_funding_gap_minor,
            saved_net_profit_minor=saved.plan.net_profit_minor,
            plan_net_profit_minor=plan.plan.net_profit_minor,
            net_profit_change_minor=plan.plan.net_profit_minor - saved.plan.net_profit_minor,
        ))
    return out


def _series(ev: PlanEvaluation, target: str) -> dict[str, list[dict]]:
    if ev.candidate is None:
        return {}
    wanted = ["base"] + ([target] if target != "base" else [])
    return {
        name: [
            {"date": p.date.isoformat(), "trough_minor": p.candidate_trough,
             "close_minor": p.candidate_close, "reserve_minor": p.reserve,
             "floor_minor": p.effective_floor}
            for p in ev.candidate.series[name]
        ]
        for name in wanted
    }


def _discovery(d) -> DiscoveryView:
    return DiscoveryView(
        status=d.status,
        search_complete=d.search_complete,
        optimality=d.optimality,
        advance_negotiable=d.advance_negotiable,
        combinations_total=d.combinations_total,
        combinations_evaluated=d.combinations_evaluated,
        limitations=list(d.limitations),
        plans=[
            DiscoveredPlanView(
                rank=p.rank,
                combination_id=p.combination_id,
                supplier_option_id=p.supplier_option_id,
                financing_option_id=p.financing_option_id,
                advance_result_kind=p.advance_result_kind,
                plan=plan_figures(p.plan, "plan"),
            )
            for p in d.plans
        ],
        outcomes=[o.model_dump(mode="json") for o in d.outcomes],
    )


def fit_order(
    engine_input: EngineInput, request: FitRequest, policy: BusinessPolicy | None = None
) -> FitResponse:
    """Evaluate the requested payment adjustment against the saved terms.

    ``policy``: the business policy from the backend's settings, when the input does not
    already carry it (a different policy on both raises ``E-POLICY-CONFLICT``).
    """
    source = EngineInput.model_validate(engine_input.model_dump(mode="python"))
    source_hash = input_digest(source)
    converted = explicit_terms(with_policy(source, policy))
    ei = converted.engine_input
    notices = list(converted.notices)
    saved_eval = evaluate_plan(ei)
    target = ei.owner.target_scenario
    result_eval: PlanEvaluation | None = None
    role = None
    minimum = None
    discovery = None

    if request.mode == "preview":
        advance = None
        if request.advance is not None:
            adv = request.advance
            nonzero = bool(adv.amount_minor or adv.bps)
            when = adv.date
            if nonzero and when is None:
                when, source_kind = default_advance_date(ei)
                if when is None:
                    raise PlanInputError(
                        "E-MISSING-ADVANCE-DATE", "Give the date the advance is paid."
                    )
                notices.append(advance_date_notice(when, source_kind, ei))
            advance = AdvanceTerm(amount_minor=adv.amount_minor, bps=adv.bps,
                                  date=when if nonzero else None)
        adj = _adjustments(request, advance)
        result_eval = evaluate_plan(ei, adj)
        role = "preview"
    elif request.mode == "minimum_advance":
        adj = _adjustments(request, None)
        m = minimum_advance(ei, adj, request.advance_date)
        minimum = minimum_view(m)
        if m.advance_date_source == "strategy_space_lead_days" and m.advance_date is not None:
            notices.append(advance_date_notice(m.advance_date, m.advance_date_source, ei))
        option = m.policy_minimum or m.financial_minimum
        if option is not None:
            role = "minimum_within_policy" if m.policy_minimum else "minimum_outside_policy"
            result_eval = evaluate_plan(ei, adj.model_copy(update={
                "advance": AdvanceTerm(amount_minor=option.amount_minor, date=option.date)
                if option.amount_minor else AdvanceTerm(amount_minor=0),
            }))
    else:
        discovery = _discovery(recommend_plans(ei, request.alternatives))

    series = {}
    if request.include_series:
        series = _series(result_eval or saved_eval, target)
    return FitResponse(
        mode=request.mode,
        calculator_version=saved_eval.calculator_version,
        source_input_hash=source_hash,
        notices=notices,
        saved=summarize(saved_eval),
        result=summarize(result_eval) if result_eval is not None else None,
        result_role=role,
        minimum_advance=minimum,
        comparisons=compare_plans(saved_eval, result_eval) if result_eval is not None else [],
        discovery=discovery,
        series=series,
    )


def advance_date_notice(when, source_kind, ei: EngineInput) -> Notice:
    if source_kind == "strategy_space_lead_days":
        return Notice(
            code="ADVANCE_DATE_ASSUMED",
            message=f"The advance is assumed to be paid on {when.isoformat()}: the order date "
            f"plus {ei.strategy_space.deposit_lead_days} days from the evaluation settings. "
            "Give a date to evaluate another one.",
        )
    return Notice(
        code="ADVANCE_DATE_FROM_SAVED_TERMS",
        message=f"The advance is paid on the saved advance date, {when.isoformat()}.",
    )
