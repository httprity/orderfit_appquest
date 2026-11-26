"""Manual check: without dishonour inputs the mobile engine matches the legacy engine exactly.

Not collected by pytest (no ``test_`` prefix), because it imports ``backend_legacy`` and the
mobile backend must not depend on the legacy package at runtime. Run from ``backend/``:

    PYTHONPATH=../backend_legacy uv run --locked python tests/engine/check_legacy_equivalence.py

For every reference case in docs/architecture/orderfit/fixtures/cases/ and every audit
case in test_audit_hand_cases.py, the same engine input is analysed by
``orderfit.engine`` (legacy, engine-0.2.1) and ``orderfit_mobile.engine`` (engine-0.4.0),
and the complete ``Result`` is compared as canonical JSON: input hash, decision, every
candidate, series, event and diagnostic.

Two metadata differences are expected and removed explicitly before the comparison, and
nothing else: ``calculator_version`` (engine-0.2.1 -> engine-0.4.0, EN-07 and EN-06) and
the new ``ScenarioMetrics.dishonours`` and ``ScenarioMetrics.cancellations`` fields, which
must be ``null`` when no dishonour or cancellation is given.
The input hash must be identical. Exit code 1 on any other difference.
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
EXPECTED_VERSIONS = ("engine-0.2.1", "engine-0.4.0")


def _module(name: str):
    # Loaded by path: ``tests`` also exists in backend_legacy, which is on PYTHONPATH here.
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hand = _module("test_audit_hand_cases")
adapter = _module("reference_adapter")
ROOT, fixture_input, load = adapter.ROOT, adapter.fixture_input, adapter.load


def without_new_metadata(value):
    """Drop only the EN-07/EN-06 fields that are null without dishonours or cancellations;
    fail if either is not null."""
    if isinstance(value, dict):
        for field in ("dishonours", "cancellations"):
            if field in value:
                assert value[field] is None, f"{field} reporting on an input without them"
                value = {k: v for k, v in value.items() if k != field}
        return {k: without_new_metadata(v) for k, v in value.items()}
    if isinstance(value, list):
        return [without_new_metadata(v) for v in value]
    return value


def canonical(result, strip: bool = False) -> str:
    body = result.model_dump(mode="json")
    if strip:
        body = without_new_metadata(body)
    body.pop("calculator_version")
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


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


def legacy_shape(raw: dict) -> dict:
    """The same input without the EN-07 keys, which the legacy model does not know."""
    raw = copy.deepcopy(raw)
    assert raw.pop("known_dishonours", None) is None
    assert raw.pop("known_cancellations", None) is None
    for stress in raw["scenarios"].values():
        assert stress.pop("dishonours", None) is None
        assert stress.pop("cancellations", None) is None
    return raw


def main() -> int:
    cases = {path.stem: legacy_shape(fixture_input(load(path.stem)).model_dump(mode="json"))
             for path in sorted((ROOT / "cases").glob("*.json"))}
    cases |= hand_inputs()
    failures = 0
    for label, raw in cases.items():
        legacy = legacy_analyse(LegacyInput.model_validate(raw))
        mobile = mobile_analyse(MobileInput.model_validate(raw))
        versions = (legacy.calculator_version, mobile.calculator_version)
        same = (
            versions == EXPECTED_VERSIONS
            and legacy.input_hash == mobile.input_hash
            and canonical(legacy) == canonical(mobile, strip=True)
        )
        failures += not same
        print(f"{'SAME' if same else 'DIFF'} {label:<11} {versions[0]}->{versions[1]} "
              f"{mobile.decision:<24} hash={mobile.input_hash[:12]} "
              f"candidates={len(mobile.catalogue)} bytes={len(canonical(mobile, strip=True))}")
    print(f"\n{len(cases) - failures} of {len(cases)} results identical apart from the "
          "calculator version and the null dishonours and cancellations fields")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
