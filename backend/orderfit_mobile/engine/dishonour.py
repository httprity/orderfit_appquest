"""Cheque dishonour (EN-07): event transformation, validation and separate loss reporting.

Reference: docs/architecture/orderfit/EN-07-RESEARCH.md, sections 4-8.

- ``not_cleared``: the target receipt is removed (BACPS returns it before settlement).
- ``reversed``: the original credit stays (it may be in the opening balance) and a
  ``cheque_return`` outflow of the same amount is added on the reversal date.
- Recoveries and bank charges are owner-entered dated events. None is ever generated
  from a legal deadline or defaulted.
- The same transformation runs on the baseline and the candidate series, so the
  baseline-relative reserve rule is unchanged and a baseline cheque is not blamed on the
  order.
- A dishonoured target is excluded from every other stress (see ``stress.py``).
"""

from __future__ import annotations

from datetime import date, timedelta

from orderfit_mobile.engine.models import ORDER_RECEIPT_TARGETS
from orderfit_mobile.engine.models import CashEvent as Ev
from orderfit_mobile.engine.money import apply_bps
from orderfit_mobile.engine.utilities import d

OUT, IN = "out", "in"
# BACPS Operating Rules v2.0, Annexure 2: return reasons marked non-re-presentable (N).
NON_REPRESENTABLE_CODES = frozenset({2, 3, 5, 6, 7, 9, 10, 11, 13, 15, 17, 18, 19})
MAX_REPRESENTMENTS = 2  # BACPS Part I s.6.15(3), Part II s.3.7
VALIDITY_MONTHS = 6  # BACPS Part I s.6.14; NI Act s.138(a)
EXCLUDED_TARGET_KINDS = frozenset({"loan_draw"})


def scenario_dishonours(case: dict, sc: dict) -> list[tuple[str, dict]]:
    """Recorded dishonours apply in every scenario; what-if ones only in their own."""
    return [("recorded", x) for x in case.get("known_dishonours") or []] + [
        ("what_if", x) for x in sc.get("dishonours") or []
    ]


def target_keys(dishonours: list[tuple[str, dict]]) -> set[tuple[str, str]]:
    return {
        (x["target_scope"], x["target_event_id"])
        for _, x in dishonours
        if x.get("target_event_id") is not None
    }


def recovery_amounts(amount: int, recoveries: list[dict]) -> list[int]:
    """Exact recovery amounts. Basis points use the single half-up rule; when the bps
    shares sum to 100 % the last share takes the exact remainder (``split_exact`` rule)."""
    shares = [r.get("bps_of_target") for r in recoveries]
    complete = bool(shares) and None not in shares and sum(shares) == 10000
    out = []
    for index, recovery in enumerate(recoveries):
        if recovery.get("amount") is not None:
            out.append(recovery["amount"])
        elif complete and index == len(recoveries) - 1:
            out.append(amount - sum(out))
        else:
            out.append(apply_bps(amount, recovery["bps_of_target"]))
    return out


def _effect(source, x, applicable, amount=0, recovered=0, charges=0):
    unrecovered = amount - recovered
    irrecoverable = unrecovered if applicable and x["remainder"] == "irrecoverable" else 0
    return {
        "dishonour_id": x["id"],
        "source": source,
        "target_scope": x.get("target_scope"),
        "target_event_id": x.get("target_event_id"),
        "mode": x["mode"],
        "applicable": applicable,
        "attributed_to": x.get("target_scope") or "baseline",
        "dishonoured_minor": amount,
        "recovered_minor": recovered,
        "unrecovered_minor": unrecovered,
        "outstanding_receivable_minor": unrecovered - irrecoverable,
        "irrecoverable_loss_minor": irrecoverable,
        "bank_charges_minor": charges,
    }


