"""Public entry point: ``run_what_if(question, confirmed_snapshot, ...)``.

Flow: guard the question -> propose changes (``llm.propose``) -> validate them (typed,
ranged, grounded in the question, conflict-free) -> apply to a deep copy of the confirmed
snapshot -> evaluate original and copy with the single compute boundary
(``services.evaluations.compute_order_evaluation``) -> compare -> explain.

The agent is advisory: it never writes, approves, accepts, cancels or sends anything, and
it never changes the confirmed snapshot it is given. Authentication, tenant checks,
freshness checks and persistence belong to the API route that calls it.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Literal

from orderfit_mobile.agent import changes as change_rules
from orderfit_mobile.agent import explain as explainer
from orderfit_mobile.agent.contracts import (
    AgentContext,
    AssessmentView,
    ComparisonView,
    LanguageInfo,
    Notice,
    ScenarioComparison,
    WhatIfResponse,
)
from orderfit_mobile.agent.guards import question_numbers, scan
from orderfit_mobile.agent.llm import PROMPT_VERSION, Proposal, propose
from orderfit_mobile.agent.provider import Provider
from orderfit_mobile.agent.settings import AgentSettings
from orderfit_mobile.sectors import DEFAULT_SECTOR

MAX_QUESTION_CHARS = 1000
UNSUPPORTED_MESSAGES = {
    "installments": "Splitting the customer payment into instalments is not supported by the engine yet.",  # noqa: E501
    "production_timing": "Changing production or delivery timing is not supported; ask about payment or cost dates instead.",  # noqa: E501
    "financing": "Loans and financing are not part of mobile what-ifs yet.",
    "action_request": "The assistant only explores scenarios. Accepting, cancelling or sending must be done by you in the app.",  # noqa: E501
    "other": "That change is not something the engine can calculate yet.",
}


def _sha(data: dict) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def _default_evaluate():
    # Imported lazily: the single compute boundary lives in Pantha's evaluation service.
    from orderfit_mobile.services.evaluations import (
        EvaluationNonVerdictError,
        compute_order_evaluation,
    )

    def evaluate(snapshot):
        computed = compute_order_evaluation(snapshot)
        if computed.risk_level == "review":
            message = (
                computed.summary.messages[0].message
                if computed.summary and computed.summary.messages
                else "The order needs more input before it can be compared."
            )
            raise EvaluationNonVerdictError("needs_input", "NEEDS_INPUT", message)
        return computed

    return evaluate


def run_what_if(
    question: str,
    confirmed_snapshot: dict,
    *,
    settings: AgentSettings | None = None,
    provider: Provider | None = None,
    evaluate: Callable[[dict], object] | None = None,
    context: AgentContext | None = None,
    series: Literal["updated", "both", "none"] = "updated",
    series_scenarios: tuple[str, ...] = ("base",),
) -> WhatIfResponse:
    """Answer one what-if question about one confirmed order snapshot.

    ``confirmed_snapshot`` is the stored confirmed snapshot payload that the backend
    already evaluates. ``evaluate`` defaults to ``compute_order_evaluation``; tests may
    inject another callable with the same contract. ``series`` and ``series_scenarios``
    choose which daily cash series to include (each scenario is a few hundred points).
    """
    settings = settings or AgentSettings()
    evaluate = evaluate or _default_evaluate()
    original_hash = _sha(confirmed_snapshot)
    base = {"context": context, "original_snapshot_sha256": original_hash}

    def stop(status, proposal: Proposal | None, code, message, warnings=(), **extra):
        return WhatIfResponse(
            status=status,
            provenance=proposal.provenance if proposal else "template",
            language=_language(proposal),
            error=Notice(code=code, message=message) if status in ("rejected", "failed") else None,
            warnings=[*_fallback_warning(proposal), *warnings],
            **base,
            **extra,
        )

    question = (question or "").strip()
    if not question or len(question) > MAX_QUESTION_CHARS:
        return stop(
            "rejected",
            None,
            "INVALID_QUESTION",
            f"Ask a question of 1 to {MAX_QUESTION_CHARS} characters.",
        )
    flags = scan(question)
    if flags:
        return stop(
            "rejected",
            None,
            "INSTRUCTION_REJECTED",
            "The question asks the assistant to do something outside a what-if "
            "scenario. It only explores scenarios and never takes actions.",
            warnings=[Notice(code=f, message="Flagged and ignored.") for f in flags],
        )

    proposal = propose(
        question, settings, provider, sector=confirmed_snapshot.get("sector", DEFAULT_SECTOR)
    )
    intent = proposal.intent
    allowed = question_numbers(question)
    try:
        if intent.status != "changes":
            raise _Stop(intent.status)
        validated = change_rules.validate(intent.changes, allowed)
    except _Stop:
        validated = None
    except change_rules.ChangeProblem as problem:
        validated, rejected_by = None, problem
        # A model proposal that fails validation gets one deterministic second opinion.
        if proposal.provenance != "template":
            proposal = Proposal(
                intent=_template_intent(question), provenance="template", fallback_code=problem.code
            )
            intent = proposal.intent
            if intent.status == "changes":
                try:
                    validated = change_rules.validate(intent.changes, allowed)
                except change_rules.ChangeProblem as again:
                    rejected_by = again
        if validated is None and intent.status == "changes":
            return stop(
                "needs_clarification",
                proposal,
                rejected_by.code,
                rejected_by.message,
                clarification=rejected_by.message,
            )
    if validated is None:
        if intent.status == "unsupported":
            reason = intent.unsupported_reason or "other"
            return stop(
                "unsupported",
                proposal,
                "UNSUPPORTED",
                UNSUPPORTED_MESSAGES[reason],
                unsupported_reason=reason,
                clarification=UNSUPPORTED_MESSAGES[reason],
            )
        return stop(
            "needs_clarification", proposal, "CLARIFY", "", clarification=intent.clarification
        )

    try:
        scenario_snapshot, deposit = change_rules.apply(confirmed_snapshot, validated)
    except change_rules.ChangeProblem as problem:
        return stop(
            "needs_clarification",
            proposal,
            problem.code,
            problem.message,
            clarification=problem.message,
            applied_changes=validated,
        )

    try:
        original_eval = evaluate(confirmed_snapshot)
    except Exception as exc:  # noqa: BLE001 - reported, never hidden
        return stop(
            "failed",
            proposal,
            getattr(exc, "code", "EVALUATION_FAILED"),
            "The confirmed order could not be evaluated: " + getattr(exc, "message", str(exc)),
            applied_changes=validated,
        )
    try:
        updated_eval = evaluate(scenario_snapshot)
    except Exception as exc:  # noqa: BLE001
        return stop(
            "failed",
            proposal,
            getattr(exc, "code", "EVALUATION_FAILED"),
            "The changed scenario could not be evaluated: " + getattr(exc, "message", str(exc)),
            applied_changes=validated,
        )
    if _sha(confirmed_snapshot) != original_hash:  # defence in depth; apply() deep-copies
        raise RuntimeError("confirmed snapshot was modified")

    warnings = _fallback_warning(proposal)
    updated_key = _focus_key(updated_eval, deposit, warnings, "updated")
    # The comparison is always against the confirmed order as offered.
    original_key = original_eval.as_is.option_key
    wanted = tuple(x for x in series_scenarios if x in ("base", "downside", "severe"))
    original = _assessment(original_eval, original_key, wanted if series == "both" else ())
    updated = _assessment(updated_eval, updated_key, wanted if series != "none" else ())
    comparison = _compare(original, updated)
    interpretation = [c.description for c in validated]
    return WhatIfResponse(
        status="completed",
        provenance=proposal.provenance,
        language=_language(proposal),
        interpretation=interpretation,
        applied_changes=validated,
        engine_version=updated_eval.engine_version,
        scenario_snapshot_sha256=_sha(scenario_snapshot),
        original=original,
        updated=updated,
        comparison=comparison,
        explanation=explainer.explain(updated, comparison),
        short_summary=explainer.short_summary(interpretation, updated),
        warnings=warnings,
        **base,
    )


class _Stop(Exception):
    pass


def _template_intent(question: str):
    from orderfit_mobile.agent import templates

    return templates.parse(question)


def _language(proposal: Proposal | None) -> LanguageInfo:
    if proposal is None:
        return LanguageInfo(prompt_version=PROMPT_VERSION)
    return LanguageInfo(
        prompt_version=PROMPT_VERSION,
        model=proposal.model,
        response_id=proposal.response_id,
        fallback_code=proposal.fallback_code,
    )


def _fallback_warning(proposal: Proposal | None) -> list[Notice]:
    if proposal is None or proposal.fallback_code is None:
        return []
    return [
        Notice(
            code="AI_FALLBACK",
            message=f"Answered by the built-in rules instead of the AI ({proposal.fallback_code}).",
        )
    ]


def _focus_key(ev, deposit: int | None, warnings: list[Notice], label: str) -> str:
    if deposit is None or deposit == ev.as_is.deposit_pct:
        return ev.as_is.option_key
    match = next(
        (o for o in ev.counter_terms if o.deposit_pct == deposit and o.extension_days == 0), None
    )
    if match is None:
        listed = sorted({o.deposit_pct for o in ev.counter_terms})
        warnings.append(
            Notice(
                code="DEPOSIT_OPTION_NOT_LISTED",
                message=f"A {deposit}% advance is not among the options the engine recommends "
                "for this order (it is either not safe enough or another option is better on "
                "both profit and safety). Listed advances: "
                + (", ".join(f"{p}%" for p in listed) if listed else "none")
                + ".",
            )
        )
        return ev.as_is.option_key
    return match.option_key


def _assessment(ev, focus_key: str, scenarios: tuple[str, ...]) -> AssessmentView:
    points = ev.series_by_option.get(focus_key) or ev.series_by_option[ev.as_is.option_key]
    return AssessmentView(
        decision=ev.decision,
        risk_level=ev.risk_level,
        target_resilience_level=ev.target_resilience_level,
        reason_codes=list(ev.reason_codes),
        recommended_option_key=ev.recommended_option_key,
        minimum_change=ev.minimum_change,
        baseline=list(ev.baseline),
        as_is=ev.as_is,
        counter_terms=list(ev.counter_terms),
        focus_option_key=focus_key,
        focus_series={name: points[name] for name in scenarios},
        alerts=list(ev.alerts),
        assumptions=list(ev.assumptions),
    )


def _compare(original: AssessmentView, updated: AssessmentView) -> ComparisonView:
    before, after = explainer.focus_option(original), explainer.focus_option(updated)
    rows = []
    for name in ("base", "downside", "severe"):
        a = next(s for s in before.scenarios if s.scenario == name)
        b = next(s for s in after.scenarios if s.scenario == name)
        rows.append(
            ScenarioComparison(
                scenario=name,
                original_lowest_balance_minor=a.lowest_balance_minor,
                updated_lowest_balance_minor=b.lowest_balance_minor,
                lowest_balance_change_minor=str(
                    int(b.lowest_balance_minor) - int(a.lowest_balance_minor)
                ),
                original_max_funding_gap_minor=a.max_funding_gap_minor,
                updated_max_funding_gap_minor=b.max_funding_gap_minor,
                original_shortage_days=a.shortage_days,
                updated_shortage_days=b.shortage_days,
                original_hard_feasible=a.hard_feasible,
                updated_hard_feasible=b.hard_feasible,
            )
        )
    return ComparisonView(
        original_option_key=before.option_key,
        updated_option_key=after.option_key,
        original_risk_level=original.risk_level,
        updated_risk_level=updated.risk_level,
        original_decision=original.decision,
        updated_decision=updated.decision,
        original_profit_minor=before.base_incremental_profit_minor,
        updated_profit_minor=after.base_incremental_profit_minor,
        scenarios=rows,
    )


__all__ = ["run_what_if"]
