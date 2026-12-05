"""Semantic rejection and deterministic work admission; no guessed financial values."""

from dataclasses import dataclass

from orderfit_mobile.engine.cancellation import all_cancellations, validate_cancellations
from orderfit_mobile.engine.dishonour import all_dishonours, validate_dishonours
from orderfit_mobile.engine.horizon import AnalysisLimit, horizon_end
from orderfit_mobile.engine.provenance import provenance_blocks
from orderfit_mobile.engine.terms import (
    deposit_levers,
    final_receipt_date,
    lever_deposit_date,
    payment_plan,
    received_total,
    saved_advance,
)
from orderfit_mobile.engine.utilities import d


class Unsupported(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message


class NeedsInput(Unsupported):
    pass


@dataclass
class Budget:
    maximum: int
    used: int = 0

    def consume(self, units):
        self.used += units
        if self.used > self.maximum:
            raise AnalysisLimit("ANALYSIS_WORK_LIMIT")


def validate_case(case):
    flags = []
    blocks = list(case.get("review_issues", []))
    o = case["order"]
    for e in case["baseline_events"] + o["costs"]:
        if e.get("ccy", case["currency"]) != case["currency"]:
            raise Unsupported(
                "E-UNSUPPORTED-MULTICCY",
                "An event uses another currency; no FX conversion is supported.",
            )
        if d(e["date"]) < d(case["as_of"]):
            blocks.append(
                {"code": "E-DATE-IN-PAST", "message": f"event {e['id']} dated before as_of"}
            )
    refs = {e.get("invoice_ref") for e in case["baseline_events"] if e.get("invoice_ref")}
    for c in o["costs"]:
        if c["incremental"] and c.get("invoice_ref") in refs:
            blocks.append(
                {
                    "code": "E-DUPLICATE-OBLIGATION",
                    "message": f"cost {c['id']} duplicates baseline invoice {c['invoice_ref']} (counted once only)",
                }
            )
    keys = [e["id"] for e in case["baseline_events"] + o["costs"]]
    if len(set(keys)) != len(keys):
        blocks.append({"code": "E-DUPLICATE-OBLIGATION", "message": "Duplicate event identity."})
    blocks += provenance_blocks(case)
    if payment_plan(case) is None:
        anchor = o["terms"].get("anchor")
        if anchor in (None, "unknown"):
            raise NeedsInput(
                "E-MISSING-ANCHOR", "payment-term anchor event is unknown; ask the owner"
            )
    else:
        anchor = payment_plan(case)["remaining"].get("anchor")
    if anchor and not o["anchor_dates"].get(anchor):
        raise NeedsInput("E-MISSING-ANCHOR-DATE", f"no date for anchor '{anchor}'")
    levers = any(deposit_levers(case))
    if levers and lever_deposit_date(case) is None:
        raise NeedsInput("E-MISSING-ANCHOR-DATE", "no date for anchor 'order'")
    as_of = d(case["as_of"])
    receipt = final_receipt_date(case)
    if payment_plan(case) is None:
        if receipt < as_of:
            blocks.append(
                {"code": "E-DATE-IN-PAST", "message": "Receipt precedes reconciled opening balance."}
            )
    else:
        blocks += plan_date_problems(case, receipt, as_of)
    if levers and lever_deposit_date(case) < as_of:
        blocks.append(
            {"code": "E-DATE-IN-PAST", "message": "Deposit precedes reconciled opening balance."}
        )
    hyp = case.get("hypothetical_financing")
    if hyp and d(hyp["disbursement_date"]) < as_of:
        blocks.append(
            {
                "code": "E-DATE-IN-PAST",
                "message": "The hypothetical financing is disbursed before the opening balance date.",
            }
        )
    dishonour_flags, dishonour_blocks = validate_dishonours(case)
    cancel_flags, cancel_blocks, cancel_needs = validate_cancellations(case)
    if cancel_needs and not (blocks + dishonour_blocks + cancel_blocks):
        raise NeedsInput(
            cancel_needs[0]["code"], "; ".join(n["message"] for n in cancel_needs)
        )
    return (
        flags + dishonour_flags + cancel_flags,
        blocks + dishonour_blocks + cancel_blocks,
    )


def plan_date_problems(case, receipt, as_of):
    """Date conflicts of an explicit payment plan (engine-0.6.0). Field errors, not verdicts."""
    blocks = []
    o = case["order"]
    amount, advance_date, status = saved_advance(case)
    net = o["revenue"] - payment_plan(case).get("discount_minor", 0)
    remaining = net - received_total(case) - amount
    if remaining > 0 and receipt < as_of:
        blocks.append(
            {
                "code": "E-DATE-IN-PAST",
                "message": "The remaining payment is dated before the opening balance date.",
            }
        )
    if status == "received":
        if advance_date > as_of:
            blocks.append(
                {
                    "code": "E-ADVANCE-RECEIVED-IN-FUTURE",
                    "message": "An advance marked as received is dated after the opening balance date.",
                }
            )
        return blocks
    if amount > 0:
        if advance_date < as_of:
            blocks.append(
                {
                    "code": "E-DATE-IN-PAST",
                    "message": "A planned advance is dated before the opening balance date; "
                    "record money already received as received.",
                }
            )
        if remaining > 0 and advance_date > receipt:
            blocks.append(
                {
                    "code": "E-ADVANCE-AFTER-REMAINING",
                    "message": "The advance is dated after the remaining payment.",
                }
            )
        delivery = o["anchor_dates"].get("delivery")
        if delivery and advance_date > d(delivery):
            blocks.append(
                {
                    "code": "E-ADVANCE-AFTER-DELIVERY",
                    "message": "The advance is dated after delivery.",
                }
            )
    return blocks


def admit(case):
    end = horizon_end(case)
    case["_horizon"] = end
    space = case["strategy_space"]
    order = case["order"]
    owner = case["owner"]
    points = sum(
        (o["max"] - o["min"]) // o["step"] + 1
        for o in case["financing_offers"]
        if o["offer_id"] in space["offer_ids"]
    )
    dimensions = len(space["deposit_pcts"]) * len(space["extensions"])
    if dimensions * (1 + points) > 10000:
        raise AnalysisLimit("ANALYSIS_STRATEGY_LIMIT")
    for pct in space["deposit_pcts"]:
        concession = (
            order.get("deposit_discount_bps", 0)
            + order.get("deposit_discount_bps_per_10pct", 0) * pct // 10
            if pct
            else 0
        )
        if concession > 10000 or (
            owner.get("max_deposit_concession_bps") is not None
            and concession > owner["max_deposit_concession_bps"]
        ):
            raise Unsupported("E-POLICY-GRID", "Deposit grid exceeds the pinned concession policy.")
    if (
        owner.get("max_supplier_extension_days") is not None
        and max(e["days"] for e in space["extensions"]) > owner["max_supplier_extension_days"]
    ):
        raise Unsupported("E-POLICY-GRID", "Extension grid exceeds the pinned policy.")
    total = abs(case["opening_balance"]) + case["reserve"] + order["revenue"] * 2
    total += sum((e.get("amount") or 0) * 4 for e in case["baseline_events"] + order["costs"])
    total += sum(o["max"] * 4 + o["fee_flat"] for o in case["financing_offers"])
    if case.get("hypothetical_financing"):
        hyp = case["hypothetical_financing"]
        total += hyp["principal_minor"] * 4 + (hyp.get("fee_minor") or 0) + (
            hyp.get("interest_minor") or 0
        )
    for _, _, x in all_dishonours(case):
        total += (x.get("reversed_amount") or 0) * 4
        total += sum((r.get("amount") or 0) * 4 for r in x["recoveries"])
        total += sum(c["amount"] * 4 for c in x["charges"])
    for _, _, x in all_cancellations(case):
        total += x.get("received_before_as_of", 0) + x.get("paid_before_as_of", 0)
        total += sum((f.get("amount") or 0) * 4 for f in x["flows"])
    # Input amounts, expanded movements, profit differences and daily balances
    # share the supported minor-unit envelope. SQL BIGINT alone is too wide for
    # the frozen application money contract; never discover that during storage.
    if total > 9_000_000_000_000_000:
        raise AnalysisLimit("ANALYSIS_AGGREGATE_LIMIT")
    candidates = 1 + dimensions * (1 + 3 * len(space["offer_ids"]))
    if 0 not in space["deposit_pcts"] or not any(e["days"] == 0 for e in space["extensions"]):
        candidates += 1  # the always-present as-offered comparator
    days = (end - d(case["as_of"])).days + 1
    if candidates * days * 3 > 500000:
        raise AnalysisLimit("ANALYSIS_OUTPUT_LIMIT")
    variants = (
        1
        + sum(len(s["values"]) for s in case.get("sensitivity", []))
        + sum(len(u["alternatives"]) for u in case.get("uncertain_inputs", []))
    )
    evaluations = (
        dimensions * points * 6
        + candidates * 3
        + min(candidates, 40) * (case.get("scan_days", 0) + 1)
        + (case.get("scan_days", 0) + 1)
        + candidates * (case.get("scan_days", 0) + 1)
        + 303
    )
    estimated = evaluations * (days + len(case["baseline_events"]) + len(order["costs"])) * variants
    if estimated > case.get("max_work_units", 100000000):
        raise AnalysisLimit("ANALYSIS_WORK_LIMIT")
