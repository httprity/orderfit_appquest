"""Ask OrderFit v2 language handling and grammar (no engine)."""

from datetime import date

import pytest

from orderfit_mobile.agent.ask_changes import ChangeProblem, DateParts, resolve_date, validate
from orderfit_mobile.agent.ask_grammar import parse, with_answer
from orderfit_mobile.agent.guards import question_numbers
from orderfit_mobile.agent.language import (
    canonical,
    detect,
    money,
    normalize_digits,
    reply_language,
)


def read(question, ref="OF-2839", customer="Nahar Enterprise"):
    intent = parse(canonical(question), ref, customer)
    return intent.status, [(c.kind, c.percent or c.amount_bdt or c.days or (
        c.date and (c.date.day, c.date.month, c.date.year))) for c in intent.changes]


def test_language_detection_and_reply_language():
    assert detect("What if my supplier charges 5% more?") == "en"
    assert detect("সরবরাহকারী যদি ৫% বেশি নেয়?") == "bn"
    assert detect("supplier jodi 5% beshi charge kore ki hobe?") == "banglish"
    assert detect("৳72,500 advance") == "en"  # the taka sign alone is not Bangla
    assert reply_language("bn", "auto") == "bn" and reply_language("banglish", "auto") == "en"
    assert reply_language("en", "bn") == "bn"


def test_bangla_numerals_and_lakh_formatting():
    assert normalize_digits("১০% অগ্রিম ৭২,৫০০") == "10% অগ্রিম 72,500"
    assert money(7250000, "en") == "৳72,500" and money(65450000, "en") == "৳6,54,500"
    assert money(65450000, "bn") == "৳৬,৫৪,৫০০" and money(-500000, "en") == "-৳5,000"


@pytest.mark.parametrize("question,expected", [
    ("What if my customer pays only 10% upfront?", [("advance_pct", "10")]),
    ("কাস্টমার যদি মাত্র ১০% অগ্রিম দেয়?", [("advance_pct", "10")]),
    ("customer jodi matro 10% advance dey ki hobe?", [("advance_pct", "10")]),
    ("What if my supplier charges 5% more?", [("supplier_cost_pct", "5")]),
    ("সরবরাহকারী যদি ৫% বেশি নেয়?", [("supplier_cost_pct", "5")]),
    ("supplier jodi 5% beshi charge kore ki hobe?", [("supplier_cost_pct", "5")]),
    ("supplier charges 5% less", [("supplier_cost_pct", "-5")]),
    ("advance ৳72,500 on 16 Dec", [("advance_amount", "72500"), ("advance_date", (16, 12, None))]),
    ("customer pays 1.2 lakh upfront", [("advance_amount", "120000")]),
    ("12.5% upfront on 16 Dec, 2026", [("advance_pct", "12.5"), ("advance_date", (16, 12, 2026))]),
    ("অগ্রিম ১৬ ডিসেম্বর তারিখে দিলে", [("advance_date", (16, 12, None))]),
    ("বাকি টাকা ২০ জানুয়ারি তারিখে দিলে", [("remaining_date", (20, 1, None))]),
    ("the rest comes on 2027-01-20", [("remaining_date", (20, 1, 2027))]),
    ("customer pays the rest 10 days late", [("customer_delay_days", 10)]),
    ("সাপ্লায়ারকে ৩০ জানুয়ারি তারিখে টাকা দিলে?", [("supplier_date", (30, 1, None))]),
    ("supplier 30 days later", [("supplier_delay_days", 30)]),
    ("what if supplier gives 2 weeks", [("supplier_delay_days", 14)]),
    ("set reserve to 5 lakh", [("reserve_amount", "500000")]),
    ("order value up 10%", [("order_value_change_pct", "10")]),
    ("12.5% upfront and supplier paid on 30 jan",
     [("advance_pct", "12.5"), ("supplier_date", (30, 1, None))]),
])
def test_the_grammar_reads_supported_questions(question, expected):
    assert read(question) == ("changes", expected)


@pytest.mark.parametrize("question", [
    "what if the weather is bad", "10% and 20% upfront", "supplier charges 5% more and pizza",
])
def test_nothing_is_partly_applied(question):
    assert read(question)[0] == "clarify"


def test_clarification_answers_complete_only_the_readable_part():
    assert with_answer("what if my supplier charges more?", "supplier_cost_value", "5 %") == (
        "supplier charges 5 % more")
    assert with_answer("10 % upfront and supplier charges more", "supplier_cost_value",
                       "5 % less") == "10 % upfront and supplier charges 5 % less"
    assert with_answer("what if the advance changes", "advance_value",
                       "what about tomorrow") is None


def test_grounding_rejects_figures_not_written():
    intent = parse(canonical("advance ৳72,500"), "OF-2839")
    validate(intent.changes, question_numbers("advance bdt 72,500"), set(), date(2026, 12, 16))
    with pytest.raises(ChangeProblem) as exc:
        validate(intent.changes, question_numbers("advance bdt 70,000"), set(),
                 date(2026, 12, 16))
    assert exc.value.code == "UNGROUNDED_VALUE"


def test_dates_without_a_year_are_the_next_such_date():
    assert resolve_date(DateParts(day=30, month=1), date(2026, 12, 16)) == date(2027, 1, 30)
    assert resolve_date(DateParts(day=18, month=12), date(2026, 12, 16)) == date(2026, 12, 18)
    with pytest.raises(ChangeProblem):
        resolve_date(DateParts(day=31, month=2, year=2027), date(2026, 12, 16))
