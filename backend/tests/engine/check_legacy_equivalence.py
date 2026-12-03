"""Manual check: without dishonour inputs the mobile engine matches the legacy engine exactly.

Not collected by pytest (no ``test_`` prefix), because it imports ``backend_legacy`` and the
mobile backend must not depend on the legacy package at runtime. Run from ``backend/``:

    PYTHONPATH=../backend_legacy uv run --locked python tests/engine/check_legacy_equivalence.py

For every reference case in docs/architecture/orderfit/fixtures/cases/ and every audit
case in test_audit_hand_cases.py, the same engine input is analysed by
``orderfit.engine`` (legacy, engine-0.2.1) and ``orderfit_mobile.engine`` (engine-0.7.0),
and the complete ``Result`` is compared as canonical JSON: input hash, decision, every
candidate, series, event and diagnostic.

Two metadata differences are expected and removed explicitly before the comparison, and
nothing else: ``calculator_version`` (engine-0.2.1 -> engine-0.7.0, EN-07, EN-06, P-06 and the
product assessment), the engine-0.6.0+ ``assessment`` (a new output beside the legacy figures), and
the new ``ScenarioMetrics.dishonours`` and ``ScenarioMetrics.cancellations`` fields, which
must be ``null`` when no dishonour or cancellation is given.

P-06 (engine-0.5.0): the inputs carry no coverage statement, exactly as the legacy engine sees
them, so the mobile engine withholds or qualifies the verdict. ``undo_coverage_gate`` removes
only that: the coverage diagnostics, the one coverage escalation at the front of the list, the
new empty-baseline warning, and it restores ``decision`` and ``recommended`` from
``calculated_decision`` and ``calculated_recommended``. Everything else, including the input
hash, every candidate, series and event, must be identical. Exit code 1 on any other difference.
"""

import copy
import importlib.util
import json
import sys
import types
from pathlib import Path

from orderfit.engine import analyse as legacy_analyse
from orderfit.engine.models import EngineInput as LegacyInput

from orderfit_mobile.engine import analyse as mobile_analyse
from orderfit_mobile.engine.models import EngineInput as MobileInput

HERE = Path(__file__).resolve().parent
EXPECTED_VERSIONS = ("engine-0.2.1", "engine-0.8.0")


PACKAGE = "mobile_engine_tests"


def _module(name: str):
    # Loaded by path: ``tests`` also exists in backend_legacy, which is on PYTHONPATH here.
    # A stand-in package lets the helpers' relative imports (coverage_assumption) resolve.
    if PACKAGE not in sys.modules:
        package = types.ModuleType(PACKAGE)
        package.__path__ = [str(HERE)]
        sys.modules[PACKAGE] = package
    spec = importlib.util.spec_from_file_location(f"{PACKAGE}.{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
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


COVERAGE_CODES = {"E-NO-BASELINE-DATA", "E-COVERAGE-UNVERIFIED", "E-BASELINE-COVERAGE",
                  "E-COVERAGE-ACKNOWLEDGED"}
EMPTY_BASELINE_FLAG = "no baseline events are recorded"


def undo_coverage_gate(body: dict) -> dict:
    """Remove exactly what the P-06 coverage gate adds; see the module docstring."""
    diag = dict(body["diagnostics"])
    if "coverage" not in diag:
        return body
    escalations = list(diag["escalations"])
    if escalations and escalations[0]["code"] in COVERAGE_CODES:
        escalations.pop(0)
    assert not any(e["code"] in COVERAGE_CODES for e in escalations)
    diag["escalations"] = escalations
    diag["escalate"] = bool(escalations)
    diag["decision"] = diag["calculated_decision"]
    diag["recommended"] = diag["calculated_recommended"]
    diag["flags"] = [f for f in diag["flags"] if EMPTY_BASELINE_FLAG not in f["message"]]
    for key in ("coverage", "calculated_decision", "calculated_recommended", "decision_status"):
        diag.pop(key)
    return {**body, "diagnostics": diag, "decision": diag["decision"],
            "recommended": diag["recommended"]}


def canonical(result, strip: bool = False) -> str:
    body = result.model_dump(mode="json")
    if strip:
        body = undo_coverage_gate(without_new_metadata(body))
    body.pop("calculator_version")
    body.pop("assessment", None)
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
    assert raw.pop("baseline_coverage", None) is None
    for stress in raw["scenarios"].values():
        assert stress.pop("dishonours", None) is None
        assert stress.pop("cancellations", None) is None
        assert stress.pop("source", None) is None  # engine-0.6.0
    # engine-0.6.0/0.7.0 optional inputs: absent in every legacy-shaped case.
    assert raw.pop("policy", None) is None
    assert raw.pop("hypothetical_financing", None) is None
    # engine-0.8.0 optional inputs: absent in every legacy-shaped case.
    assert raw.pop("order_id", None) is None
    assert raw.pop("source_revisions", None) is None
    for event in raw["baseline_events"]:
        for key in ("origin", "source_id", "order_id", "reverses_event_id"):
            assert event.pop(key, None) is None
    for cost in raw["order"]["costs"]:
        assert cost.pop("overrun_exposure", None) is None
        assert cost.pop("paid", None) is None
    for offer in raw["financing_offers"]:
        assert offer.pop("funding_confirmed", None) is None
    for extension in raw["strategy_space"]["extensions"]:
        assert extension.pop("agreed", None) is None
    assert raw["order"].pop("payment_plan", None) is None  # (and with it ``received``)
    return raw


def main() -> int:
    cases = {path.stem: legacy_shape(fixture_input(load(path.stem), coverage=False)
                                     .model_dump(mode="json"))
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
        coverage = mobile.diagnostics.get("coverage") or {}
        print(f"{'SAME' if same else 'DIFF'} {label:<11} {versions[0]}->{versions[1]} "
              f"{legacy.decision:<23} -> {mobile.decision:<23} "
              f"{coverage.get('status', '-'):<11} hash={mobile.input_hash[:12]} "
              f"candidates={len(mobile.catalogue)} bytes={len(canonical(mobile, strip=True))}")
    print(f"\n{len(cases) - failures} of {len(cases)} results identical apart from the "
          "calculator version, the null dishonours and cancellations fields, the P-06 "
          "coverage gate and the engine-0.6.0+ assessment")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
