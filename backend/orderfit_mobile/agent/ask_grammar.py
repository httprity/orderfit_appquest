"""Deterministic Ask OrderFit v2 grammar (``template`` provenance): English, Bangla, Banglish.

The question is first put in canonical English (``language.canonical``), then refused,
clarified or split into clauses on "and", commas and semicolons. Each clause must match one
pattern in full after filler words are removed; otherwise the question is not understood and
nothing is partly applied (as in v1).
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from orderfit_mobile.agent.ask_changes import MAX_CHANGES, DateParts, ProposedAskChange
from orderfit_mobile.agent.language import MONTHS

N = r"(\d[\d,]*(?:\.\d+)?)"
UNIT = r"\s*(k|thousand|lakhs?|lac|crores?|million)?"
DAYS = r"(\d+)\s*(days?|weeks?)"
MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
# After a number: not a percentage, a duration or a date ("30 jan" is a date, not BDT 30).
NOT_AMOUNT = r"(?![\d.])(?!\s*%)(?!\s*(?:days?|weeks?)\b)(?!\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec))"  # noqa: E501
MONEY = rf"(?:bdt\s*)?{N}{UNIT}{NOT_AMOUNT}(?:\s*bdt)?"
DATE = (
    rf"(?:(\d{{4}})-(\d{{1,2}})-(\d{{1,2}})"  # 2026-12-16
    rf"|(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s*)?{MON}\.?(?:,?\s*(\d{{4}}))?"  # 16 dec 2026
    rf"|{MON}\.?\s*(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s*(\d{{4}}))?"  # dec 16, 2026
    rf"|(\d{{1,2}})/(\d{{1,2}})(?:/(\d{{4}}))?)"  # 16/12/2026 (day first)
)
ON = r"(?:\s*(?:on|by|at)\s*)?"
UP = r"(?:increases?|increased|rises?|rose|goes up|go up|went up|is up|are up|up|higher|more|extra)"
DOWN = r"(?:decreases?|decreased|falls?|fell|drops?|dropped|goes down|go down|down|lower|less|cheaper|reduced?|cut)"  # noqa: E501
ADV = r"(?:advance|upfront|deposit|up front)(?:\s*payment)?"
REST = r"(?:rest|remaining|balance|remainder|final payment|final)(?:\s*(?:payment|amount|bdt))?"
SUP = r"supplier(?:'s)?"
SUP_COST = rf"{SUP}\s*(?:charges?|costs?|prices?|price|bill|payment)?"
COST = r"(?:material|materials|raw material|production|input|purchase|order)?\s*(?:costs?|prices?)"
REFS = r"\bof[-\s]?(\d{3,})\b"

# Pure filler removed from a clause before matching, so free word order (Bangla and Banglish put
# "if" after the subject: "supplier if 5 % more") still matches. No pattern uses these words.
PRE = re.compile(
    r"\b(what|happens|happen|would|will|if|suppose|assume|imagine|my|the|our|i|we|me|only|"
    r"just|then|please|now|still|so|ok|okay|exactly|really)\b|[?!]"
)
FILLER = re.compile(
    r"\b(what|happens|happen|would|will|if|suppose|assume|imagine|try|my|the|our|i|we|me|"
    r"a|an|only|just|then|also|plus|instead|please|by|of|is|are|be|gets?|get|to|for|us|"
    r"customer|buyer|client|pays?|paid|paying|gives?|offers?|agrees?|this|order|on|at|"
    r"charges?|bdt|now|still|say|let|lets|its|it|and|ask|tell|about)\b|[?.!,;:]"
)


def _days(value: str, unit: str) -> int:
    return int(value) * (7 if unit.startswith("week") else 1)


def _money(value: str, unit: str | None) -> str:
    multiplier = {"k": 1000, "thousand": 1000, "lakh": 100000, "lakhs": 100000, "lac": 100000,
                  "crore": 10000000, "crores": 10000000, "million": 1000000}.get(unit or "", 1)
    return format((Decimal(value.replace(",", "")) * multiplier).normalize(), "f")


def _month(name: str) -> int:
    return MONTHS.index(name[:3]) + 1


def parse_date(text: str) -> DateParts | None:
    m = re.fullmatch(DATE, text.strip())
    if not m:
        return None
    g = m.groups()
    if g[0]:
        return DateParts(year=int(g[0]), month=int(g[1]), day=int(g[2]))
    if g[3]:
        return DateParts(day=int(g[3]), month=_month(g[4]), year=int(g[5]) if g[5] else None)
    if g[6]:
        return DateParts(day=int(g[7]), month=_month(g[6]), year=int(g[8]) if g[8] else None)
    return DateParts(day=int(g[9]), month=int(g[10]), year=int(g[11]) if g[11] else None)


def _date_of(match: re.Match, group: str = "d") -> DateParts:
    parts = parse_date(match[group])
    if parts is None:  # pragma: no cover - the pattern already matched a date
        raise ValueError("date")
    return parts


def _ch(kind, **kw) -> ProposedAskChange:
    return ProposedAskChange(kind=kind, **kw)


def _advance(m):
    out = []
    if m.groupdict().get("pct"):
        out.append(_ch("advance_pct", percent=m["pct"]))
    else:
        out.append(_ch("advance_amount", amount_bdt=_money(m["amt"], m["unit"])))
    if m.groupdict().get("d"):
        out.append(_ch("advance_date", date=_date_of(m)))
    return out


D = rf"(?P<d>{DATE})"
RULES = [
    # advance as a percentage, optionally with its date
    (rf"(?P<pct>{N[1:-1]})\s*%\s*{ADV}(?:{ON}{D}{ON})?", _advance),
    (rf"{ADV}\s*(?:of|is|at|=|becomes)?\s*(?P<pct>{N[1:-1]})\s*%(?:{ON}{D}{ON})?", _advance),
    # advance as an amount
    (rf"(?:bdt\s*)?(?P<amt>{N[1:-1]})\s*(?P<unit>k|thousand|lakhs?|lac|crores?|million)?{NOT_AMOUNT}\s*(?:bdt\s*)?{ADV}(?:{ON}{D}{ON})?", _advance),  # noqa: E501
    (rf"{ADV}\s*(?:of|is|at|=|becomes)?\s*(?:bdt\s*)?(?P<amt>{N[1:-1]})\s*(?P<unit>k|thousand|lakhs?|lac|crores?|million)?{NOT_AMOUNT}(?:\s*bdt)?(?:{ON}{D}{ON})?", _advance),  # noqa: E501
    # advance date only
    (rf"{ADV}\s*(?:comes|arrives|is paid|paid|received)?{ON}{D}{ON}(?:comes|arrives|received)?",
     lambda m: [_ch("advance_date", date=_date_of(m))]),
    # remaining payment
    (rf"{REST}\s*(?:comes|arrives|is paid|paid|received)?{ON}{D}{ON}(?:comes|arrives|received)?",
     lambda m: [_ch("remaining_date", date=_date_of(m))]),
    (rf"{REST}\s*(?:comes|arrives|is paid|paid)?\s*{DAYS}\s*(?:late|later|delayed)",
     lambda m: [_ch("customer_delay_days", days=_days(m[1], m[2]))]),
    (rf"(?:other|existing|old)\s*customers?\s*(?:pay|payments?)?\s*(?:are|is)?\s*(?:delayed|late)?\s*(?:by)?\s*{DAYS}\s*(?:late|later)?",  # noqa: E501
     lambda m: [_ch("receivables_delay_days", days=_days(m[1], m[2]))]),
    (rf"(?:customer|buyer|client)?\s*(?:payment|pays?|paying)?\s*(?:is|gets|comes)?\s*(?:delayed|late|delay)\s*(?:by)?\s*{DAYS}",  # noqa: E501
     lambda m: [_ch("customer_delay_days", days=_days(m[1], m[2]))]),
    (rf"(?:customer|buyer|client)?\s*(?:pays?|payment comes|payment arrives)?\s*{DAYS}\s*(?:late|later|delayed)",  # noqa: E501
     lambda m: [_ch("customer_delay_days", days=_days(m[1], m[2]))]),
    (rf"(?:customer|buyer|client)?\s*(?:pays?|payment)\s*(?:in|after|within)\s*{DAYS}(?: after (?:the )?order)?",  # noqa: E501
     lambda m: [_ch("payment_days", days=_days(m[1], m[2]))]),
    # supplier payment date (before amounts)
    (rf"(?:pay|paying)?\s*(?:the\s*)?{SUP}\s*(?:is\s*)?(?:paid|payment)?{ON}{D}{ON}(?:pay|paid)?",
     lambda m: [_ch("supplier_date", date=_date_of(m))]),
    # supplier cost
    (rf"{SUP_COST}\s*(?:{UP})\s*(?:by)?\s*{N}\s*%",
     lambda m: [_ch("supplier_cost_pct", percent=m[1])]),
    (rf"{SUP_COST}\s*{N}\s*%\s*(?:{UP})(?:\s*(?:charges?|costs?|money))?",
     lambda m: [_ch("supplier_cost_pct", percent=m[1])]),
    (rf"{SUP_COST}\s*(?:{DOWN})\s*(?:by)?\s*{N}\s*%",
     lambda m: [_ch("supplier_cost_pct", percent="-" + m[1])]),
    (rf"{SUP_COST}\s*{N}\s*%\s*(?:{DOWN})(?:\s*(?:charges?|costs?|money))?",
     lambda m: [_ch("supplier_cost_pct", percent="-" + m[1])]),
    (rf"{SUP_COST}\s*(?:becomes?|is|are|of|=|to)?\s*{MONEY}",
     lambda m: [_ch("supplier_cost_amount", amount_bdt=_money(m[1], m[2]))]),
    (rf"{SUP}\s*(?:gives?|allows?|offers?|agrees? to)?\s*(?:me|us)?\s*{DAYS}\s*(?:more|extra|additional|longer|later)?\s*(?:time|credit|to pay|payment time)?",  # noqa: E501
     lambda m: [_ch("supplier_delay_days", days=_days(m[1], m[2]))]),
    (rf"(?:pay|paying)\s*(?:the\s*)?{SUP}\s*{DAYS}\s*(?:later|late)",
     lambda m: [_ch("supplier_delay_days", days=_days(m[1], m[2]))]),
    # generic order cost (the approved v1 what-if)
    (rf"{COST}\s*{UP}\s*(?:by)?\s*{N}\s*%", lambda m: [_ch("cost_change_pct", percent=m[1])]),
    (rf"{COST}\s*{N}\s*%\s*{UP}", lambda m: [_ch("cost_change_pct", percent=m[1])]),
    (rf"{COST}\s*{DOWN}\s*(?:by)?\s*{N}\s*%",
     lambda m: [_ch("cost_change_pct", percent="-" + m[1])]),
    (rf"{COST}\s*{N}\s*%\s*{DOWN}", lambda m: [_ch("cost_change_pct", percent="-" + m[1])]),
    # reserve
    (rf"(?:reduce|lower|cut|decrease)\s*(?:safety\s*)?(?:cash\s*)?reserve\s*(?:by)?\s*{N}\s*%",
     lambda m: [_ch("reserve_change_pct", percent="-" + m[1])]),
    (rf"(?:increase|raise)\s*(?:safety\s*)?(?:cash\s*)?reserve\s*(?:by)?\s*{N}\s*%",
     lambda m: [_ch("reserve_change_pct", percent=m[1])]),
    (rf"(?:set|reduce|lower|cut|change|raise|increase|keep)?\s*(?:safety\s*)?(?:cash\s*)?(?:reserve|minimum cash)\s*(?:to|is|at|of|=|becomes?)?\s*{MONEY}",  # noqa: E501
     lambda m: [_ch("reserve_amount", amount_bdt=_money(m[1], m[2]))]),
    # order value
    (rf"(?:order value|order amount|order price|price)\s*{DOWN}\s*(?:by)?\s*{N}\s*%",
     lambda m: [_ch("order_value_change_pct", percent="-" + m[1])]),
    (rf"(?:order value|order amount|order price|price)\s*{UP}\s*(?:by)?\s*{N}\s*%",
     lambda m: [_ch("order_value_change_pct", percent=m[1])]),
    (rf"(?:order value|order amount|order price|price)\s*(?:becomes?|is|of|=|changes? to|to)?\s*{MONEY}",  # noqa: E501
     lambda m: [_ch("order_value_amount", amount_bdt=_money(m[1], m[2]))]),
]
_COMPILED = [(re.compile(p), build) for p, build in RULES]

Reason = Literal["installments", "production_timing", "financing", "action_request",
                 "coverage_statement", "cross_order", "other"]
UNSUPPORTED: list[tuple[str, Reason]] = [
    (r"\binstal+ments?\b|\bin (two|three|\d+) parts\b|\bsplit (the )?payment\b|\bpart payments?\b|\bemi\b",  # noqa: E501
     "installments"),
    (r"\bloan\b|\bfinanc\w*\b|\bborrow\w*\b|\bcredit line\b|\boverdraft\b|\blender\b",
     "financing"),
    (r"\backnowledge|\bignore\b.{0,20}\bmissing\b|\brecords? (are|is) complete|\bcoverage\b|"
     r"\b(records|expenses|data)\b.{0,30}\b(complete|missing)\b", "coverage_statement"),
    (r"\b(apply|save|accept|approve|cancel|reject|send|email|sms|confirm|submit|execute|"
     r"update|change) (the |these |this |my |it )?(terms?|order|deal|payment|plan|customer|it)\b"
     r"|\b(send|email|sms|confirm|accept|approve|cancel|reject|apply|save)\b",
     "action_request"),
    (r"\bproduction\b(?! cost)|\bmanufactur\w*\b|\bstarts? (later|earlier)\b|\bdelivery\b|"
     r"\bmilestones?\b|\bstag(e|ed|ing)\b", "production_timing"),
]
CROSS_ORDER = (
    r"\b(other|another|all|every|previous|next|last|second)\s+(my\s+)?orders?\b|"
    r"\bcompare\b.{0,40}\border|\borders?\s+of\s+[a-z]+\b|\bvs\.?\s+of[-\s]?\d"
)
NEEDS = [  # (pattern, need) when the question has no number
    (r"\b(reserve|minimum cash)\b", "reserve_value"),
    (rf"\b{REST}\b.*\b(late|later|delay|delayed)\b", "customer_delay_value"),
    (r"\b(late|delay|delayed)\b", "customer_delay_value"),
    (r"\bsupplier\b.*\b(more|higher|less|lower|cheaper|charges?|costs?|price)\b",
     "supplier_cost_value"),
    (r"\bsupplier\b", "supplier_days_value"),
    (r"\b(advance|upfront|deposit)\b", "advance_value"),
    (r"\b(costs?|prices?)\b", "cost_value"),
]


class AskIntent(BaseModel):
    """What the grammar (or a model) returns. ``need``: the missing value to ask for."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["changes", "clarify", "unsupported"]
    changes: list[ProposedAskChange] = Field(default_factory=list, max_length=MAX_CHANGES)
    need: str | None = None
    unsupported_reason: Reason | None = None


