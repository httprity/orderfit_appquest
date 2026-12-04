"""Ask OrderFit v2 answers in English or Bangla, built only from engine results.

Every figure rendered here is a field of a ``FinancialSummary``, a ``PlanComparison`` or a
validated change: nothing is computed except the sign of a difference the engine reported.
Banglish questions get English answers unless Bangla is requested (approved decision Q14).
"""

from __future__ import annotations

import re
from datetime import date

from orderfit_mobile.agent.ask_changes import AskChange
from orderfit_mobile.agent.ask_contracts import ChangeView
from orderfit_mobile.agent.language import Reply, count, day, money, pct
from orderfit_mobile.engine.fitting import PlanComparison
from orderfit_mobile.engine.integration import FinancialSummary, Notice, PlanFigures

SCENARIO = {
    "en": {"base": "Normal", "downside": "Delay", "severe": "Severe"},
    "bn": {"base": "স্বাভাবিক", "downside": "দেরি", "severe": "কঠিন"},
}


def _t(lang: Reply, en: str, bn: str) -> str:
    return bn if lang == "bn" else en


# --- the changes, as the owner reads them -------------------------------------------------

def change_views(
    changes: list[AskChange], plan: PlanFigures | None, lang: Reply
) -> list[ChangeView]:
    out = []
    with_amount = any(c.kind in ("advance_pct", "advance_amount") for c in changes)
    for c in changes:
        if c.kind == "advance_date" and with_amount:
            continue  # already part of the advance line
        out.append(ChangeView(kind=c.kind, value=c.value, date=c.date,
                              text=_describe(c, plan, lang)))
    return out


def _signed_pct(bps: int, lang: Reply, up: tuple[str, str], down: tuple[str, str]) -> str:
    word = up if bps > 0 else down
    return f"{pct(abs(bps), lang)} {_t(lang, *word)}"


def _describe(c: AskChange, plan: PlanFigures | None, lang: Reply) -> str:
    k, v = c.kind, c.value
    if k in ("advance_pct", "advance_amount"):
        if plan is None or not plan.advance_minor:
            return _t(lang, "No advance", "কোনো অগ্রিম নেই")
        # The amount and date are the engine's (a percentage is converted exactly there).
        amount = (f"{pct(v, lang)} ({money(plan.advance_minor, lang)})" if k == "advance_pct"
                  else money(plan.advance_minor, lang))
        if plan.advance_date is None:
            return _t(lang, f"Advance: {amount}", f"অগ্রিম: {amount}")
        when = day(plan.advance_date, lang)
        return _t(lang, f"Advance: {amount} on {when}", f"অগ্রিম: {amount}, {when} তারিখে")
    if k == "advance_date":
        return _t(lang, f"Advance paid on {day(c.date, lang)}",
                  f"অগ্রিম {day(c.date, lang)} তারিখে")
    if k == "remaining_date":
        return _t(lang, f"Remaining payment on {day(c.date, lang)}",
                  f"বাকি টাকা {day(c.date, lang)} তারিখে")
    if k == "customer_delay_days":
        return _t(lang, f"Remaining payment {count(v, lang)} days later",
                  f"বাকি টাকা {count(v, lang)} দিন পরে")
    if k == "payment_days":
        return _t(lang, f"Remaining payment {count(v, lang)} days after the order date",
                  f"অর্ডারের তারিখের {count(v, lang)} দিন পরে বাকি টাকা")
    if k == "supplier_cost_pct":
        return _t(lang, "Supplier cost ", "সরবরাহকারীর খরচ ") + _signed_pct(
            v, lang, ("higher", "বেশি"), ("lower", "কম"))
    if k == "supplier_cost_amount":
        return _t(lang, f"Supplier cost {money(v, lang)}", f"সরবরাহকারীর খরচ {money(v, lang)}")
    if k == "cost_change_pct":
        return _t(lang, "Order costs ", "অর্ডারের খরচ ") + _signed_pct(
            v, lang, ("higher", "বেশি"), ("lower", "কম"))
    if k == "supplier_date":
        return _t(lang, f"Supplier paid on {day(c.date, lang)}",
                  f"সরবরাহকারীকে {day(c.date, lang)} তারিখে পরিশোধ")
    if k == "supplier_delay_days":
        return _t(lang, f"Supplier paid {count(v, lang)} days later",
                  f"সরবরাহকারীকে {count(v, lang)} দিন পরে পরিশোধ")
    if k == "reserve_amount":
        return _t(lang, f"Safety reserve {money(v, lang)}", f"নিরাপত্তা রিজার্ভ {money(v, lang)}")
    if k == "reserve_change_pct":
        return _t(lang, "Safety reserve ", "নিরাপত্তা রিজার্ভ ") + _signed_pct(
            v, lang, ("higher", "বেশি"), ("lower", "কম"))
    if k == "order_value_amount":
        return _t(lang, f"Order value {money(v, lang)}", f"অর্ডার মূল্য {money(v, lang)}")
    if k == "order_value_change_pct":
        return _t(lang, "Order value ", "অর্ডার মূল্য ") + _signed_pct(
            v, lang, ("higher", "বেশি"), ("lower", "কম"))
    return _t(lang, f"Other customers pay {count(v, lang)} days later",
              f"অন্য গ্রাহকেরা {count(v, lang)} দিন পরে দেন")


