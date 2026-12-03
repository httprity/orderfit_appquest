"""Decision engine: pure, deterministic, no AI, no I/O.

Import rule (enforced by tests/test_architecture.py): this package may import
only the standard library, pydantic, and itself. Never agent/, api/, store/,
config, or any network/AI library.

Public entry points: ``analyse(EngineInput) -> Result`` (search and recommendation) and
``evaluate_plan(EngineInput, PlanAdjustments | None) -> PlanEvaluation`` (one exact plan) and
``minimum_advance(EngineInput, ...) -> MinimumAdvance`` (exact smallest advance).
"""

from orderfit_mobile.engine.analyse import ENGINE_VERSION, analyse
from orderfit_mobile.engine.plan import (
    Installment,
    PlanAdjustments,
    PlanEvaluation,
    PlanFinancing,
    PlanInputError,
    SupplierCharge,
    evaluate_plan,
    minimum_advance,
)

__all__ = [
    "ENGINE_VERSION",
    "Installment",
    "PlanAdjustments",
    "PlanEvaluation",
    "PlanFinancing",
    "PlanInputError",
    "SupplierCharge",
    "analyse",
    "evaluate_plan",
    "minimum_advance",
]