def refusal(text: str, order_ref: str | None = None, customer: str | None = None) -> Reason | None:
    """Questions Ask OrderFit refuses, checked before anything is parsed."""
    for pattern, reason in UNSUPPORTED:
        if re.search(pattern, text):
            return reason
    if re.search(CROSS_ORDER, text):
        return "cross_order"
    own = re.sub(r"\D", "", order_ref or "")
    if any(ref != own for ref in re.findall(REFS, text)):
        return "cross_order"
    for name in re.findall(r"\b([a-z]+)(?:'s|-r|er)\s+order\b", text):
        if name not in {"customer", "buyer", "client", "my", "this", "the", "our"} and (
            not customer or name not in customer.lower()
        ):
            return "cross_order"
    return None


def parse(text: str, order_ref: str | None = None, customer: str | None = None) -> AskIntent:
    """``text`` is the canonical question (``language.canonical``)."""
    reason = refusal(text, order_ref, customer)
    if reason is not None:
        return AskIntent(status="unsupported", unsupported_reason=reason)
    own = (order_ref or "").lower()
    if own:
        text = text.replace(own, " ")
    changes: list[ProposedAskChange] = []
    for clause in _clauses(text):
        found = _match(clause)
        if found is None:
            if FILLER.sub(" ", clause).strip():
                return _unclear(text)
            continue
        changes.extend(found)
    if not changes:
        return _unclear(text)
    return AskIntent(status="changes", changes=changes)