def apply_dishonours(events: list[Ev], dishonours: list[tuple[str, dict]]):
    """Return (events, effects). Deterministic: dishonours are applied in id order.

    A target that is absent from ``events`` (an order receipt in the baseline series, or a
    deposit in a plan without one) leaves the events unchanged and is reported as not
    applicable.
    """
    by_key = {(e.scope, e.id): e for e in events}
    removed: set[tuple[str, str]] = set()
    added: list[Ev] = []
    effects = []
    for source, x in sorted(dishonours, key=lambda item: (item[1]["id"], item[0])):
        has_target = x.get("target_event_id") is not None
        target = by_key.get((x["target_scope"], x["target_event_id"])) if has_target else None
        if has_target and target is None:
            effects.append(_effect(source, x, applicable=False))
            continue
        scope = x.get("target_scope") or "baseline"
        amount = target.amount if target is not None else x["reversed_amount"]
        certainty = "confirmed" if source == "recorded" else "assumed"
        if x["mode"] == "not_cleared":
            removed.add((target.scope, target.id))
        else:
            added.append(
                Ev(f"{x['id']}:return", d(x["reversal_date"]), amount, OUT, "cheque_return",
                   certainty, scope)
            )
        recovered = recovery_amounts(amount, x["recoveries"])
        for k, (recovery, value) in enumerate(zip(x["recoveries"], recovered, strict=True), 1):
            if value > 0:
                added.append(
                    Ev(f"{x['id']}:recovery:{k}", d(recovery["date"]), value, IN,
                       "cheque_recovery", recovery["certainty"], scope)
                )
        for j, charge in enumerate(x["charges"], 1):
            added.append(
                Ev(f"{x['id']}:charge:{j}", d(charge["date"]), charge["amount"], OUT,
                   "bank_charge", charge["certainty"], scope)
            )
        charges = sum(c["amount"] for c in x["charges"])
        effects.append(_effect(source, x, True, amount, sum(recovered), charges))
    kept = [e for e in events if (e.scope, e.id) not in removed]
    return kept + added, effects


def all_dishonours(case: dict) -> list[tuple[str, str | None, dict]]:
    rows = [("recorded", None, x) for x in case.get("known_dishonours") or []]
    for name in ("downside", "severe"):
        rows += [("what_if", name, x) for x in case["scenarios"][name].get("dishonours") or []]
    return rows


def dishonour_dates(case: dict) -> list[date]:
    """Every date a dishonour can add, so the horizon covers it in full."""
    out = []
    for _, _, x in all_dishonours(case):
        if x.get("reversal_date"):
            out.append(d(x["reversal_date"]))
        out += [d(r["date"]) for r in x["recoveries"]] + [d(c["date"]) for c in x["charges"]]
    return out