# --- the answer ---------------------------------------------------------------------------

def answer(original: FinancialSummary, hypothetical: FinancialSummary,
           comparisons: list[PlanComparison], lang: Reply) -> list[str]:
    plan = hypothetical.current_plan
    if plan is None:  # the engine could not simulate the plan
        return [_t(lang, "These terms could not be evaluated.", "এই শর্তগুলো যাচাই করা যায়নি।")]
    h = plan.headline
    label = SCENARIO[lang][h.scenario]
    out = [_t(
        lang,
        f"With these terms, your lowest cash is {money(h.lowest_cash_minor, lang)} on "
        f"{day(h.lowest_cash_date, lang)} ({label} scenario).",
        f"এই শর্তে আপনার সর্বনিম্ন নগদ {money(h.lowest_cash_minor, lang)}, "
        f"{day(h.lowest_cash_date, lang)} তারিখে ({label} পরিস্থিতি)।",
    )]
    gap = h.above_reserve_minor
    if gap >= 0:
        out.append(_t(lang, f"That is {money(gap, lang)} above your safety reserve.",
                      f"এটি আপনার নিরাপত্তা রিজার্ভের চেয়ে {money(gap, lang)} বেশি।"))
    else:
        out.append(_t(lang, f"That is {money(-gap, lang)} below your safety reserve.",
                      f"এটি আপনার নিরাপত্তা রিজার্ভের চেয়ে {money(-gap, lang)} কম।"))
    row = next((c for c in comparisons if c.scenario == h.scenario), None)
    if row is not None:
        diff = row.lowest_cash_change_minor
        saved = money(row.saved_lowest_cash_minor, lang)
        if diff > 0:
            out.append(_t(lang, f"Your lowest cash is {money(diff, lang)} higher than with the "
                                f"saved terms ({saved}).",
                          f"সংরক্ষিত শর্তের ({saved}) চেয়ে সর্বনিম্ন নগদ {money(diff, lang)} বেশি।"))
        elif diff < 0:
            out.append(_t(lang, f"Your lowest cash is {money(-diff, lang)} lower than with the "
                                f"saved terms ({saved}).",
                          f"সংরক্ষিত শর্তের ({saved}) চেয়ে সর্বনিম্ন নগদ {money(-diff, lang)} কম।"))
        else:
            out.append(_t(lang, f"Your lowest cash is the same as with the saved terms ({saved}).",
                          f"সর্বনিম্ন নগদ সংরক্ষিত শর্তের ({saved}) সমান।"))
        if row.net_profit_change_minor:
            p = row.net_profit_change_minor
            out.append(_t(
                lang,
                f"Profit is {money(abs(p), lang)} {'higher' if p > 0 else 'lower'}: "
                f"{money(row.plan_net_profit_minor, lang)}.",
                f"লাভ {money(abs(p), lang)} {'বেশি' if p > 0 else 'কম'}: "
                f"{money(row.plan_net_profit_minor, lang)}।",
            ))
    if gap < 0 and h.extra_cash_needed_minor:
        out.append(_t(lang, f"You would need {money(h.extra_cash_needed_minor, lang)} more cash "
                            "to stay at your reserve.",
                      f"রিজার্ভ ঠিক রাখতে আরও {money(h.extra_cash_needed_minor, lang)} নগদ লাগবে।"))
    out.append(verdict(hypothetical, lang))
    return out


