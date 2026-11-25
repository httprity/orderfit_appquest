"""Manual migration check: the ported engine returns byte-identical results to the legacy one.

Not collected by pytest (no ``test_`` prefix), because it imports ``backend_legacy`` and the
mobile backend must not depend on the legacy package at runtime. Run from ``backend/``:

    PYTHONPATH=../backend_legacy uv run --locked python tests/engine/check_legacy_equivalence.py

For every reference case in docs/architecture/orderfit/fixtures/cases/ and every audit
case in test_audit_hand_cases.py, the same engine input is analysed by
``orderfit.engine`` (legacy) and ``orderfit_mobile.engine`` (ported), and the complete
``Result`` (calculator version, input hash, decision, every candidate, series, event and
diagnostic) is compared as canonical JSON. Exit code 1 on any difference.
"""

import copy
import importlib.util
import json
from pathlib import Path

from orderfit.engine import analyse as legacy_analyse
from orderfit.engine.models import EngineInput as LegacyInput

from orderfit_mobile.engine import analyse as mobile_analyse
from orderfit_mobile.engine.models import EngineInput as MobileInput

HERE = Path(__file__).resolve().parent


def _module(name: str):
    # Loaded by path: ``tests`` also exists in backend_legacy, which is on PYTHONPATH here.
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hand = _module("test_audit_hand_cases")
adapter = _module("reference_adapter")
ROOT, fixture_input, load = adapter.ROOT, adapter.fixture_input, adapter.load


def canonical(result) -> str:
    return json.dumps(result.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))


def hand_inputs() -> dict[str, dict]:
    loan = copy.deepcopy(hand.BASE)
    loan["financing_offers"] = [hand.LOAN]
    loan["strategy_space"]["offer_ids"] = ["L1"]
    stress = copy.deepcopy(hand.BASE)
    stress["scenarios"] = {"downside": {"order_receipt_haircut_bps": 2000},
                           "severe": {"cost_overrun_bps": 1000}}
    rounding = copy.deepcopy(hand.BASE)
    rounding["order"]["deposit_discount_bps_per_10pct"] = 25
    rounding["strategy_space"]["deposit_pcts"] = [0, 15]
    return {"H-BASE": hand.BASE, "H-LOAN": loan, "H-STRESS": stress, "H-ROUNDING": rounding}


def main() -> int:
    cases = {path.stem: fixture_input(load(path.stem)).model_dump(mode="json")
             for path in sorted((ROOT / "cases").glob("*.json"))}
    cases |= hand_inputs()
    failures = 0
    for label, raw in cases.items():
        legacy = legacy_analyse(LegacyInput.model_validate(raw))
        mobile = mobile_analyse(MobileInput.model_validate(raw))
        same = canonical(legacy) == canonical(mobile)
        failures += not same
        print(f"{'SAME' if same else 'DIFF'} {label:<11} {mobile.calculator_version} "
              f"{mobile.decision:<24} {mobile.input_hash[:12]} "
              f"candidates={len(mobile.catalogue)} bytes={len(canonical(mobile))}")
    print(f"\n{len(cases) - failures} of {len(cases)} results byte-identical")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
