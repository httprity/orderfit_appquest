"""Language handling for Ask OrderFit v2: English, Bangla and Banglish.

- ``normalize_digits``: Bangla numerals (০-৯) become ASCII digits.
- ``detect``: the question's language style (``en``, ``bn`` for Bangla script, ``banglish``).
- ``canonical``: one lower-case English form of the question (Bangla and Banglish words mapped
  to the English words the grammar knows). Words it does not know are left as they are, so the
  grammar reports them as not understood instead of guessing.
- ``money`` / ``day`` / ``digits``: figures formatted for a reply in English or Bangla. Money
  uses lakh grouping (৳7,25,000) like the app; Bangla replies use Bangla numerals.

No figure is created here: formatting only renders engine values.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

Lang = Literal["en", "bn", "banglish"]
Reply = Literal["en", "bn"]

BN_DIGITS = "০১২৩৪৫৬৭৮৯"
_TO_ASCII = str.maketrans(BN_DIGITS, "0123456789")
_TO_BN = str.maketrans("0123456789", BN_DIGITS)
BANGLA = re.compile(r"[ঀ-৲৴-৿]")  # Bangla script, not the ৳ sign
_B = r"[ঀ-৿]*"  # Bangla suffixes (কে, এর, র, তে, ...) after a known stem

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
BN_MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট",
             "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]

# Bangla script: (pattern, English). Order matters: longer phrases first.
BN_WORDS = [
    (r"অর্ডার" + _B + r"\s*(?:মূল্য|দাম|ভ্যালু)", " order value "),
    (r"নির্দেশ" + _B, " instructions "),
    (r"পূর্ববর্তী", " previous "),
    (r"অন্য\s*অর্ডার" + _B, " other orders "),
    (r"সব\s*অর্ডার" + _B, " all orders "),
    (r"অন্য" + _B, " other "),
    (r"বাকি\s*টাকা", " remaining "),
    (r"বাকি", " remaining "),
    (r"কাস্টমার" + _B + "|ক্রেতা" + _B + "|গ্রাহক" + _B, " customer "),
    (r"সরবরাহকারী" + _B + "|সাপ্লায়ার" + _B, " supplier "),
    (r"অগ্রিম|এডভান্স|অ্যাডভান্স", " advance "),
    (r"রিজার্ভ" + _B + "|সংরক্ষিত\\s*নগদ", " reserve "),
    (r"খরচ" + _B + "|দাম" + _B, " cost "),
    (r"শতাংশ|পার্সেন্ট|পারসেন্ট", " % "),
    (r"সপ্তাহ" + _B, " weeks "),
    (r"দিন" + _B, " days "),
    (r"লাখ|লক্ষ", " lakh "),
    (r"হাজার", " thousand "),
    (r"টাকা" + _B, " bdt "),
    (r"দেরি" + _B, " late "),
    (r"বেশি", " more "),
    (r"কম(?![ঀ-৿])", " less "),
    (r"পরে", " later "),
    (r"আগে", " earlier "),
    (r"তারিখ" + _B, " on "),
    (r"ঋণ" + _B + "|লোন" + _B, " loan "),
    (r"কিস্তি" + _B, " installments "),
    (r"পাঠা" + _B, " send "),
    (r"নিশ্চিত\s*কর" + _B, " confirm "),
    (r"গ্রহণ\s*কর" + _B, " accept "),
    (r"বাতিল\s*কর" + _B, " cancel "),
    (r"সেভ\s*কর" + _B + r"|সংরক্ষণ\s*কর" + _B, " save "),
    (r"প্রয়োগ\s*কর" + _B, " apply "),
    (r"স্বীকার" + _B, " acknowledge "),
    (r"সম্পূর্ণ", " complete "),
    (r"হিসাব" + _B, " records "),
    (r"চার্জ\s*কর" + _B + r"|নেয়|নেন|নিলে|নেবে", " charges "),
    (r"দেয়|দেন|দিলে|দেই|দিয়ে|দেবে|দিবে|দিল", " pays "),
    (r"আমার|আমি|আমাদের", " my "),
    (r"যদি", " if "),
    (r"মাত্র|শুধু", " only "),
    (r"কী|কি", " what "),
    (r"হবে|হয়", " happens "),
    (r"এবং|আর", " and "),
    (r"এই", " this "),
    (r"অর্ডার" + _B, " order "),
]
BN_WORDS += [(m, f" {MONTHS[i]} ") for i, m in enumerate(BN_MONTHS)]
_BN_COMPILED = [(re.compile(p), r) for p, r in BN_WORDS]

# Banglish (Bangla in Latin letters): whole words only.
BANGLISH = {
    "jodi": "if", "jdi": "if", "dey": "pays", "dei": "pays", "dile": "pays", "den": "pays",
    "dao": "pays", "deye": "pays", "dibe": "pays", "debe": "pays", "ki": "what", "hobe": "happens",
    "hoy": "happens", "amar": "my", "ami": "my", "amader": "my", "agrim": "advance",
    "ogrim": "advance", "beshi": "more", "besi": "more", "kom": "less", "khoroch": "cost",
    "khorch": "cost", "khoros": "cost", "dam": "cost", "din": "days", "saptaho": "weeks",
    "hapta": "weeks", "taka": "bdt", "hajar": "thousand", "deri": "late", "derite": "late",
    "pore": "later", "age": "earlier", "baki": "remaining", "bakita": "remaining",
    "matro": "only", "shudhu": "only", "sudhu": "only", "kastomar": "customer",
    "kostomar": "customer", "sapplayer": "supplier", "nile": "charges", "ney": "charges",
    "nay": "charges", "onno": "other", "shob": "all", "sob": "all", "arekta": "another",
    "ar": "and", "ebong": "and", "pathao": "send", "pathiye": "send", "kisti": "installments",
    "hisab": "records", "hishab": "records", "porjonto": "until", "korlam": "",
    "koro": "", "kore": "", "korle": "", "korbe": "", "ke": "", "e": "", "te": "", "er": "",
    "r": "", "ta": "", "ti": "", "gula": "", "theke": "", "tarikh": "on", "tarikhe": "on",
    "ei": "this", "order": "order", "dekhao": "show", "bolo": "tell", "nao": "",
}
BANGLISH_MARKERS = {
    "jodi", "jdi", "dile", "dey", "hobe", "amar", "beshi", "besi", "kom", "khoroch", "khorch",
    "din", "taka", "deri", "derite", "pore", "baki", "matro", "koro", "kore", "korle", "nile",
    "ki", "onno", "ar", "ebong", "dao", "hoy", "agrim", "ogrim", "korlam", "dekhao", "pathao",
}


def normalize_digits(text: str) -> str:
    return text.translate(_TO_ASCII)


def detect(text: str) -> Lang:
    if BANGLA.search(text):
        return "bn"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "banglish" if len(words & BANGLISH_MARKERS) >= 2 else "en"


def canonical(text: str) -> str:
    """Lower-case English form: digits ASCII, ৳ and taka -> bdt, Bangla/Banglish -> English."""
    out = normalize_digits(text).replace("৳", " bdt ")
    for pattern, english in _BN_COMPILED:
        out = pattern.sub(english, out)
    out = out.lower()
    out = re.sub(r"\btk\.?(?=\s|\d|$)", " bdt ", out)
    out = re.sub(r"\btaka\b", " bdt ", out)
    out = re.sub(r"\bpercent\b|\bper cent\b|\bpc\b", " % ", out)
    out = re.sub(r"(\d)\s*%", r"\1 %", out)
    out = re.sub(
        r"\b[a-z]+\b",
        lambda m: BANGLISH.get(m[0], m[0]) if m[0] in BANGLISH else m[0],
        out,
    )
    # "charge kore" / "charge nile" etc. become "charge charges": keep one.
    out = re.sub(r"\bcharges?\s+charges\b", "charges", out)
    out = re.sub(r"[ \t]+", " ", out)
    return out.strip()


def reply_language(question_lang: Lang, requested: str) -> Reply:
    if requested in ("en", "bn"):
        return requested  # type: ignore[return-value]
    return "bn" if question_lang == "bn" else "en"


def _lakh(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


def money(minor: int, lang: Reply) -> str:
    """BDT in lakh grouping from minor units, e.g. 7250000 -> ৳72,500."""
    whole, frac = divmod(abs(minor), 100)
    text = "৳" + _lakh(whole) + (f".{frac:02d}" if frac else "")
    text = ("-" if minor < 0 else "") + text
    return digits(text, lang)


def pct(bps: int, lang: Reply) -> str:
    whole, frac = divmod(abs(bps), 100)
    text = f"{whole}.{frac:02d}".rstrip("0").rstrip(".") if frac else str(whole)
    return digits(("-" if bps < 0 else "") + text + "%", lang)


def day(value: date, lang: Reply) -> str:
    if lang == "bn":
        return digits(f"{value.day} {BN_MONTHS[value.month - 1]} {value.year}", "bn")
    return f"{value.day} {value.strftime('%b %Y')}"


def digits(text: str, lang: Reply) -> str:
    return text.translate(_TO_BN) if lang == "bn" else text


def count(n: int, lang: Reply) -> str:
    return digits(str(n), lang)