CONDITIONS = {
    "COVERAGE_GAP_ACKNOWLEDGED": (
        "It relies on cash records you acknowledged as incomplete.",
        "এটি আপনার স্বীকৃত অসম্পূর্ণ নগদ হিসাবের উপর নির্ভর করে।"),
    "SUPPLIER_AGREEMENT_NOT_CONFIRMED": (
        "It assumes the supplier agrees to the new payment terms; that is not confirmed.",
        "এটি ধরে নেয় সরবরাহকারী নতুন শর্তে রাজি; তা নিশ্চিত নয়।"),
    "FUNDING_NOT_CONFIRMED": (
        "It assumes funding that is not confirmed.",
        "এটি এমন অর্থায়ন ধরে নেয় যা নিশ্চিত নয়।"),
    "COST_OVERRUN_EXPOSURE_ASSUMED": (
        "Some costs could rise; the stress scenarios assume they might.",
        "কিছু খরচ বাড়তে পারে; চাপের পরিস্থিতিতে তা ধরা হয়েছে।"),
    "RECEIVED_ADVANCE_IN_OPENING_BALANCE": (
        "It assumes the advance already received is in your opening cash.",
        "এটি ধরে নেয় পাওয়া অগ্রিম আপনার শুরুর নগদে আছে।"),
}


def conditions(s: FinancialSummary, lang: Reply) -> list[Notice]:
    out = []
    for code in s.conditions if s.qualified else []:
        en, bn = CONDITIONS.get(code, ("It depends on a condition the engine reported.",
                                       "এটি ইঞ্জিনের জানানো একটি শর্তের উপর নির্ভর করে।"))
        out.append(Notice(code=code, message=_t(lang, en, bn)))
    return out


def verdict(s: FinancialSummary, lang: Reply) -> str:
    if s.verdict in ("withheld", "none") or s.status == "review":
        return _t(lang, "No verdict: " + review_reason(s, "en"),
                  "কোনো সিদ্ধান্ত নয়: " + review_reason(s, "bn"))
    qualified = "".join(" " + n.message for n in conditions(s, lang))
    if s.status == "safe":
        return _t(lang, "These terms keep your safety reserve protected.",
                  "এই শর্তে আপনার নিরাপত্তা রিজার্ভ সুরক্ষিত থাকে।") + qualified
    if s.status_reason == "policy_prohibited":
        return _t(lang, "The cash works, but these terms are outside your business policy.",
                  "নগদ ঠিক থাকে, কিন্তু এই শর্তগুলো আপনার ব্যবসার নীতির বাইরে।") + qualified
    return _t(lang, "These terms are not safe: cash falls below your safety reserve.",
              "এই শর্তগুলো নিরাপদ নয়: নগদ নিরাপত্তা রিজার্ভের নিচে নেমে যায়।") + qualified


def review_reason(s: FinancialSummary, lang: Reply) -> str:
    if s.missing_inputs:
        return _t(lang, "some order costs are not entered yet.",
                  "অর্ডারের কিছু খরচ এখনও দেওয়া হয়নি।")
    if s.coverage.blocking:
        return _t(lang, "your cash records are not confirmed as complete for the dates this "
                        "answer depends on.",
                  "এই উত্তরের তারিখগুলোর জন্য আপনার নগদ হিসাব সম্পূর্ণ বলে নিশ্চিত করা হয়নি।")
    return _t(lang, "the order needs a review before a verdict.",
              "সিদ্ধান্তের আগে অর্ডারটি পর্যালোচনা করা দরকার।")


