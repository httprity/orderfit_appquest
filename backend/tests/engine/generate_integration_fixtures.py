"""Write the integration reference fixtures to docs/appquest/integration/fixtures/.

    cd backend && .venv/Scripts/python -m tests.engine.generate_integration_fixtures

Inputs come from ``integration_cases`` (revised product) and from the backend's own mapper on
the stored legacy snapshot (``agent/samples/of01_snapshot.json``). Outputs are what the engine
returns today; ``test_integration_fixtures`` recomputes them and checks the key figures by hand.
Regenerate only for a deliberate, reviewed engine change, never to make a test pass.
"""

from __future__ import annotations

import json
from pathlib import Path

from orderfit_mobile.engine import analyse, fit_order, required_coverage, summarize
from orderfit_mobile.engine.fitting import FitRequest
from orderfit_mobile.engine.models import EngineInput

from .integration_cases import SEEDS, seeded_input

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/appquest/integration/fixtures"
SNAPSHOT = ROOT / "backend/orderfit_mobile/agent/samples/of01_snapshot.json"

COVERAGE_STATES = {
    "not_stated": None,
    "confirmed_too_short": {"complete_through": "2026-11-02"},
    "confirmed_one_day_short": {"complete_through": "2027-01-26"},
    "confirmed_exactly": {"complete_through": "2027-01-27"},
    "gap_acknowledged": {"gap_acknowledged_through": "2027-01-27"},
}

FIT_EXAMPLES = {
    "nahar_10pct_upfront_saved_date": ("OF-2839", {"advance": {"bps": 1000}}),
    "nahar_minimum_advance": ("OF-2839", {"mode": "minimum_advance"}),
    "nahar_advance_amount_72500": ("OF-2839", {"advance": {"amount_minor": 7250000}}),
    "apon_minimum_advance_saved_date": ("OF-2832", {"mode": "minimum_advance"}),
    "apon_minimum_advance_16_dec": (
        "OF-2832", {"mode": "minimum_advance", "advance_date": "2026-12-16"}),
    "apon_supplier_paid_30_jan": ("OF-2832", {"cost_dates": {"supplier": "2027-01-30"}}),
    "apon_hypothetical_financing_300000": ("OF-2832", {"hypothetical_financing": {
        "principal_minor": 30000000, "disbursement_date": "2026-12-16",
        "repayment_date": "2027-01-30", "fee_bps": 200, "fee_timing": "paid_at_repayment",
        "interest_basis": "none"}}),
}


def dump(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n",
                    encoding="utf-8")


def legacy_engine_input() -> dict:
    from orderfit_mobile.services.evaluations import _to_engine_input  # noqa: PLC0415

    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    return _to_engine_input(snapshot).model_dump(mode="json")


def with_coverage(raw: dict, cov) -> EngineInput:
    raw = json.loads(json.dumps(raw))
    if cov is not None:
        raw["baseline_coverage"] = cov
    return EngineInput.model_validate(raw)


def main() -> None:
    for order_id in SEEDS:
        raw = seeded_input(order_id)
        dump(OUT / f"revised/{order_id}.input.json", raw)
        dump(OUT / f"revised/{order_id}.summary.json",
             summarize(analyse(EngineInput.model_validate(raw))).model_dump(mode="json"))
    fits = {}
    for name, (order_id, request) in FIT_EXAMPLES.items():
        response = fit_order(EngineInput.model_validate(seeded_input(order_id)),
                             FitRequest.model_validate(request))
        fits[name] = {"order_id": order_id, "request": request,
                      "response": response.model_dump(mode="json")}
    dump(OUT / "revised/fit_examples.json", fits)

    legacy = legacy_engine_input()
    dump(OUT / "legacy/of01_engine_input.json", legacy)
    states = {}
    for name, cov in COVERAGE_STATES.items():
        ei = with_coverage(legacy, cov)
        states[name] = {
            "baseline_coverage": cov,
            "required_coverage": required_coverage(ei).model_dump(mode="json"),
            "summary": summarize(analyse(ei)).model_dump(mode="json"),
        }
    dump(OUT / "legacy/of01_coverage_states.json", states)


if __name__ == "__main__":
    main()
