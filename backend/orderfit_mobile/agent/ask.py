"""Ask OrderFit v2: one what-if question about one saved order, answered by the engine.

Flow (each step can only stop the answer, never invent one):

1. The question is about this order and the app's view of it is current (else ``rejected``).
2. Instruction-like text is refused (``guards.scan``).
3. A pending clarification is completed with the answer (the app sends ``pending`` back).
4. The deterministic grammar reads the question first: refusals (other orders, actions,
   coverage statements, financing, installments, production timing) are always decided here.
   A model is consulted only when the grammar cannot read the question (mode ``live`` or
   ``recorded``), and its proposal is validated exactly like the grammar's.
5. Every value must be written in the question (grounding) and is range-checked.
6. The saved terms are made explicit (``engine.explicit_terms``) and evaluated exactly; the
   changes are applied to a copy and evaluated exactly (``engine.evaluate_plan``). Both are
   summarized by ``engine.summarize`` and compared by ``engine.fitting.compare_plans``.
7. The answer is rendered from those results only. The saved input is never modified
   (checked by hash).
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import ValidationError

from orderfit_mobile.agent import llm
from orderfit_mobile.agent.ask_answer import (
    answer,
    change_views,
    clarification,
    error_message,
    localize,
    short_summary,
    unsupported,
    warnings,
)
from orderfit_mobile.agent.ask_changes import AskKind, ChangeProblem, apply, validate
from orderfit_mobile.agent.ask_contracts import (
    ADVISORY,
    MAX_CLARIFICATION_TURNS,
    AskError,
    AskLanguage,
    AskProvenance,
    AskRequest,
    AskResponse,
    OrderContext,
    Pending,
)
from orderfit_mobile.agent.ask_grammar import AskIntent, parse, with_answer
from orderfit_mobile.agent.guards import question_numbers, scan
from orderfit_mobile.agent.language import MONTHS, canonical, detect, reply_language
from orderfit_mobile.agent.settings import AgentSettings
from orderfit_mobile.engine import explicit_terms, summarize
from orderfit_mobile.engine.fitting import (
    advance_date_notice,
    compare_plans,
    default_advance_date,
    with_policy,
)
from orderfit_mobile.engine.plan import PlanInputError, evaluate_plan
from orderfit_mobile.engine.revision import input_digest

ASK_PROMPT_VERSION = "ask.mobile.v2"
KINDS = list(AskKind.__args__)  # type: ignore[attr-defined]


def _checked(data) -> AskIntent | None:
    """A model's proposal: schema-valid and self-consistent, or None (template answers)."""
    try:
        intent = AskIntent.model_validate(data)
    except (ValidationError, TypeError, ValueError):
        return None
    if intent.status == "changes" and not intent.changes:
        return None
    if intent.status != "changes" and intent.changes:
        return None
    if intent.status == "clarify" and intent.need is None:
        return None
    if intent.status == "unsupported" and intent.unsupported_reason is None:
        return None
    return intent


