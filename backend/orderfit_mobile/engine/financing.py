"""Fixed-term loan dates, fees and flat term interest."""

from __future__ import annotations

from datetime import timedelta

from orderfit_mobile.engine.models import CashEvent as Ev
from orderfit_mobile.engine.models import Strategy
from orderfit_mobile.engine.money import apply_bps
from orderfit_mobile.engine.utilities import d
from orderfit_mobile.engine.validation import Unsupported

OUT, IN = "out", "in"


SIMPLE_INTEREST_DENOMINATOR = 10_000 * 365


def hypothetical_amounts(h: dict) -> tuple[int, int]:
    """(fee, interest) of an explicit hypothetical financing, each rounded half up once."""
    principal = h["principal_minor"]
    fee = h["fee_minor"] if h.get("fee_minor") is not None else apply_bps(principal, h["fee_bps"])
    days = (d(h["repayment_date"]) - d(h["disbursement_date"])).days
    if h["interest_basis"] == "flat_amount":
        interest = h["interest_minor"]
    elif h["interest_basis"] == "simple_act_365":
        numerator = principal * h["interest_rate_bps"] * days
        interest = (numerator + SIMPLE_INTEREST_DENOMINATOR // 2) // SIMPLE_INTEREST_DENOMINATOR
    else:
        interest = 0
    return fee, interest


def hypothetical_financing_events(case: dict):
    """(events, financing cost, fee deducted from the disbursement) of the input's explicit
    hypothetical financing (engine-0.7.0). Dates and amounts only from the stated terms."""
    h = case.get("hypothetical_financing")
    if not h:
        return [], 0, 0
    principal = h["principal_minor"]
    fee, interest = hypothetical_amounts(h)
    timing = h["fee_timing"]
    if timing == "deducted_at_disbursement" and fee >= principal:
        raise Unsupported(
            "E-INVALID-FINANCING", "A fee deducted at disbursement must be below the principal."
        )
    disbursed, repaid, key = d(h["disbursement_date"]), d(h["repayment_date"]), h["id"]
    certainty = "confirmed" if h.get("funding_status") == "confirmed" else "assumed"
    deducted = fee if timing == "deducted_at_disbursement" else 0
    evs = [Ev(f"{key}:disbursement", disbursed, principal - deducted, IN, "loan_draw", certainty,
              "financing")]
    if fee > 0 and not deducted:
        when = disbursed if timing == "paid_at_disbursement" else repaid
        evs.append(Ev(f"{key}:fee", when, fee, OUT, "loan_fee", certainty, "financing"))
    if interest > 0:
        evs.append(Ev(f"{key}:interest", repaid, interest, OUT, "loan_interest", certainty,
                      "financing"))
    evs.append(Ev(f"{key}:repayment", repaid, principal, OUT, "loan_repayment", certainty,
                  "financing"))
    return evs, fee + interest, deducted


def financing_events(case: dict, st: Strategy, receipt_evs: list[Ev]):
    """Proceeds, fee, interest, repayment as separate dated events. Terms only from the supplied offer."""
    if not st.offer_id:
        return [], 0, None
    offer = next(x for x in case["financing_offers"] if x["offer_id"] == st.offer_id)
    if offer["shape"] != "term_loan":
        raise Unsupported("E-UNSUPPORTED-FINANCING", "Only fixed-term loans are supported.")
    if (
        not offer["min"] <= st.loan_minor <= offer["max"]
        or (st.loan_minor - offer["min"]) % offer["step"]
    ):
        raise Unsupported("E-INVALID-DRAW", "Draw is outside the verified offer grid.")
    as_of = d(case["as_of"])
    P = st.loan_minor
    evs = []
    if offer["shape"] == "term_loan":
        draw = max(
            as_of + timedelta(days=offer.get("lead_days", 0)),
            d(offer["available_from"]) if offer.get("available_from") else as_of,
        )
        if offer.get("valid_until") and draw > d(offer["valid_until"]):
            return None, 0, None  # the offer expires before it could be drawn: ineligible
        repay = draw + timedelta(days=offer["term_days"])
        fee = apply_bps(P, offer.get("fee_bps", 0)) + offer.get("fee_flat", 0)
        interest = apply_bps(P, offer.get("interest_bps", 0))
    if repay <= draw:
        return None, 0, None  # invalid timing
    evs.append(Ev("loan_draw", draw, P, IN, "loan_draw", "confirmed", "financing"))
    fee_date = draw if offer.get("fee_at") == "draw" else repay
    if fee > 0:
        evs.append(Ev("loan_fee", fee_date, fee, OUT, "loan_fee", "confirmed", "financing"))
    if interest > 0:
        evs.append(
            Ev("loan_interest", repay, interest, OUT, "loan_interest", "confirmed", "financing")
        )
    evs.append(Ev("loan_repayment", repay, P, OUT, "loan_repayment", "confirmed", "financing"))
    return evs, fee + interest, offer