def warnings(s: FinancialSummary, lang: Reply) -> list[Notice]:
    out = []
    plan = s.current_plan
    for v in plan.policy_violations if plan else []:
        if v["rule"] == "MAX_ADVANCE":
            out.append(Notice(code="POLICY_MAX_ADVANCE", message=_t(
                lang, f"The advance is above your business limit of {money(v['limit'], lang)}.",
                f"অগ্রিম আপনার ব্যবসার সীমা {money(v['limit'], lang)}-এর বেশি।")))
        elif v["rule"] == "RESERVE_BUFFER":
            out.append(Notice(code="POLICY_RESERVE_BUFFER", message=_t(
                lang, "Cash falls into the extra buffer you keep above your reserve.",
                "নগদ রিজার্ভের উপরের অতিরিক্ত বাফারে নেমে যায়।")))
        elif v["rule"] == "MIN_ORDER_PROFIT":
            out.append(Notice(code="POLICY_MIN_PROFIT", message=_t(
                lang, "The order's profit is not above your minimum.",
                "অর্ডারের লাভ আপনার ন্যূনতম সীমার বেশি নয়।")))
        else:
            out.append(Notice(code="POLICY_" + v["rule"], message=v["message"]))
    if s.coverage.blocking or s.verdict == "withheld":
        through = s.coverage.required_through
        out.append(Notice(code="COVERAGE_WITHHELD" if not s.missing_inputs else "MISSING_INPUT",
                          message=review_reason(s, lang) if through is None or s.missing_inputs
                          else _t(lang,
                                  f"Confirm your cash records through {day(through, lang)} "
                                  "in the app to get a verdict. Ask OrderFit cannot confirm "
                                  "them for you.",
                                  f"সিদ্ধান্ত পেতে অ্যাপে {day(through, lang)} পর্যন্ত নগদ "
                                  "হিসাব নিশ্চিত করুন। Ask OrderFit এটি আপনার হয়ে নিশ্চিত "
                                  "করতে পারে না।")))
    elif "COVERAGE_GAP_ACKNOWLEDGED" in s.conditions and s.qualified:
        out.append(Notice(code="COVERAGE_QUALIFIED", message=_t(
            lang, "This verdict relies on records you acknowledged as incomplete.",
            "এই সিদ্ধান্ত আপনার স্বীকৃত অসম্পূর্ণ হিসাবের উপর নির্ভর করে।")))
    return out


def short_summary(hypothetical: FinancialSummary, comparisons: list[PlanComparison]) -> str:
    """ASCII, at most 160 characters, for SMS or USSD."""
    plan = hypothetical.current_plan
    if plan is None:
        return "OrderFit: these terms could not be evaluated."
    h = plan.headline
    gap = h.above_reserve_minor
    word = {"safe": "Safe", "not_safe": "Not safe", "review": "No verdict"}.get(
        hypothetical.status, "No verdict")
    if hypothetical.status_reason == "policy_prohibited":
        word = "Outside policy"
    if hypothetical.status == "safe" and hypothetical.qualified:
        word = "Safe if conditions hold"
    if hypothetical.verdict in ("withheld", "none"):
        word = "No verdict"
    side = "above" if gap >= 0 else "below"
    text = (f"OrderFit what-if: {word}. Low cash Tk {money(h.lowest_cash_minor, 'en')[1:]} on "
            f"{h.lowest_cash_date:%d %b}, Tk {money(abs(gap), 'en')[1:]} {side} reserve.")
    row = next((c for c in comparisons if c.scenario == h.scenario), None)
    if row is not None and row.lowest_cash_change_minor:
        d = row.lowest_cash_change_minor
        text += f" {'+' if d > 0 else '-'}Tk {money(abs(d), 'en')[1:]} vs saved."
    return text[:160]


def localize(notices: list[Notice], lang: Reply) -> list[Notice]:
    """Engine notices (English) in the reply language. Dates are taken from the engine text."""
    if lang != "bn":
        return notices
    out = []
    for n in notices:
        found = re.search(r"\d{4}-\d{2}-\d{2}", n.message)
        when = day(date.fromisoformat(found[0]), "bn") if found else ""
        message = {
            "ADVANCE_DATE_FROM_SAVED_TERMS": f"অগ্রিম সংরক্ষিত অগ্রিমের তারিখে, {when} তারিখে "
                                             "দেওয়া ধরা হয়েছে।",
            "ADVANCE_DATE_ASSUMED": f"অগ্রিম {when} তারিখে দেওয়া ধরা হয়েছে। অন্য তারিখ "
                                    "দেখতে তারিখটি বলুন।",
            "LEGACY_ADVANCE_DISCOUNT_RULE_NOT_APPLIED": "পুরনো স্বয়ংক্রিয় অগ্রিম ছাড়ের নিয়ম "
                                                        "প্রয়োগ করা হয়নি।",
        }.get(n.code, n.message)
        out.append(Notice(code=n.code, message=message))
    return out


