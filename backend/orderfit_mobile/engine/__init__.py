"""Decision engine: pure, deterministic, no AI, no I/O.

Import rule (enforced by tests/test_architecture.py): this package may import
only the standard library, pydantic, and itself. Never agent/, api/, store/,
config, or any network/AI library.

Public entry points:

- ``analyse(EngineInput) -> Result``: search and recommendation for one order;
- ``evaluate_plan(EngineInput, PlanAdjustments | None) -> PlanEvaluation``: one exact plan;
- ``minimum_advance(EngineInput, ...) -> MinimumAdvance``: exact smallest advance;
- ``recommend_plans(EngineInput, PlanAlternatives) -> Discovery``: bounded combined-plan
  discovery over supplied alternatives (engine-0.8.0);
- ``forecast_baseline(ForecastInput) -> BaselineForecast``: business cash forecast without an
  order (engine-0.8.0);
- ``reconcile(BusinessLedger) -> Reconciliation``, ``with_business_baseline`` and
  ``reevaluation_input``: the business-wide baseline and confirmed-order re-evaluation inputs
  (engine-0.8.0);
- ``stamp`` / ``freshness``: evaluation identity and staleness (engine-0.8.0).

Integration helpers (no calculation of their own; see docs/appquest/INTEGRATION-GUIDE.md):

- ``required_coverage``: the cash-records date the verdict depends on (P-06);
- ``explicit_terms``: saved legacy terms as an explicit payment plan;
- ``summarize``: one frontend summary of an ``analyse`` result or an exact plan;
- ``fit_order(EngineInput, FitRequest)``: the order-fitting screen (preview, minimum advance,
  bounded recommendation).
"""

from orderfit_mobile.engine.analyse import ENGINE_VERSION, analyse
from orderfit_mobile.engine.compose import (
    Composition,
    CompositionError,
    reevaluation_input,
    with_business_baseline,
)
from orderfit_mobile.engine.discover import (
    Discovery,
    FinancingOption,
    PlanAlternatives,
    SupplierOption,
    recommend_plans,
)
from orderfit_mobile.engine.fitting import FitRequest, FitResponse, fit_order
from orderfit_mobile.engine.forecast import BaselineForecast, ForecastInput, forecast_baseline
from orderfit_mobile.engine.integration import (
    CoverageRequirement,
    ExplicitTerms,
    FinancialSummary,
    explicit_terms,
    required_coverage,
    summarize,
)
from orderfit_mobile.engine.ledger import (
    ActualTransaction,
    BusinessLedger,
    Obligation,
    OpeningCash,
    OrderRecord,
    Reconciliation,
    Settlement,
    reconcile,
)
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
from orderfit_mobile.engine.revision import EvaluationStamp, Freshness, freshness, stamp

__all__ = [
    "ENGINE_VERSION",
    "ActualTransaction",
    "BaselineForecast",
    "BusinessLedger",
    "CoverageRequirement",
    "Composition",
    "CompositionError",
    "Discovery",
    "EvaluationStamp",
    "ExplicitTerms",
    "FinancialSummary",
    "FinancingOption",
    "FitRequest",
    "FitResponse",
    "ForecastInput",
    "Freshness",
    "Installment",
    "Obligation",
    "OpeningCash",
    "OrderRecord",
    "PlanAdjustments",
    "PlanAlternatives",
    "PlanEvaluation",
    "PlanFinancing",
    "PlanInputError",
    "Reconciliation",
    "Settlement",
    "SupplierCharge",
    "SupplierOption",
    "analyse",
    "evaluate_plan",
    "explicit_terms",
    "fit_order",
    "forecast_baseline",
    "freshness",
    "minimum_advance",
    "recommend_plans",
    "reconcile",
    "reevaluation_input",
    "required_coverage",
    "stamp",
    "summarize",
    "with_business_baseline",
]
