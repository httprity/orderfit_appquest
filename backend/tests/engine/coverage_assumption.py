"""The one test assumption added for P-06 (engine-0.5.0).

Every test input and reference fixture written before engine-0.5.0 predates baseline coverage
statements. Those tests check the financial logic and the verdict it produces, which is what an
engine-0.5.0 verdict means once the owner has confirmed the records. They therefore run with
``RECORDS_CONFIRMED`` unless they already state coverage themselves.

The fixture files are not changed. ``tests/engine/test_coverage.py`` runs the same fixtures with
no coverage statement and checks that the verdict is withheld while every figure is identical.
"""

from copy import deepcopy

RECORDS_CONFIRMED = {"complete_through": "2100-12-31"}

# Diagnostics keys that engine-0.5.0 adds and the pre-0.5.0 goldens cannot contain.
COVERAGE_KEYS = ("coverage", "calculated_decision", "calculated_recommended", "decision_status")


def confirmed(raw: dict) -> dict:
    """A copy of ``raw`` with the records confirmed complete, unless it states coverage already."""
    out = deepcopy(raw)
    out.setdefault("baseline_coverage", dict(RECORDS_CONFIRMED))
    return out


def without_coverage_keys(diagnostics: dict) -> dict:
    return {k: v for k, v in diagnostics.items() if k not in COVERAGE_KEYS}