# --- clarifications, refusals and errors --------------------------------------------------

CLARIFY = {
    "advance_value": (("How much advance: a percentage or an amount?", ["10%", "20%", "৳50,000"]),
                      ("কত অগ্রিম: শতাংশ না টাকার অঙ্ক?", ["১০%", "২০%", "৳৫০,০০০"])),
    "customer_delay_value": (("How many days later does the customer pay?", ["7", "15", "30"]),
                             ("গ্রাহক কত দিন দেরিতে দেবেন?", ["৭", "১৫", "৩০"])),
    "supplier_cost_value": (("By what percentage does the supplier cost change?",
                             ["5% more", "10% more", "5% less"]),
                            ("সরবরাহকারীর খরচ কত শতাংশ বদলাবে?", ["৫% বেশি", "১০% বেশি", "৫% কম"])),
    "supplier_days_value": (("How many days later would you pay the supplier?", ["7", "14", "30"]),
                            ("সরবরাহকারীকে কত দিন পরে দেবেন?", ["৭", "১৪", "৩০"])),
    "reserve_value": (("What should the safety reserve be?", ["৳5,00,000", "10% less"]),
                      ("নিরাপত্তা রিজার্ভ কত হবে?", ["৳৫,০০,০০০", "১০% কম"])),
    "cost_value": (("By what percentage do the order costs change?", ["5%", "10%", "5% down"]),
                   ("অর্ডারের খরচ কত শতাংশ বদলাবে?", ["৫%", "১০%", "৫% কম"])),
    "unclear": (("I can answer what-if questions about this order's payment terms, supplier "
                 "cost or dates. For example: \"What if my customer pays only 10% upfront?\"",
                 ["What if my customer pays only 10% upfront?",
                  "What if my supplier charges 5% more?"]),
                ("আমি এই অর্ডারের পেমেন্টের শর্ত, সরবরাহকারীর খরচ বা তারিখ নিয়ে \"যদি\" প্রশ্নের "
                 "উত্তর দিতে পারি। যেমন: \"কাস্টমার যদি মাত্র ১০% অগ্রিম দেয়?\"",
                 ["কাস্টমার যদি মাত্র ১০% অগ্রিম দেয়?", "সরবরাহকারী যদি ৫% বেশি নেয়?"])),
}


def clarification(need: str, lang: Reply) -> tuple[str, list[str]]:
    en, bn = CLARIFY.get(need, CLARIFY["unclear"])
    return bn if lang == "bn" else en


UNSUPPORTED = {
    "installments": ("Payments in several installments are not supported in Ask OrderFit yet. "
                     "Ask about one advance and the remaining payment.",
                     "কিস্তিতে পেমেন্ট এখনও Ask OrderFit-এ নেই। একটি অগ্রিম ও বাকি টাকা নিয়ে "
                     "জিজ্ঞাসা করুন।"),
    "production_timing": ("Production timing and work milestones are not part of OrderFit's "
                          "calculations. Ask about payment dates, the advance or supplier cost.",
                          "উৎপাদনের সময় ও কাজের ধাপ OrderFit-এর হিসাবে নেই। পেমেন্টের তারিখ, "
                          "অগ্রিম বা সরবরাহকারীর খরচ নিয়ে জিজ্ঞাসা করুন।"),
    "financing": ("Financing questions are not available in Ask OrderFit yet. Use Order "
                  "fitting to explore hypothetical financing.",
                  "অর্থায়নের প্রশ্ন এখনও Ask OrderFit-এ নেই। কাল্পনিক অর্থায়ন দেখতে অর্ডার "
                  "ফিটিং ব্যবহার করুন।"),
    "action_request": ("Ask OrderFit only answers questions. It cannot accept, change or send "
                       "anything: do that yourself in the app.",
                       "Ask OrderFit শুধু প্রশ্নের উত্তর দেয়। এটি কিছু গ্রহণ, পরিবর্তন বা "
                       "পাঠাতে পারে না: অ্যাপে নিজে করুন।"),
    "coverage_statement": ("Ask OrderFit cannot confirm or acknowledge your cash records. "
                           "Confirm them yourself in the app's records settings.",
                           "Ask OrderFit আপনার নগদ হিসাব নিশ্চিত বা স্বীকার করতে পারে না। "
                           "অ্যাপের হিসাব সেটিংসে নিজে নিশ্চিত করুন।"),
    "cross_order": ("Ask OrderFit answers about this order only. Open the other order to ask "
                    "about it.",
                    "Ask OrderFit শুধু এই অর্ডার নিয়ে উত্তর দেয়। অন্য অর্ডারের জন্য সেটি খুলুন।"),
    "other": ("That question is not supported.", "এই প্রশ্নটি সমর্থিত নয়।"),
}


