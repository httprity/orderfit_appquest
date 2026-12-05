"""Deterministic what-if grammar (``template`` provenance). No network, no guessing.

The question is split into clauses on "and", commas and semicolons. Each clause must match
one supported pattern in full (after filler words are removed); otherwise the whole
question is reported as not understood rather than partly applied.
"""

from __future__ import annotations

import re

from orderfit_mobile.agent.changes import ModelIntent, ProposedChange
from orderfit_mobile.agent.guards import normalize

N = r"(\d[\d,]*(?:\.\d+)?)"
UNIT = r"\s*(k|thousand|lakhs?|lac|crores?|million)?"
DAYS = r"(\d+)\s*(days?|weeks?)"
MONEY = rf"(?:bdt\s*)?{N}{UNIT}(?:\s*bdt)?"
UP = r"(?:increases?|increased|rises?|rose|goes up|go up|went up|is up|are up|up|higher|more)"
DOWN = r"(?:decreases?|decreased|falls?|fell|drops?|dropped|goes down|go down|down|lower|less|cheaper|reduced?|cut)"  # noqa: E501
COST = (
    r"(?:material|materials|raw material|supplier|production|input|purchase)?\s*(?:costs?|prices?)"
)

FILLER = re.compile(
    r"\b(what|happens|happen|would|will|if|suppose|assume|imagine|try|my|the|our|i|we|me|"
    r"a|an|only|just|then|also|plus|instead|please|by|of|is|are|be|gets?|get|to|for|us|"
    r"customer|buyer|client|pays?|paid|gives?|offers?|agrees?)\b|[?.!]"
)


def _days(value: str, unit: str) -> int:
    return int(value) * (7 if unit.startswith("week") else 1)


def _money(value: str, unit: str | None) -> str:
    multiplier = {
        "k": 1000,
        "thousand": 1000,
        "lakh": 100000,
        "lakhs": 100000,
        "lac": 100000,
        "crore": 10000000,
        "crores": 10000000,
        "million": 1000000,
    }.get(unit or "", 1)
    from decimal import Decimal

    return format((Decimal(value.replace(",", "")) * multiplier).normalize(), "f")


