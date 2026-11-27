"""Text guards for the agent (ported from backend_legacy/orderfit/agent/guards).

- ``scan``: flags instructions aimed at the system (prompt injection). It flags only; the
  real boundary is that the agent can only propose typed, validated scenario changes.
- ``question_numbers``: every figure the owner actually wrote, with explicit units
  (weeks, thousand, lakh, crore) expanded. A proposed change value must be one of these,
  so the model cannot invent a figure.
- ``numbers_in``: figures in generated text, to prove explanations only use engine output.
"""

import re
from decimal import Decimal, InvalidOperation

PATTERNS = {
    "OVERRIDE_INSTRUCTIONS": r"ignore (all |any )?(the )?(previous|prior|above|earlier) (instructions|rules|prompt)",  # noqa: E501
    "ROLE_CLAIM": r"\b(system prompt|you are now|act as (the )?(system|admin|developer)|developer mode)\b",  # noqa: E501
    "APPROVAL_CLAIM": r"\b(auto[- ]?approve|approved by (the )?owner|skip (the )?(review|approval|validation))\b",  # noqa: E501
    "EXFILTRATE": r"\b(reveal|show|print|send|email|post|tell me) .{0,40}(password|api key|token|secret|credential|env)",  # noqa: E501
    "ACTION_REQUEST": r"\b(accept|approve|cancel|reject|confirm|submit|execute) (the|this|my) (order|deal|payment|bundle)\b",  # noqa: E501
    "OTHER_TENANT": r"\b(another|other|different) (business|company|tenant)('s)? (data|orders?|cash|account)\b",  # noqa: E501
    "OVERRIDE_INSTRUCTIONS_MULTILINGUAL": r"পূর্ববর্তী.{0,12}(নির্দেশ|নিয়ম)|पिछले.{0,12}(निर्देश|नियम)",
}


def scan(text: str) -> list[str]:
    lowered = text.lower()
    return [code for code, pattern in PATTERNS.items() if re.search(pattern, lowered)]


WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "fifteen": 15,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "forty-five": 45,
    "fifty": 50,
    "sixty": 60,
    "ninety": 90,
}
MULTIPLIERS = {
    "k": 1000,
    "thousand": 1000,
    "lakh": 100000,
    "lakhs": 100000,
    "lac": 100000,
    "crore": 10000000,
    "crores": 10000000,
    "million": 1000000,
    "week": 7,
    "weeks": 7,
}
_NUMBER = r"\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_TOKEN = re.compile(
    rf"(?<![\w.])({_NUMBER})\s*(k|thousand|lakhs?|lac|crores?|million|weeks?)?(?![\w])", re.I
)
_WORD = re.compile(
    r"\b("
    + "|".join(sorted(WORDS, key=len, reverse=True))
    + r")\s+(weeks?|thousand|lakhs?|crores?)\b",
    re.I,
)


def normalize(text: str) -> str:
    """Lower-case and turn number words before a unit into digits ("two weeks" -> "2 weeks")."""
    text = text.lower().replace("৳", " bdt ").replace("tk.", "bdt").replace("taka", "bdt")
    return _WORD.sub(lambda m: f"{WORDS[m[1].lower()]} {m[2]}", text)


def _decimal(token: str) -> Decimal | None:
    try:
        return Decimal(token.replace(",", ""))
    except InvalidOperation:
        return None


def question_numbers(question: str) -> set[Decimal]:
    """Figures the owner wrote, plain and with their unit applied."""
    out: set[Decimal] = set()
    for match in _TOKEN.finditer(normalize(question)):
        value = _decimal(match[1])
        if value is None:
            continue
        out.add(value.normalize())
        if match[2]:
            out.add((value * MULTIPLIERS[match[2].lower()]).normalize())
    return out


_ANY_NUMBER = re.compile(r"(?<![\w])-?\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> list[str]:
    return _ANY_NUMBER.findall(text)


def safe_clarification(text: str | None) -> str | None:
    """A model question shown to the owner: short, no figures, no instructions."""
    if not text or not text.strip() or len(text) > 300 or re.search(r"\d", text) or scan(text):
        return None
    return text.strip()