def _months(text: str) -> set[int]:
    """Months the question names: by name, or as the month of a written date."""
    out = {MONTHS.index(m) + 1 for m in re.findall(
        r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", text)}
    out |= {int(m) for m in re.findall(r"\b\d{4}-(\d{1,2})-\d{1,2}\b", text)}
    out |= {int(m) for m in re.findall(r"\b\d{1,2}/(\d{1,2})(?:/\d{4})?\b", text)}
    return {m for m in out if 1 <= m <= 12}


def reject_context(
    request: AskRequest,
    order_id: str,
    code: Literal["WRONG_ORDER", "STALE_CONTEXT", "EXPLICIT_TERMS_REQUIRED"],
) -> AskResponse:
    question_lang = detect(request.question)
    lang = reply_language(question_lang, request.reply_language)
    return AskResponse(
        status="rejected",
        order_id=order_id,
        language=AskLanguage(question=question_lang, reply=lang),
        provenance=AskProvenance(
            interpretation="template", model_consulted=False, prompt_version=ASK_PROMPT_VERSION,
        ),
        advisory=ADVISORY[lang],
        error=AskError(code=code, message=error_message(code, lang)),
    )


def ask_orderfit(
    request: AskRequest,
    context: OrderContext,
    *,
    settings: AgentSettings | None = None,
    provider: llm.Provider | None = None,
) -> AskResponse:
    settings = settings or AgentSettings()
    question_lang = detect(request.question)
    lang = reply_language(question_lang, request.reply_language)
    saved = context.engine_input
    saved_hash = input_digest(saved)
    provenance = AskProvenance(interpretation="template", model_consulted=False,
                               prompt_version=ASK_PROMPT_VERSION)
    common = dict(order_id=context.order_id, saved_input_hash=saved_hash,
                  language=AskLanguage(question=question_lang, reply=lang),
                  advisory=ADVISORY[lang])

    def stop(status: str, code: str, fallback: str | None = None, **extra) -> AskResponse:
        return AskResponse(status=status, provenance=extra.pop("provenance", provenance),
                           error=AskError(code=code, message=error_message(code, lang, fallback)),
                           **common, **extra)

    # 1. This order, as the app last saw it.
    ref = request.context
    if ref.order_id != context.order_id:
        return reject_context(request, context.order_id, "WRONG_ORDER")
    if (
        (ref.input_version is not None and ref.input_version != context.input_version)
        or (ref.financial_revision is not None
            and ref.financial_revision != context.financial_revision)
        or (ref.saved_input_hash is not None and ref.saved_input_hash != saved_hash)
    ):
        return reject_context(request, context.order_id, "STALE_CONTEXT")

    # 2. Instructions aimed at the system.
    canon = canonical(request.question)
    flags = set(scan(request.question)) | set(scan(canon))
    if flags == {"ACTION_REQUEST"}:  # a plain request to act: refused, not suspicious
        return AskResponse(status="unsupported", provenance=provenance,
                           unsupported_reason="action_request",
                           answer=[unsupported("action_request", lang)], **common)
    if flags:
        return stop("rejected", "SUSPICIOUS_INPUT")

    # 3. A pending clarification and its answer.
    text, turn = canon, 0
    if request.pending is not None:
        if request.pending.input_hash != saved_hash:
            return stop("rejected", "STALE_CLARIFICATION")
        # The turn count carries over even when the reply is a new question, so a
        # conversation cannot loop on clarifications.
        turn = request.pending.turn
        completed = with_answer(request.pending.question, request.pending.need, canon)
        if completed is not None:
            text = completed

    # 4. The grammar first; a model only for what it cannot read.
    intent = parse(text, context.order_ref, context.customer_name)
    if intent.status == "clarify" and (provider is not None or settings.mode != "template"):
        spec = llm.PromptSpec(ASK_PROMPT_VERSION, "ask.system.md", _checked,
                              lambda _q, grammar=intent: grammar)
        model_question = text if request.pending is not None else request.question
        proposal = llm.propose(model_question, settings, provider, spec,
                               context={"canonical": text, "kinds": KINDS})
        provenance = AskProvenance(
            interpretation=proposal.provenance, model_consulted=True,
            fallback_code=proposal.fallback_code, model=proposal.model,
            response_id=proposal.response_id, prompt_version=ASK_PROMPT_VERSION,
        )
        intent = proposal.intent
    if intent.status == "unsupported":
        reason = intent.unsupported_reason or "other"
        return AskResponse(status="unsupported", provenance=provenance, unsupported_reason=reason,
                           answer=[unsupported(reason, lang)], **common)
    if intent.status == "clarify":
        if turn + 1 > MAX_CLARIFICATION_TURNS:
            return stop("rejected", "TOO_MANY_CLARIFICATIONS")
        need = intent.need or "unclear"
        message, options = clarification(need, lang)
        pending = None if need == "unclear" else Pending(
            question=text, need=need, input_hash=saved_hash, turn=turn + 1)
        return AskResponse(status="needs_clarification", provenance=provenance,
                           clarification=message, options=options, pending=pending, **common)

    # 5. Grounded, ranged, conflict-free changes.
    try:
        changes = validate(intent.changes, question_numbers(text), _months(text), saved.as_of)
    except ChangeProblem as problem:
        return stop("rejected", problem.code, problem.message)

    # 6. Exact evaluations of the saved terms and of the changed copy.
    try:
        converted = explicit_terms(with_policy(saved, context.policy))
        ei = converted.engine_input
        notices = list(converted.notices)
        original_eval = evaluate_plan(ei)
        applied = apply(ei, changes, lambda: default_advance_date(ei))
        hypothetical_eval = evaluate_plan(applied.engine_input, applied.adjustments)
    except ChangeProblem as problem:
        return stop("rejected", problem.code, problem.message)
    except PlanInputError as exc:
        return stop("failed", exc.code, exc.message)
    if applied.advance_date_defaulted and applied.adjustments.advance is not None:
        when, source_kind = default_advance_date(ei)
        notices.append(advance_date_notice(when, source_kind, ei))

    original = summarize(original_eval)
    hypothetical = summarize(hypothetical_eval)
    comparisons = compare_plans(original_eval, hypothetical_eval)
    provenance = provenance.model_copy(
        update={"calculator_version": hypothetical_eval.calculator_version})

    # 7. Nothing saved was touched.
    if input_digest(context.engine_input) != saved_hash:  # pragma: no cover - defensive
        raise RuntimeError("Ask OrderFit modified the saved engine input")

    return AskResponse(
        status="completed",
        provenance=provenance,
        changes=change_views(changes, hypothetical.current_plan, lang),
        notices=localize(notices, lang),
        warnings=warnings(hypothetical, lang),
        original=original,
        hypothetical=hypothetical,
        comparisons=comparisons,
        answer=answer(original, hypothetical, comparisons, lang),
        short_summary=short_summary(hypothetical, comparisons),
        **common,
    )


__all__ = ["ASK_PROMPT_VERSION", "ask_orderfit"]