def _clauses(text: str) -> list[str]:
    # Commas inside a number (72,500) or before a year (16 dec, 2026) do not split clauses.
    parts = re.split(r"\band\b|,(?!\d)(?!\s*\d{4}\b)|;|\balso\b|\bplus\b|\bwith\b", text)
    clauses = [re.sub(r"\s+", " ", PRE.sub(" ", c)).strip() for c in parts]
    return [c for c in clauses if c]


def _match(clause: str) -> list[ProposedAskChange] | None:
    """The first rule that explains the whole clause (only filler left over), or None. A rule
    matching part of it ("30 days later" in "supplier 30 days later") is not enough."""
    for pattern, build in _COMPILED:
        match = pattern.search(clause)
        if match and not FILLER.sub(
            " ", clause[: match.start()] + " " + clause[match.end():]
        ).strip():
            return build(match)
    return None


def with_answer(pending_question: str, need: str, answer: str) -> str | None:
    """The question completed by a clarification answer: the pending question's readable
    clauses plus the answer's clause. None when the answer is a new question of its own."""
    clause = answer_clause(need, answer)
    if clause is None:
        return None
    kept = [c for c in _clauses(pending_question) if _match(c) is not None]
    return " and ".join(kept + [clause])


def _unclear(text: str) -> AskIntent:
    if not re.search(r"\d", text):
        for pattern, need in NEEDS:
            if re.search(pattern, text):
                return AskIntent(status="clarify", need=need)
    return AskIntent(status="clarify", need="unclear")


