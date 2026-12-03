"""Bounded, policy-aware discovery of combined plans (engine-0.8.0).

``analyse`` searches a grid of advance percentages x supplier extensions x financing-offer
amounts. It does not vary the advance date or the remaining-payment date, does not add
supplier charges, and keeps hypothetical financing fixed. ``evaluate_plan`` evaluates one
stated combination but does not look for one. ``recommend_plans`` closes that gap, using only
alternatives the backend supplies as permitted (nothing here invents a negotiable date, a
supplier agreement or available financing):

- customer: the saved terms, plus each permitted advance date and remaining-payment term;
- supplier: no change, plus each supplied option (an extension rule, new dates, explicit fixed
  charges, and whether the supplier has agreed);
- financing: none, plus each supplied draw on an input offer or explicit hypothetical terms.

Every combination is evaluated by the one pipeline. When the advance is negotiable (the input's
search space offers an advance lever, or the caller says so) the exact minimum advance is solved
for the combination (``fit.py``); otherwise the saved advance is evaluated as it is.

Ranking (deterministic, documented): financially eligible plans only, then
1. fewest acceptance blockers (unconfirmed supplier agreement or funding),
2. fewest required changes (customer terms, supplier agreement, funding confirmation),
3. highest net profit,
4. smallest advance,
5. highest resilience, then the combination id.

Search limits: at most ``max_combinations`` combinations (default 32, at most 256); the rest is
not evaluated and the result says so. Optimality is claimed only within the supplied
alternatives and only when every combination was evaluated and every advance result is exact or
the advance was not searched. "None found" is complete only when every combination was
evaluated and each one is proven infeasible or evaluated as not safe; otherwise it is reported
as incomplete, never as proof that no feasible plan exists.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import Field

from orderfit_mobile.engine.models import (
    AdvanceOption,
    Date,
    EngineInput,
    Extension,
    Frozen,
    HypotheticalFinancing,
    PlanAssessment,
    RemainingTerm,
)
from orderfit_mobile.engine.plan import (
    PlanAdjustments,
    PlanFinancing,
    PlanInputError,
    SupplierCharge,
    evaluate_plan,
    minimum_advance,
)
from orderfit_mobile.engine.revision import input_digest
from orderfit_mobile.engine.terms import deposit_levers

OptionId = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")]


class SupplierOption(Frozen):
    id: OptionId
    extension: Extension | None = None
    cost_dates: Annotated[dict[str, Date], Field(max_length=200)] = {}
    supplier_charges: Annotated[list[SupplierCharge], Field(max_length=20)] = []
    agreed: bool = False


class FinancingOption(Frozen):
    id: OptionId
    offer: PlanFinancing | None = None
    hypothetical: HypotheticalFinancing | None = None


class PlanAlternatives(Frozen):
    advance_dates: Annotated[list[Date], Field(max_length=20)] = []
    remaining_terms: Annotated[list[RemainingTerm], Field(max_length=20)] = []
    supplier_options: Annotated[list[SupplierOption], Field(max_length=20)] = []
    financing_options: Annotated[list[FinancingOption], Field(max_length=20)] = []
    # None: negotiable exactly when the input's search space offers an advance lever.
    advance_negotiable: bool | None = None
    max_combinations: Annotated[int, Field(ge=1, le=256)] = 32
    top: Annotated[int, Field(ge=1, le=20)] = 5


class DiscoveredPlan(Frozen):
    rank: int
    combination_id: str
    advance_date: Date | None
    remaining: RemainingTerm | None
    supplier_option_id: str
    financing_option_id: str
    advance: AdvanceOption | None
    advance_result_kind: Literal["exact_minimum", "smallest_found_in_scan", "saved", "none"]
    plan: PlanAssessment


class CombinationOutcome(Frozen):
    combination_id: str
    outcome: Literal[
        "eligible", "outside_policy", "infeasible_proven", "not_found_in_scan", "not_safe",
        "review", "invalid",
    ]
    reason: str | None


class Discovery(Frozen):
    calculator_version: str
    input_hash: str
    status: Literal["found", "none_found_complete", "none_found_incomplete"]
    advance_negotiable: bool
    combinations_total: int
    combinations_evaluated: int
    search_complete: bool
    optimality: Literal["proven_within_supplied_alternatives", "not_proven"]
    plans: list[DiscoveredPlan]
    outcomes: list[CombinationOutcome]
    limitations: list[str]


def _customer_options(alts: PlanAlternatives):
    dates: list[date | None] = [None] + [x for x in alts.advance_dates]
    remaining: list[RemainingTerm | None] = [None] + list(alts.remaining_terms)
    return dates, remaining


def recommend_plans(engine_input: EngineInput, alternatives: PlanAlternatives) -> Discovery:
    from orderfit_mobile.engine.analyse import ENGINE_VERSION  # noqa: PLC0415 (cycle)

    engine_input = EngineInput.model_validate(engine_input.model_dump(mode="python"))
    payload = engine_input.model_dump(mode="json", exclude_none=True)
    negotiable = (
        alternatives.advance_negotiable
        if alternatives.advance_negotiable is not None
        else any(deposit_levers(payload))
    )
    dates, remaining = _customer_options(alternatives)
    if not negotiable:
        dates = [None]  # the advance and its date are not negotiable: nothing to vary
    suppliers = [SupplierOption(id="no_change")] + list(alternatives.supplier_options)
    financing = [FinancingOption(id="none")] + list(alternatives.financing_options)
    combos = [(r, d, s, f) for r in remaining for d in dates for s in suppliers
              for f in financing]
    total = len(combos)
    limit = alternatives.max_combinations
    evaluated = combos[:limit]
    found: list[tuple[tuple, DiscoveredPlan]] = []
    outcomes: list[CombinationOutcome] = []
    exact_everywhere = True
    none_proven = True
    for k, (rem, when, sup, fin) in enumerate(evaluated, 1):
        cid = f"c{k}:{'r' + str(remaining.index(rem)) if rem else 'saved'}:" \
              f"{when.isoformat() if when else 'saved_date'}:{sup.id}:{fin.id}"
        adj = PlanAdjustments(
            remaining=rem,
            cost_dates=dict(sup.cost_dates),
            supplier_charges=list(sup.supplier_charges),
            supplier_extension=sup.extension,
            supplier_agreed=sup.agreed,
            financing=fin.offer,
            hypothetical_financing=fin.hypothetical,
        )
        try:
            if negotiable:
                result = minimum_advance(engine_input, adj, when)
            else:
                result = evaluate_plan(engine_input, adj)
        except PlanInputError as exc:
            outcomes.append(CombinationOutcome(combination_id=cid, outcome="invalid",
                                               reason=exc.code))
            continue
        if negotiable:
            kind = result.result_kind
            if result.status == "feasible_within_policy":
                option = result.policy_minimum
                outcome, reason = "eligible", None
                if kind != "exact_minimum":
                    exact_everywhere = False
            else:
                option = None
                outcome = {
                    "feasible_outside_policy": "outside_policy",
                    "proven_infeasible": "infeasible_proven",
                    "not_found_in_search_space": "not_found_in_scan",
                }.get(result.status, "review")
                reason = result.reason or (",".join(result.policy_blockers) or None)
                if outcome in ("not_found_in_scan", "review"):
                    none_proven = False
                    exact_everywhere = False
            if option is None:
                outcomes.append(CombinationOutcome(combination_id=cid, outcome=outcome,
                                                   reason=reason))
                continue
            plan = option.plan
        else:
            kind = "saved"
            if result.plan_verdict == "review" or result.plan is None:
                none_proven = False
                outcomes.append(CombinationOutcome(
                    combination_id=cid, outcome="review", reason=result.evaluation_status))
                continue
            plan, option = result.plan, None
            if not plan.financially_eligible:
                outcomes.append(CombinationOutcome(
                    combination_id=cid, outcome="not_safe",
                    reason=",".join(plan.eligibility_reasons) or None))
                continue
            outcome = "eligible"
        outcomes.append(CombinationOutcome(combination_id=cid, outcome="eligible", reason=None))
        key = (
            len(plan.acceptance_blockers),
            len(plan.requires),
            -plan.net_profit_minor,
            plan.terms.advance_minor,
            -plan.resilience,
            cid,
        )
        found.append((key, DiscoveredPlan(
            rank=0,
            combination_id=cid,
            advance_date=(option.date if option else plan.terms.advance_date),
            remaining=rem,
            supplier_option_id=sup.id,
            financing_option_id=fin.id,
            advance=option,
            advance_result_kind=kind if kind in ("exact_minimum", "smallest_found_in_scan",
                                                 "saved") else "none",
            plan=plan,
        )))
    found.sort(key=lambda item: item[0])
    plans = [p.model_copy(update={"rank": i}) for i, (_, p) in enumerate(found[: alternatives.top], 1)]
    complete = len(evaluated) == total
    limitations = []
    if not complete:
        limitations.append(f"COMBINATION_LIMIT: {total - len(evaluated)} of {total} not evaluated")
    if not exact_everywhere:
        limitations.append("ADVANCE_NOT_PROVEN_MINIMAL_FOR_SOME_COMBINATIONS")
    if not negotiable:
        limitations.append("ADVANCE_NOT_NEGOTIABLE: saved advance evaluated as given")
    limitations.append("ONLY_SUPPLIED_ALTERNATIVES: other dates, charges or financing not searched")
    if plans:
        status = "found"
    elif complete and none_proven:
        status = "none_found_complete"
    else:
        status = "none_found_incomplete"
    return Discovery(
        calculator_version=ENGINE_VERSION,
        input_hash=input_digest(engine_input),
        status=status,
        advance_negotiable=negotiable,
        combinations_total=total,
        combinations_evaluated=len(evaluated),
        search_complete=complete,
        optimality="proven_within_supplied_alternatives"
        if plans and complete and exact_everywhere
        else "not_proven",
        plans=plans,
        outcomes=outcomes,
        limitations=limitations,
    )