def unsupported(reason: str, lang: Reply) -> str:
    en, bn = UNSUPPORTED.get(reason, UNSUPPORTED["other"])
    return bn if lang == "bn" else en


ERRORS = {
    "STALE_CONTEXT": ("This order changed since you opened it. Reload it and ask again.",
                      "আপনি খোলার পর অর্ডারটি বদলেছে। আবার লোড করে জিজ্ঞাসা করুন।"),
    "STALE_CLARIFICATION": ("The order changed while I was waiting for your answer. Ask the "
                            "question again.",
                            "আপনার উত্তরের অপেক্ষার সময় অর্ডারটি বদলেছে। প্রশ্নটি আবার করুন।"),
    "EXPLICIT_TERMS_REQUIRED": (
        "Save explicit payment terms and confirm the order again before using Ask.",
        "পেমেন্টের শর্ত সংরক্ষণ করে অর্ডার আবার নিশ্চিত করুন।",
    ),
    "WRONG_ORDER": ("That question belongs to another order.", "প্রশ্নটি অন্য অর্ডারের।"),
    "TOO_MANY_CLARIFICATIONS": ("Let's start again: ask the whole question in one message.",
                                "আবার শুরু করি: পুরো প্রশ্নটি এক বার্তায় লিখুন।"),
    "SUSPICIOUS_INPUT": ("I can only answer what-if questions about this order.",
                         "আমি শুধু এই অর্ডার নিয়ে \"যদি\" প্রশ্নের উত্তর দিতে পারি।"),
    "ENGINE_ERROR": ("These terms could not be evaluated.", "এই শর্তগুলো যাচাই করা যায়নি।"),
}


# Change problems (ask_changes.ChangeProblem): the English message is specific; Bangla gets one
# per code.
PROBLEMS_BN = {
    "NO_CHANGES": "কোনো সমর্থিত পরিবর্তন পাওয়া যায়নি।",
    "TOO_MANY_CHANGES": "একবারে এতগুলো পরিবর্তন করা যায় না।",
    "CONFLICTING_CHANGES": "দুটি পরিবর্তন একই জিনিস বদলায়। একটি বেছে নিন।",
    "UNGROUNDED_VALUE": "প্রশ্নে লেখা নেই এমন একটি অঙ্ক এসেছে, তাই এটি ব্যবহার করা হয়নি।",
    "OUT_OF_RANGE": "অঙ্কটি সমর্থিত সীমার বাইরে।",
    "INVALID_VALUE": "একটি অঙ্ক সঠিক নয়।",
    "INVALID_CHANGE": "পরিবর্তনটি সঠিক নয়।",
    "INVALID_DATE": "এই তারিখটি নেই।",
    "DATE_IN_PAST": "তারিখটি অতীতে।",
    "DATE_TOO_FAR": "তারিখটি অনেক দূরে।",
    "MONTH_NOT_IN_QUESTION": "প্রশ্নে মাসের নাম লেখা নেই।",
    "NOT_APPLICABLE": "এই অর্ডারে এই পরিবর্তন প্রযোজ্য নয়।",
    "AMBIGUOUS_COST": "এই অর্ডারে একাধিক সরবরাহকারী পেমেন্ট আছে; শতাংশে বলুন।",
    "MISSING_ADVANCE_DATE": "অগ্রিম কোন তারিখে দেওয়া হবে?",
    "INVALID_SCENARIO": "পরিবর্তিত অর্ডারটি সঠিক নয়।",
}


def error_message(code: str, lang: Reply, fallback: str | None = None) -> str:
    if code in ERRORS:
        en, bn = ERRORS[code]
        return bn if lang == "bn" else en
    if lang == "bn":
        return PROBLEMS_BN.get(code, ERRORS["ENGINE_ERROR"][1])
    return fallback or ERRORS["ENGINE_ERROR"][0]