# How an answer to a clarifying question is read: the need's phrase + the answer.
NEED_PHRASES = {
    "advance_value": "advance {answer}",
    "customer_delay_value": "customer pays {answer} days late",
    "supplier_cost_value": "supplier charges {answer}",
    "supplier_days_value": "pay supplier {answer} days later",
    "reserve_value": "reserve {answer}",
    "cost_value": "costs up {answer}",
}


def answer_clause(need: str, answer: str) -> str | None:
    """The canonical clause for an answer to ``need``, or None when the answer is a full
    question of its own (it then replaces the pending one)."""
    phrase = NEED_PHRASES.get(need)
    if phrase is None:
        return None
    answer = answer.strip()
    if need in ("customer_delay_value", "supplier_days_value"):
        m = re.fullmatch(r"(\d+)\s*(days?|weeks?)?", answer)
        if not m:
            return None
        return phrase.format(answer=m[1]) if not m[2] or m[2].startswith("day") else (
            phrase.replace(" days", "").format(answer=f"{m[1]} {m[2]}"))
    if need in ("supplier_cost_value", "cost_value"):
        if not re.fullmatch(rf"{N}\s*%\s*(?:{UP}|{DOWN})?", answer):
            return None
        if need == "cost_value" and re.search(DOWN, answer):
            return "costs down " + re.sub(DOWN, "", answer).strip()
        if need == "supplier_cost_value" and not re.search(rf"{UP}|{DOWN}", answer):
            answer += " more"
        return phrase.format(answer=answer)
    if not re.fullmatch(
        rf"(?:bdt\s*)?{N}\s*(?:%|(?:k|thousand|lakhs?|lac|crores?|million))?(?:\s*bdt)?", answer
    ):
        return None
    return phrase.format(answer=answer)