def add_months(day: date, months: int) -> date:
    """Calendar months forward; a day missing in the target month clamps to its last day."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    following = date(year + month // 12, month % 12 + 1, 1)
    return date(year, month, min(day.day, (following - timedelta(days=1)).day))


def _target(case: dict, x: dict):
    """(date, amount or None, problem) for a dishonour target, from the confirmed input."""
    if x.get("target_event_id") is None:
        return None, x["reversed_amount"], None
    if x["target_scope"] == "baseline":
        event = next((e for e in case["baseline_events"] if e["id"] == x["target_event_id"]),
                     None)
        if event is None or event["direction"] != IN or event["kind"] in EXCLUDED_TARGET_KINDS:
            return None, None, "target is not a baseline receipt"
        return d(event["date"]), event["amount"], None
    order, space = case["order"], case["strategy_space"]
    if x["target_event_id"] == ORDER_RECEIPT_TARGETS[0]:
        if not any(space["deposit_pcts"]) or not order["anchor_dates"].get("order"):
            return None, None, "no plan has a customer deposit"
        return d(order["anchor_dates"]["order"]) + timedelta(days=space["deposit_lead_days"]), \
            None, None
    anchor = order["anchor_dates"].get(order["terms"]["anchor"])
    return d(anchor) + timedelta(days=order["terms"]["days"]), None, None


def validate_dishonours(case: dict) -> tuple[list[dict], list[dict]]:
    """(warnings, blocks). Blocks are data conflicts; warnings never change a figure."""
    flags, blocks = [], []
    rows = all_dishonours(case)
    if not rows:
        return flags, blocks
    as_of = d(case["as_of"])
    baseline_refs = {e["invoice_ref"] for e in case["baseline_events"] if e.get("invoice_ref")}

    def block(code, x, message):
        blocks.append({"code": code, "message": f"dishonour {x['id']}: {message}"})

    for _, _, x in rows:
        target_date, target_amount, problem = _target(case, x)
        if problem:
            block("E-INVALID-TARGET", x, problem)
            continue
        dates = [d(r["date"]) for r in x["recoveries"]] + [d(c["date"]) for c in x["charges"]]
        if x.get("reversal_date"):
            dates.append(d(x["reversal_date"]))
        if any(day < as_of for day in dates):
            block("E-DATE-IN-PAST", x, "a recovery, charge or reversal is dated before as_of")
        start = target_date or as_of
        if x["mode"] == "reversed" and d(x["reversal_date"]) < start:
            block("E-DATE-ORDER", x, "reversal is dated before the credited receipt")
        recover_from = d(x["reversal_date"]) if x["mode"] == "reversed" else start
        if any(d(r["date"]) < recover_from for r in x["recoveries"]):
            block("E-DATE-ORDER", x, "a recovery is dated before the dishonour")
        if any(d(c["date"]) < start for c in x["charges"]):
            block("E-DATE-ORDER", x, "a charge is dated before the dishonoured receipt")
        measures = {r.get("amount") is not None for r in x["recoveries"]}
        if len(measures) > 1:
            block("E-INVALID-RECOVERY", x, "recoveries mix amounts and basis points")
        elif target_amount is not None and sum(
            r["amount"] for r in x["recoveries"] if r.get("amount") is not None
        ) > target_amount:
            block("E-RECOVERY-EXCEEDS", x, "recoveries exceed the dishonoured amount")
        for r in x["recoveries"]:
            if r.get("recovery_ref") in baseline_refs:
                block("E-DUPLICATE-RECOVERY", x, f"recovery {r['recovery_ref']} is also a baseline event")
        for c in x["charges"]:
            if c.get("charge_ref") in baseline_refs:
                block("E-DUPLICATE-CHARGE", x, f"charge {c['charge_ref']} is also a baseline event")
        flags += _legal_warnings(x)

    recorded = [x for source, _, x in rows if source == "recorded"]
    for name in ("downside", "severe"):
        group = recorded + [x for _, scenario, x in rows if scenario == name]
        ids = [x["id"] for x in group]
        targets = [(x["target_scope"], x["target_event_id"]) for x in group
                   if x.get("target_event_id") is not None]
        if len(ids) != len(set(ids)) or len(targets) != len(set(targets)):
            blocks.append({"code": "E-DUPLICATE-DISHONOUR",
                           "message": f"a dishonour id or receipt is repeated in {name}"})
        for code, key, items in (
            ("E-DUPLICATE-RECOVERY", "recovery_ref", "recoveries"),
            ("E-DUPLICATE-CHARGE", "charge_ref", "charges"),
        ):
            refs = [i[key] for x in group for i in x[items] if i.get(key)]
            if len(refs) != len(set(refs)):
                blocks.append({"code": code, "message": f"a {key} is used twice in {name}"})
    return _unique(flags), _unique(blocks)


def _unique(items):
    out = []
    for item in items:
        if item not in out:
            out.append(item)
    return out


def _legal_warnings(x: dict) -> list[dict]:
    """BACPS and NI Act limits as information only: they never create or move cash."""
    flags = []
    presented = [r for r in x["recoveries"] if r["via"] == "re_presentment"]
    if len(presented) > MAX_REPRESENTMENTS:
        flags.append({"code": "W-REPRESENTMENT-LIMIT",
                      "message": f"dishonour {x['id']}: BACPS allows at most two re-presentments"})
    if presented and x.get("return_reason_code") in NON_REPRESENTABLE_CODES:
        flags.append({"code": "W-REPRESENTMENT-NOT-ALLOWED",
                      "message": f"dishonour {x['id']}: return reason {x['return_reason_code']} "
                                 "is not re-presentable under BACPS Annexure 2"})
    if presented and x.get("cheque_issue_date"):
        valid_until = add_months(d(x["cheque_issue_date"]), VALIDITY_MONTHS)
        if any(d(r["date"]) > valid_until for r in presented):
            flags.append({"code": "W-REPRESENTMENT-STALE",
                          "message": f"dishonour {x['id']}: re-presentment after the cheque's "
                                     f"six-month validity ({valid_until.isoformat()})"})
    return flags
