"""Evaluation identity and freshness (engine-0.8.0).

A result is identified by the engine version and the SHA-256 of its canonical input (the
``input_hash`` every entry point reports). Every field of ``EngineInput`` belongs to exactly one
component below, so any change to cash records, obligations, settlements (they reach the input
as baseline events and linked payments), order terms, reserve, stress settings or policy changes
the hash and makes an earlier result stale. ``freshness`` also names which components changed.

The engine only compares identities. Loading the current input, comparing it with the stamp of
the result being applied, and doing both inside the same database transaction that accepts or
applies a plan (with row locks or a revision column) is the backend's responsibility, together
with user authorisation.
"""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from orderfit_mobile.engine.models import EngineInput, Frozen

COMPONENTS: dict[str, tuple[str, ...]] = {
    "cash_records": (
        "as_of", "currency", "exponent", "opening_balance", "baseline_events",
        "known_dishonours", "known_cancellations", "baseline_coverage",
    ),
    "order_terms": ("order", "order_id"),
    "reserve_and_policy": ("reserve", "owner", "policy", "strategy_space"),
    "stress": ("scenarios", "scan_days", "sensitivity", "uncertain_inputs"),
    "financing": ("financing_offers", "hypothetical_financing"),
    "review": ("review_issues", "max_work_units"),
    "source_revisions": ("source_revisions",),
}
REASONS = {
    "cash_records": "CASH_RECORDS_CHANGED",
    "order_terms": "ORDER_TERMS_CHANGED",
    "reserve_and_policy": "RESERVE_OR_POLICY_CHANGED",
    "stress": "STRESS_SETTINGS_CHANGED",
    "financing": "FINANCING_CHANGED",
    "review": "REVIEW_INPUTS_CHANGED",
    "source_revisions": "SOURCE_REVISION_CHANGED",
}


def canonical_sha(payload) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def input_digest(engine_input: EngineInput) -> str:
    """The input hash every entry point reports (canonical JSON without null fields, so inputs
    that do not use a newer optional field keep their earlier hash)."""
    return canonical_sha(engine_input.model_dump(mode="json", exclude_none=True))


class EvaluationStamp(Frozen):
    calculator_version: str
    input_hash: str
    components: dict[str, str]


class Freshness(Frozen):
    status: Literal["current", "stale"]
    reasons: list[str]
    current: EvaluationStamp


def stamp(engine_input: EngineInput, calculator_version: str | None = None) -> EvaluationStamp:
    from orderfit_mobile.engine.analyse import ENGINE_VERSION  # noqa: PLC0415 (cycle)

    engine_input = EngineInput.model_validate(engine_input.model_dump(mode="python"))
    payload = engine_input.model_dump(mode="json", exclude_none=True)
    return EvaluationStamp(
        calculator_version=calculator_version or ENGINE_VERSION,
        input_hash=canonical_sha(payload),
        components={
            name: canonical_sha({k: payload[k] for k in keys if k in payload})
            for name, keys in COMPONENTS.items()
        },
    )


def freshness(evaluated: EvaluationStamp, current_input: EngineInput) -> Freshness:
    """Is a result calculated with ``evaluated`` still valid for ``current_input``?"""
    now = stamp(current_input)
    reasons = []
    if evaluated.calculator_version != now.calculator_version:
        reasons.append("ENGINE_VERSION_CHANGED")
    for name in COMPONENTS:
        if evaluated.components.get(name) != now.components[name]:
            reasons.append(REASONS[name])
    if evaluated.input_hash != now.input_hash and not reasons:
        reasons.append("INPUT_CHANGED")
    return Freshness(status="stale" if reasons else "current", reasons=reasons, current=now)