# (pattern, builder) — builder returns a ProposedChange or a marker string.
RULES = [
    (rf"wastage\s*{N}\s*%", lambda m: ProposedChange(kind="wastage_bps", percent=m[1])),
    *[
        (
            rf"{label}\s*{direction}\s*(?:by)?\s*{N}\s*%",
            lambda m, kind=kind, sign=sign: ProposedChange(kind=kind, percent=sign + m[1]),
        )
        for label, kind in [
            ("fabric price", "fabric_price_bps"),
            ("order quantity", "quantity_bps"),
            ("exchange rate", "exchange_rate_bps"),
        ]
        for direction, sign in [(UP, ""), (DOWN, "-")]
    ],
    (
        rf"(?:other|existing|old)\s*customers?\s*(?:pay|payments?)\s*(?:are|is)?\s*(?:delayed|late)?\s*(?:by)?\s*{DAYS}\s*(?:late|later)?",
        lambda m: ProposedChange(kind="receivables_delay_days", days=_days(m[1], m[2])),
    ),
    (
        rf"(?:customer|buyer|client)?\s*(?:pays?|gives?|offers?|puts?)?\s*{N}\s*(?:%|percent)\s*(?:advance|deposit|upfront|in advance)(?: payment)?",  # noqa: E501
        lambda m: ProposedChange(kind="deposit_pct", percent=m[1]),
    ),
    (
        rf"(?:advance|deposit|upfront payment)\s*(?:of|is|at|becomes|=)?\s*{N}\s*(?:%|percent)",
        lambda m: ProposedChange(kind="deposit_pct", percent=m[1]),
    ),
    (
        rf"(?:customer|buyer|client)?\s*(?:payment|pays?|paying)?\s*(?:is|gets|comes)?\s*(?:delayed|late|delay)\s*(?:by)?\s*{DAYS}",
        lambda m: ProposedChange(kind="customer_delay_days", days=_days(m[1], m[2])),
    ),
    (
        rf"(?:customer|buyer|client)?\s*(?:pays?|payment comes|payment arrives)\s*{DAYS}\s*(?:late|later)",  # noqa: E501
        lambda m: ProposedChange(kind="customer_delay_days", days=_days(m[1], m[2])),
    ),
    (
        rf"(?:customer|buyer|client)?\s*(?:pays?|payment)\s*(?:in|after|within)\s*{DAYS}(?: after (?:the )?order)?",  # noqa: E501
        lambda m: ProposedChange(kind="payment_days", days=_days(m[1], m[2])),
    ),
    (
        rf"{COST}\s*{UP}\s*(?:by)?\s*{N}\s*(?:%|percent)",
        lambda m: ProposedChange(kind="cost_change_bps", percent=m[1]),
    ),
    (
        rf"{COST}\s*{DOWN}\s*(?:by)?\s*{N}\s*(?:%|percent)",
        lambda m: ProposedChange(kind="cost_change_bps", percent="-" + m[1]),
    ),
    (
        rf"{COST}\s*(?:becomes?|is|are|of|=)\s*{MONEY}",
        lambda m: ProposedChange(kind="supplier_cost_minor", amount_bdt=_money(m[1], m[2])),
    ),
    (
        rf"supplier\s*(?:gives?|allows?|offers?|agrees? to)?\s*(?:me|us)?\s*{DAYS}\s*(?:more|extra|additional|longer)?\s*(?:time|credit|to pay|payment time)?",  # noqa: E501
        lambda m: ProposedChange(kind="supplier_extension_days", days=_days(m[1], m[2])),
    ),
    (
        rf"(?:pay|paying)\s*supplier\s*{DAYS}\s*(?:later|late)",
        lambda m: ProposedChange(kind="supplier_extension_days", days=_days(m[1], m[2])),
    ),
    (
        rf"(?:reduce|lower|cut|decrease)\s*(?:(?:my|the|our)\s*)?(?:safety\s*)?(?:cash\s*)?reserve\s*(?:by)?\s*{N}\s*(?:%|percent)",
        lambda m: ProposedChange(kind="reserve_change_bps", percent="-" + m[1]),
    ),
    (
        rf"(?:increase|raise)\s*(?:(?:my|the|our)\s*)?(?:safety\s*)?(?:cash\s*)?reserve\s*(?:by)?\s*{N}\s*(?:%|percent)",
        lambda m: ProposedChange(kind="reserve_change_bps", percent=m[1]),
    ),
    (
        rf"(?:set|reduce|lower|cut|change|raise|increase|keep)?\s*(?:safety\s*)?(?:cash\s*)?(?:reserve|minimum cash)\s*(?:to|is|at|of|=|becomes?)\s*{MONEY}",  # noqa: E501
        lambda m: ProposedChange(kind="reserve_minor", amount_bdt=_money(m[1], m[2])),
    ),
    (
        rf"(?:order value|order amount|price|order price)\s*{DOWN}\s*(?:by)?\s*{N}\s*(?:%|percent)",
        lambda m: ProposedChange(kind="order_value_change_bps", percent="-" + m[1]),
    ),
    (
        rf"(?:order value|order amount|price|order price)\s*{UP}\s*(?:by)?\s*{N}\s*(?:%|percent)",
        lambda m: ProposedChange(kind="order_value_change_bps", percent=m[1]),
    ),
    (
        rf"(?:order value|order amount|order price|price)\s*(?:becomes?|is|of|=|changes? to)\s*{MONEY}",  # noqa: E501
        lambda m: ProposedChange(kind="order_value_minor", amount_bdt=_money(m[1], m[2])),
    ),
]
UNSUPPORTED = [
    (
        r"\binstal+ments?\b|\bin (two|three|\d+) parts\b|\bsplit (the )?payment\b|\bpart payments?\b",  # noqa: E501
        "installments",
    ),
    (
        r"\bproduction\b|\bmanufactur\w*\b|\bstarts? (later|earlier)\b|\bdelivery\b",
        "production_timing",
    ),
    (r"\bloan\b|\bfinanc\w*\b|\bborrow\w*\b|\bcredit line\b|\boverdraft\b", "financing"),
    (r"\b(accept|approve|cancel|reject|send|email|confirm)\b", "action_request"),
]
NEEDS_NUMBER = [
    (
        r"\breserve\b",
        "By how much should the safety reserve change? Give an amount or a percentage.",
    ),
    (r"\b(late|delay|delayed)\b", "How many days late would the payment be?"),
    (r"\b(costs?|prices?)\b", "By what percentage, or to what amount, would the cost change?"),
    (r"\b(advance|deposit)\b", "What advance percentage should I check?"),
    (r"\bsupplier\b", "How many extra days would the supplier give you?"),
]
NOT_UNDERSTOOD = (
    "I could not understand that safely. Try one of: a customer advance percentage, the "
    "customer paying some days late, a cost change in percent, extra supplier days, or a "
    "new safety reserve amount."
)


def parse(question: str) -> ModelIntent:
    text = normalize(question)
    for pattern, reason in UNSUPPORTED:
        if re.search(pattern, text):
            return ModelIntent(status="unsupported", unsupported_reason=reason)
    clauses = [
        c.strip() for c in re.split(r"\band\b|,|;|\balso\b|\bplus\b|\bwith\b", text) if c.strip()
    ]
    changes: list[ProposedChange] = []
    for clause in clauses:
        for pattern, build in RULES:
            match = re.search(pattern, clause)
            if match:
                leftover = FILLER.sub(" ", clause[: match.start()] + " " + clause[match.end() :])
                if leftover.strip():
                    return _unclear(text)
                changes.append(build(match))
                break
        else:
            if FILLER.sub(" ", clause).strip():
                return _unclear(text)
    if not changes:
        return _unclear(text)
    return ModelIntent(status="changes", changes=changes)


def _unclear(text: str) -> ModelIntent:
    if not re.search(r"\d", text):
        for pattern, question in NEEDS_NUMBER:
            if re.search(pattern, text):
                return ModelIntent(status="clarify", clarification=question)
    return ModelIntent(status="clarify", clarification=NOT_UNDERSTOOD)
