"""Plain-language explanation of engine results. Deterministic (``template``).

Every figure in a sentence is formatted from an engine field of the response; nothing is
calculated here except a difference of two engine figures in the comparison, which is
also returned as a typed field. A test checks every number against the response.
"""

from __future__ import annotations

from datetime import date

from orderfit_mobile.agent.changes import bdt
from orderfit_mobile.agent.contracts import AssessmentView, ComparisonView
from orderfit_mobile.contracts.evaluations import CounterTermOptionView, ScenarioSummaryView


def _days(n: int) -> str:
    return f"{n} day" if n == 1 else f"{n} days"


def day(value: date) -> str:
    return f"{value.day} {value.strftime('%b %Y')}"


def _scenario(option: CounterTermOptionView, name: str) -> ScenarioSummaryView:
    return next(s for s in option.scenarios if s.scenario == name)


def plan_name(option: CounterTermOptionView) -> str:
    if option.kind == "decline":
        return "without the order"
    parts = []
    if option.deposit_pct:
        parts.append(f"a {option.deposit_pct}% customer advance")
    if option.extension_days:
        parts.append(f"{option.extension_days} extra supplier days")
    return "with " + " and ".join(parts) if parts else "with the order as offered"


def focus_option(view: AssessmentView) -> CounterTermOptionView:
    if view.focus_option_key == view.as_is.option_key:
        return view.as_is
    return next(o for o in view.counter_terms if o.option_key == view.focus_option_key)


def _safety_sentence(option: CounterTermOptionView) -> str:
    base, down, severe = (
        _scenario(option, s).hard_feasible for s in ("base", "downside", "severe")
    )
    lead = f"{plan_name(option).capitalize()}, your cash"
    if base and down and severe:
        return f"{lead} stays above your safety reserve, even if the customer pays late and costs rise."  # noqa: E501
    if base and down:
        return f"{lead} stays above your safety reserve if the customer pays a little late, but not in the worst case."  # noqa: E501
    if base:
        return f"{lead} stays above your safety reserve if the customer pays on time, but not if they pay late."  # noqa: E501
    return f"{lead} falls below your safety reserve even if the customer pays on time."


def explain(updated: AssessmentView, comparison: ComparisonView | None) -> list[str]:
    option = focus_option(updated)
    base = _scenario(option, "base")
    down = _scenario(option, "downside")
    sentences = [_safety_sentence(option)]
    sentences.append(
        f"In the normal case your lowest cash is {bdt(int(base.lowest_balance_minor))} "
        f"on {day(base.lowest_date)}."
    )
    if int(base.max_funding_gap_minor) > 0 and base.first_order_caused_breach_date:
        sentences.append(
            f"You may run short of cash before the customer pays you: you would need about "
            f"{bdt(int(base.max_funding_gap_minor))} more to stay above your reserve, for "
            f"{_days(base.shortage_days)} from {day(base.first_order_caused_breach_date)}."
        )
    elif int(down.max_funding_gap_minor) > 0:
        sentences.append(
            f"If the customer pays late, you could be short by up to "
            f"{bdt(int(down.max_funding_gap_minor))} for {_days(down.shortage_days)}."
        )
    if comparison is not None:
        row = next(s for s in comparison.scenarios if s.scenario == "base")
        change = int(row.lowest_balance_change_minor)
        if change == 0:
            sentences.append("Compared with the confirmed order, your lowest cash does not change.")
        else:
            way = "higher" if change > 0 else "lower"
            sentences.append(
                f"Compared with the confirmed order, your lowest cash is {bdt(abs(change))} {way}."
            )
    rec = updated.recommended_option_key
    if rec and rec != option.option_key:
        best = next((o for o in updated.counter_terms if o.option_key == rec), None)
        if best is not None:
            sentences.append(f"The engine's best option is to go ahead {plan_name(best)}.")
    elif updated.decision == "decline_or_renegotiate" and updated.minimum_change is not None:
        pct = updated.minimum_change.min_deposit_pct
        if pct is not None:
            sentences.append(
                f"The order only becomes safe with a customer advance of at least {pct}%."
            )
        else:
            sentences.append(
                "No customer advance alone makes this order safe; renegotiate the terms."
            )
    return sentences


def short_summary(interpretation: list[str], updated: AssessmentView) -> str:
    """At most 160 plain ASCII characters (one SMS or USSD screen, per Applink limits)."""
    option = focus_option(updated)
    base = _scenario(option, "base")
    parts = [
        f"Risk: {updated.risk_level}.",
        f"Lowest cash {bdt(int(base.lowest_balance_minor))} on {day(base.lowest_date)}.",
    ]
    if int(base.max_funding_gap_minor) > 0:
        parts.append(f"Short {bdt(int(base.max_funding_gap_minor))}.")
    lead = "What-if: " + " ".join(interpretation)
    text = " ".join([lead, *parts])
    if len(text) > 160:
        text = " ".join(["What-if result.", *parts])
    if len(text) > 160:
        text = " ".join(parts[:2])
    return text.encode("ascii", "ignore").decode()[:160]
