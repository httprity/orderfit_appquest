import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import Connection, Engine, RowMapping, text

from orderfit_mobile.contracts.evaluations import (
    CancellationEffectView,
    CashSeriesPointView,
    CashSeriesView,
    CounterTermOptionView,
    DatedEventView,
    EvaluateOrderRequest,
    EvaluationView,
    MinimumChangeView,
    OperationView,
    OrderCoverageRequirementView,
    ScenarioSummaryView,
)
from orderfit_mobile.contracts.orders import ExplicitPaymentTerms, OrderCostLine, ReviewFinding
from orderfit_mobile.engine import analyse, required_coverage, summarize
from orderfit_mobile.engine.integration import FinancialSummary
from orderfit_mobile.engine.models import (
    AdvanceTerm,
    BaselineCoverage,
    BusinessPolicy,
    Cancellation,
    Candidate,
    Cost,
    Dishonour,
    EngineInput,
    EventInput,
    Extension,
    Order,
    Owner,
    PaymentPlan,
    RemainingTerm,
    Result,
    Space,
    Stress,
    Terms,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.identity import set_scope
from orderfit_mobile.services.obligation_forecast import snapshot_forecast_is_current
from orderfit_mobile.services.orders import _resolve_review, canonical_bytes

_VERDICT_DECISIONS = {"accept_as_is", "accept_with_changes", "decline_or_renegotiate"}
_SCENARIOS = ("base", "downside", "severe")
_TARGET_LEVEL = {"base": 1, "downside": 2, "severe": 3}


class EvaluationNonVerdictError(Exception):
    """Raised when the engine stops without a valid financial verdict."""

    def __init__(self, decision: str, code: str, message: str) -> None:
        super().__init__(message)
        self.decision = decision
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ComputedEvaluation:
    engine_version: str
    reference_input_hash: str
    decision: str
    risk_level: str
    target_resilience_level: int
    reason_codes: list[str]
    baseline: list[ScenarioSummaryView]
    as_is: CounterTermOptionView
    counter_terms: list[CounterTermOptionView]
    recommended_option_key: str | None
    minimum_change: MinimumChangeView | None
    alerts: list[ReviewFinding]
    assumptions: list[str]
    series_by_option: dict[str, dict[str, list[CashSeriesPointView]]]
    summary: FinancialSummary | None = None


def _explicit_payment_plan(terms: ExplicitPaymentTerms, revenue: int) -> PaymentPlan:
    if terms.advance_bps is not None and (terms.advance_date or terms.advance_minor(revenue)):
        advance = AdvanceTerm(bps=terms.advance_bps, date=terms.advance_date)
    else:
        # A percentage that rounds down to zero needs no advance date. The
        # chosen basis points remain on the immutable saved input.
        advance = AdvanceTerm(
            amount_minor=int(terms.advance_amount_minor or "0"), date=terms.advance_date
        )
    return PaymentPlan(
        advance=advance,
        # A fully advanced plan still needs an engine anchor. No remaining
        # amount is emitted in the schedule or displayed in its summary.
        remaining=RemainingTerm(date=terms.remaining_date or terms.advance_date),
    )


def _to_engine_input(snapshot_payload: dict) -> EngineInput:
    order = snapshot_payload["order"]
    opening = snapshot_payload["opening_cash"]
    reserve = snapshot_payload["reserve_policy"]
    obligations = snapshot_payload.get("obligations", [])

    revenue = int(order["order_value_minor"])
    order_date = date.fromisoformat(order["order_date"])
    delivery_date = date.fromisoformat(order["delivery_date"])
    as_of_date = date.fromisoformat(opening["as_of_date"])

    costs: list[Cost] = []
    terms = (
        ExplicitPaymentTerms.model_validate(order["payment_terms"])
        if order.get("payment_terms") is not None else None
    )
    supplier_cost = order.get("supplier_cost")
    if terms is not None:
        for raw_line in order["costs"]:
            line = OrderCostLine.model_validate(raw_line)
            costs.append(Cost(
                id=line.id,
                date=line.date,
                amount=int(line.amount_minor) if line.amount_minor is not None else None,
                kind=line.kind,
                incremental=True,
                deferrable=False,
            ))
    elif supplier_cost is not None:
        costs.append(
            Cost(
                id="supplier_cost",
                date=date.fromisoformat(supplier_cost["event_date"]),
                amount=int(supplier_cost["amount_minor"]),
                kind="supplier_payment",
                incremental=True,
                deferrable=False,
            )
        )

    baseline_events: list[EventInput] = []
    for idx, ob in enumerate(obligations):
        forecast_date = ob.get("forecast_date", ob["event_date"])
        forecast_amount = int(ob.get("forecast_amount_minor") or ob["amount_minor"])
        if forecast_date is None or forecast_amount == 0:
            continue
        default_kind = "ar_collection" if ob["direction"] == "in" else "ap_payment"
        baseline_events.append(
            EventInput(
                id=str(ob.get("id") or f"ob_{idx}"),
                date=date.fromisoformat(forecast_date),
                amount=forecast_amount,
                direction=ob["direction"],
                kind=ob.get("kind") or default_kind,
                certainty=ob.get("certainty") or "confirmed",
                invoice_ref=ob.get("invoice_ref"),
            )
        )
    for cp in snapshot_payload.get("cash_postings", []):
        baseline_events.append(
            EventInput(
                id=f"cp:{cp['id']}",
                date=date.fromisoformat(cp["effective_date"]),
                amount=int(cp["amount_minor"]),
                direction=cp["direction"],
                kind="other",
                certainty="confirmed",
            )
        )

    baseline_events.extend(
        EventInput.model_validate_json(json.dumps(event))
        for event in snapshot_payload.get("cheque_events", [])
    )
    known_dishonours = [
        Dishonour.model_validate_json(json.dumps(dishonour))
        for dishonour in snapshot_payload.get("known_dishonours", [])
    ]
    known_cancellations = [
        Cancellation.model_validate_json(json.dumps(cancellation))
        for cancellation in snapshot_payload.get("known_cancellations", [])
    ]

    complete_through = (snapshot_payload.get("records_coverage") or {}).get("complete_through")
    policy = snapshot_payload.get("policy")
    return EngineInput(
        policy=BusinessPolicy.model_validate(policy) if policy is not None else None,
        baseline_coverage=(
            BaselineCoverage(complete_through=complete_through) if complete_through else None
        ),
        known_dishonours=known_dishonours or None,
        known_cancellations=known_cancellations or None,
        as_of=as_of_date,
        opening_balance=int(
            (snapshot_payload.get("opening_balance_reconciliation") or {})
            .get("engine_amount_minor", opening["amount_minor"])
        ),
        reserve=int(reserve["min_reserve_minor"]),
        currency="BDT",
        exponent=2,
        baseline_events=baseline_events,
        order=Order(
            revenue=revenue,
            anchor_dates={"order": order_date, "delivery": delivery_date, "invoice": delivery_date},
            terms=Terms(anchor="order", days=int(order["payment_days"])) if terms is None else None,
            payment_plan=_explicit_payment_plan(terms, revenue) if terms else None,
            costs=costs,
            deposit_discount_bps_per_10pct=50 if terms is None else 0,
        ),
        financing_offers=[],
        owner=Owner(
            priorities=["profit", "independence_any", "simplicity"],
            min_order_profit=0,
            max_financing_cost=None,
            target_scenario="downside",
            close_call_bps=200,
        ),
        strategy_space=Space(
            deposit_pcts=[0, 10, 20, 25, 30, 40, 50]
            if terms is None or terms.remaining_date else [0],
            deposit_lead_days=7 if terms is None else 0,
            extensions=[Extension(days=0, surcharge_bps=0)],
            offer_ids=[],
        ),
        scenarios={
            "downside": Stress(order_receipt_delay_days=15, ar_delay_days=5, cost_overrun_bps=0),
            "severe": Stress(order_receipt_delay_days=45, ar_delay_days=15, cost_overrun_bps=300),
        },
        scan_days=90,
    )


def build_order_coverage_requirement(
    db: Connection, business_id: UUID, order_id: UUID
) -> OrderCoverageRequirementView:
    review, candidate = _resolve_review(db, business_id, order_id)
    requirement = None
    findings = [item for item in review.findings if item.blocking]
    if candidate is not None:
        try:
            engine_input = _to_engine_input(candidate.model_dump(mode="json"))
        except ValidationError:
            code = "UNSUPPORTED_INPUT"
        else:
            requirement = required_coverage(engine_input)
            code = requirement.reason
        if code:
            findings.append(
                ReviewFinding(
                    code=code,
                    field="records_coverage",
                    message="Resolve the order inputs to determine required coverage.",
                    blocking=True,
                    resolution="correct_input",
                )
            )
    elif not findings:
        findings.append(
            ReviewFinding(
                code="NO_REVIEW_CANDIDATE",
                field=None,
                message="This order has no current candidate to review.",
                blocking=True,
                resolution="refresh",
            )
        )
    # Review construction and engine work can overlap with an edit. Never return a
    # requirement for a candidate whose financial inputs changed during the read.
    current = db.execute(
        text("""
            SELECT o.input_version, o.status, b.financial_revision
            FROM mobile.order_draft AS o
            JOIN mobile.business AS b ON b.id = o.business_id
            WHERE o.business_id = :business AND o.id = :order_id
        """),
        {"business": business_id, "order_id": order_id},
    ).one_or_none()
    if current != (review.input_version, review.order.status, review.financial_revision):
        raise ApiError(409, "STALE_REVIEW", "Order or cash inputs changed. Reload the review.")
    return OrderCoverageRequirementView(
        input_version=review.input_version,
        financial_revision=review.financial_revision,
        requirement=requirement,
        findings=findings,
    )


def _scenario_summary(name: str, m, target_level: int, resilience: int) -> ScenarioSummaryView:
    shortfall = max(0, -m.headroom)
    raw_cancellations = getattr(m, "cancellations", None)
    cancellations = (
        [
            CancellationEffectView(
                cancellation_id=ef.cancellation_id,
                source=ef.source,
                target_scope=ef.target_scope,
                applicable=ef.applicable,
                receipts_removed_minor=str(ef.receipts_removed_minor),
                received_minor=str(ef.received_minor),
                refundable_received_minor=str(ef.refundable_received_minor),
                refunded_minor=str(ef.refunded_minor),
                retained_minor=str(ef.retained_minor),
                costs_paid_minor=str(ef.costs_paid_minor),
                costs_committed_minor=str(ef.costs_committed_minor),
                costs_avoided_minor=str(ef.costs_avoided_minor),
                supplier_charges_minor=str(ef.supplier_charges_minor),
                compensation_received_minor=str(ef.compensation_received_minor),
                salvage_proceeds_minor=str(ef.salvage_proceeds_minor),
                cash_effect_minor=str(ef.cash_effect_minor),
                net_order_cash_minor=str(ef.net_order_cash_minor),
                unrecovered_spend_minor=str(ef.unrecovered_spend_minor),
                confirmed_loss_minor=str(ef.confirmed_loss_minor),
                still_unrecovered_minor=str(ef.still_unrecovered_minor),
            )
            for ef in raw_cancellations
        ]
        if raw_cancellations is not None
        else None
    )
    return ScenarioSummaryView(
        scenario=name,
        lowest_balance_minor=str(m.lowest_balance),
        lowest_headroom_minor=str(m.headroom),
        lowest_date=m.lowest_date,
        lowest_balance_date=m.lowest_date,
        first_breach_date=m.first_shortfall_date,
        first_order_caused_breach_date=m.first_violation_date,
        first_reserve_shortfall_date=m.first_shortfall_date,
        shortfall_minor=str(shortfall),
        max_funding_gap_minor=str(m.max_funding_gap),
        absolute_gap_minor=str(m.absolute_gap_vs_reserve),
        shortage_days=m.order_caused_violation_days,
        final_balance_minor=str(m.final_balance),
        hard_feasible=m.feasible,
        meets_target=m.feasible and resilience >= target_level,
        cancellations=cancellations,
    )


def _cash_terms(c: Candidate) -> list[DatedEventView]:
    if c.strategy.kind == "decline":
        return []
    events = [
        DatedEventView(
            event_key=f"{e.scope}:{e.id}",
            scope=e.scope,  # type: ignore[arg-type]
            source_id=e.id,
            kind=e.kind,
            event_date=e.date,
            amount_minor=str(e.amount),
            direction=e.direction,  # type: ignore[arg-type]
            certainty=e.certainty,  # type: ignore[arg-type]
        )
        for e in c.events["base"]
        if e.scope in {"order", "financing"} and e.amount != 0
    ]
    return sorted(events, key=lambda e: e.event_key)


def _option_view(c: Candidate, target_level: int, best_profit: int) -> CounterTermOptionView:
    return CounterTermOptionView(
        option_key=c.strategy.id,
        rank=c.rank,
        kind="decline" if c.strategy.kind == "decline" else "accept",
        deposit_pct=c.strategy.deposit_pct,
        extension_days=c.strategy.ext_days,
        extension_surcharge_bps=c.strategy.ext_surcharge_bps,
        resilience_level=c.resilience,
        net_revenue_minor=str(c.revenue_net),
        concession_minor=str(c.concession),
        surcharge_minor=str(c.surcharge),
        profit_before_financing_minor=str(c.profit_before_financing),
        base_incremental_profit_minor=str(c.net_profit),
        financing_cost_minor=str(c.financing_cost),
        borrowed_minor=str(c.strategy.loan_minor),
        profit_given_up_minor=str(max(0, best_profit - c.net_profit)),
        excluded_cost_keys=list(c.excluded_costs),
        cash_terms=_cash_terms(c),
        hard_feasible=c.hard_feasible,
        meets_target=c.resilience >= target_level,
        scenarios=[
            _scenario_summary(s, c.scenarios[s], target_level, c.resilience) for s in _SCENARIOS
        ],
    )


def _non_verdict_code(decision: str) -> str:
    return {
        "needs_input": "NEEDS_INPUT",
        "unsupported_escalate": "UNSUPPORTED_INPUT",
        "blocked_data_conflict": "BLOCKED_DATA_CONFLICT",
        "analysis_limit": "ANALYSIS_LIMIT",
    }.get(decision, "EVALUATION_FAILED")


def compute_order_evaluation(snapshot_payload: dict) -> ComputedEvaluation:
    """Single compute boundary: evaluates an immutable snapshot using the deterministic engine."""
    try:
        engine_input = _to_engine_input(snapshot_payload)
    except ValidationError as exc:
        raise EvaluationNonVerdictError(
            "unsupported_escalate",
            "UNSUPPORTED_INPUT",
            "The confirmed inputs exceed the supported evaluation limits.",
        ) from exc
    ref_body = engine_input.model_dump(mode="json", exclude_none=True)
    for k in ("sensitivity", "review_issues", "max_work_units"):
        ref_body.pop(k, None)
    reference_input_hash = sha256(
        json.dumps(ref_body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()

    result: Result = analyse(engine_input)
    diag = result.diagnostics if isinstance(result.diagnostics, dict) else {}
    withheld = (
        result.decision == "needs_input" and diag.get("decision_status") == "withheld"
    )
    if result.decision not in _VERDICT_DECISIONS and not withheld:
        escalations = diag.get("escalations", [])
        first_msg = (
            escalations[0].get("message")
            if escalations and isinstance(escalations[0], dict)
            else None
        )
        reason = diag.get("reason")
        raise EvaluationNonVerdictError(
            decision=result.decision,
            code=_non_verdict_code(result.decision),
            message=first_msg
            or reason
            or f"Analysis stopped with non-verdict state: {result.decision}",
        )

    target = _TARGET_LEVEL[engine_input.owner.target_scenario]
    baseline_cand = next((c for c in result.catalogue if c.strategy.kind == "decline"), None)
    as_is_cand = next((c for c in result.catalogue if c.strategy.id == "accept_as_is"), None)
    if baseline_cand is None or as_is_cand is None:
        raise EvaluationNonVerdictError(
            decision="unsupported_escalate",
            code="UNSUPPORTED_INPUT",
            message="Engine result omitted baseline or as-is candidate.",
        )

    ranked = sorted((c for c in result.catalogue if c.rank is not None), key=lambda c: c.rank or 0)
    best_profit = max((c.net_profit for c in ranked), default=0)
    legacy_candidates = [] if withheld else ranked

    baseline_views = [
        _scenario_summary(s, baseline_cand.scenarios[s], target, baseline_cand.resilience)
        for s in _SCENARIOS
    ]
    as_is_view = _option_view(as_is_cand, target, best_profit)
    if withheld:
        as_is_view = as_is_view.model_copy(update={
            "rank": None,
            "resilience_level": None,
            "hard_feasible": False,
            "meets_target": False,
            "scenarios": [
                scenario.model_copy(update={"hard_feasible": False, "meets_target": False})
                for scenario in as_is_view.scenarios
            ],
        })
    counter_terms = [
        _option_view(c, target, best_profit)
        for c in legacy_candidates
        if c.strategy.id != "accept_as_is" and c.strategy.kind != "decline"
    ]

    if withheld:
        risk_level = "review"
    elif as_is_cand.resilience >= target:
        risk_level = "safe"
    elif as_is_cand.scenarios["base"].feasible:
        risk_level = "conditional"
    else:
        risk_level = "unsafe"

    escalations = diag.get("escalations", [])
    reason_codes = [e["code"] for e in escalations if isinstance(e, dict) and "code" in e]
    raw_alerts = diag.get("alerts", {})
    alerts: list[ReviewFinding] = []
    for scope_key in ("baseline", "accept_as_is", "recommended"):
        for item in raw_alerts.get(scope_key, []):
            code = str(item.get("code") or item.get("rule") or "ALERT")
            alerts.append(
                ReviewFinding(
                    code=code,
                    field=scope_key,
                    message=str(item.get("message") or code),
                    blocking=False,
                    resolution="correct_input",
                )
            )

    series_by_option: dict[str, dict[str, list[CashSeriesPointView]]] = {}
    for cand in [as_is_cand, *legacy_candidates]:
        opt_key = cand.strategy.id
        if opt_key in series_by_option:
            continue
        series_by_option[opt_key] = {
            sc: [
                CashSeriesPointView(
                    date=pt.date,
                    baseline_trough_minor=str(pt.baseline_trough),
                    baseline_close_minor=str(pt.baseline_close),
                    candidate_trough_minor=str(pt.candidate_trough),
                    candidate_close_minor=str(pt.candidate_close),
                    reserve_minor=str(pt.reserve),
                    effective_floor_minor=str(pt.effective_floor),
                )
                for pt in cand.series[sc]
            ]
            for sc in _SCENARIOS
        }

    recommended = (
        result.recommended
        if not withheld and result.decision != "decline_or_renegotiate"
        else None
    )
    raw_min_change = (
        diag.get("minimum_change") if result.decision == "decline_or_renegotiate" else None
    )
    minimum_change: MinimumChangeView | None = None
    if isinstance(raw_min_change, dict):
        raw_gap = raw_min_change.get("max_funding_gap_accept_as_is")
        raw_breach = raw_min_change.get("first_violation_date_even_with_100pct_deposit")
        minimum_change = MinimumChangeView(
            min_deposit_pct=raw_min_change.get("min_deposit_pct_with_no_other_lever"),
            max_funding_gap_as_is_minor=str(raw_gap) if raw_gap is not None else None,
            first_breach_with_full_deposit=(
                raw_breach
                if isinstance(raw_breach, date)
                else date.fromisoformat(str(raw_breach))
                if raw_breach is not None
                else None
            ),
        )
    return ComputedEvaluation(
        engine_version=result.calculator_version,
        reference_input_hash=reference_input_hash,
        decision=result.decision,
        risk_level=risk_level,
        target_resilience_level=target,
        reason_codes=reason_codes,
        baseline=baseline_views,
        as_is=as_is_view,
        counter_terms=counter_terms,
        summary=summarize(result),
        recommended_option_key=recommended,
        minimum_change=minimum_change,
        alerts=alerts,
        assumptions=[
            *snapshot_payload.get("assumptions", []),
            *(
                [f"Customer deposits assume {engine_input.strategy_space.deposit_lead_days} days "
                f"from the order date and a discount of "
                f"{engine_input.order.deposit_discount_bps_per_10pct} basis points "
                "per 10% deposited."] if engine_input.order.payment_plan is None else []
            ),
            "Supplier payment dates are fixed. Financing is excluded.",
            *(
                f"{name.capitalize()} assumes {stress.order_receipt_delay_days} extra days for "
                f"customer receipts, {stress.ar_delay_days} extra days for baseline receivables "
                f"and a cost increase of {stress.cost_overrun_bps} basis points."
                for name, stress in engine_input.scenarios.items()
            ),
            f"Recommendations target the {engine_input.owner.target_scenario} scenario.",
        ],
        series_by_option=series_by_option,
    )


EVALUATION_LEASE_SECONDS = 30
MAX_EVALUATION_ATTEMPTS = 3

OPERATION_COLUMNS = """
    id, order_id, snapshot_id, status, evaluation_id,
    error_code, error_message, created_at, completed_at,
    attempt_count, max_attempts, lease_expires_at, claim_token
"""


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _operation_view(row: RowMapping) -> OperationView:
    return OperationView(
        operation_id=row["id"],
        order_id=row["order_id"],
        snapshot_id=row["snapshot_id"],
        status=row["status"],
        evaluation_id=row["evaluation_id"],
        error_code=row["error_code"],
        error_message=row["error_message"],
        created_at=_as_utc(row["created_at"]) or row["created_at"],
        completed_at=_as_utc(row["completed_at"]),
        attempt_count=row.get("attempt_count", 0),
        max_attempts=row.get("max_attempts", MAX_EVALUATION_ATTEMPTS),
        lease_expires_at=_as_utc(row.get("lease_expires_at")),
    )


def _fail_operation(
    db: Connection,
    business_id: UUID,
    op_id: UUID,
    code: str,
    message: str,
    now: datetime,
) -> OperationView:
    row = (
        db.execute(
            text(f"""
            UPDATE mobile.evaluation_operation
            SET status = 'failed',
                error_code = :code,
                error_message = :msg,
                completed_at = :now,
                claim_token = NULL,
                lease_expires_at = NULL
            WHERE business_id = :business AND id = :op_id
            RETURNING {OPERATION_COLUMNS}
        """),
            {"business": business_id, "op_id": op_id, "code": code, "msg": message, "now": now},
        )
        .mappings()
        .one()
    )
    return _operation_view(row)


def _find_operation(db: Connection, business_id: UUID, actor: UUID, key: UUID) -> RowMapping | None:
    return (
        db.execute(
            text(f"""
            SELECT {OPERATION_COLUMNS}, request_digest
            FROM mobile.evaluation_operation
            WHERE business_id = :business AND actor_id = :actor AND command_key = :key
            FOR UPDATE
        """),
            {"business": business_id, "actor": actor, "key": key},
        )
        .mappings()
        .one_or_none()
    )


def _claim_existing_operation(
    db: Connection,
    business_id: UUID,
    existing: RowMapping,
    now: datetime,
    lease_seconds: int,
) -> tuple[UUID | None, OperationView | None]:
    """Claim an unclaimed or lease-expired operation, or return its current/exhausted view."""
    if existing["status"] in {"succeeded", "failed"}:
        return None, _operation_view(existing)

    lease_expires_at = _as_utc(existing.get("lease_expires_at"))
    if (
        existing["status"] == "running"
        and lease_expires_at is not None
        and lease_expires_at > now
    ):
        return None, _operation_view(existing)

    attempt_count = existing.get("attempt_count", 0)
    max_attempts = existing.get("max_attempts", MAX_EVALUATION_ATTEMPTS)
    if attempt_count >= max_attempts:
        return None, _fail_operation(
            db,
            business_id,
            existing["id"],
            "EVALUATION_RETRIES_EXHAUSTED",
            "Evaluation exceeded maximum retry attempts.",
            now,
        )

    claim_token = uuid4()
    claimed = (
        db.execute(
            text(f"""
            UPDATE mobile.evaluation_operation
            SET status = 'running',
                claim_token = :claim_token,
                lease_expires_at = :lease_expires_at,
                attempt_count = attempt_count + 1
            WHERE business_id = :business AND id = :op_id
            RETURNING {OPERATION_COLUMNS}
        """),
            {
                "business": business_id,
                "op_id": existing["id"],
                "claim_token": claim_token,
                "lease_expires_at": now + timedelta(seconds=lease_seconds),
            },
        )
        .mappings()
        .one()
    )
    return claim_token, _operation_view(claimed)


def _run_and_finalize_operation(
    engine: Engine,
    business_id: UUID,
    actor: UUID,
    op_id: UUID,
    order_id: UUID,
    snapshot_id: UUID,
    claim_token: UUID,
    snap_payload: dict,
    snap_hash: bytes,
    snap_input_version: int,
    snap_fin_rev: int,
    expected_version: int | None = None,
) -> OperationView:
    computed: ComputedEvaluation | None = None
    failure: tuple[str, str] | None = None
    try:
        computed = compute_order_evaluation(snap_payload)
    except EvaluationNonVerdictError as exc:
        failure = (exc.code, exc.message)
    except Exception:
        failure = ("EVALUATION_FAILED", "Financial evaluation failed unexpectedly.")

    with engine.begin() as db:
        set_scope(db, "user_id", actor)
        set_scope(db, "business_id", business_id)
        cur_fin_rev = db.execute(
            text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
            {"business": business_id},
        ).scalar_one_or_none()
        if cur_fin_rev is None:
            raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot evaluate orders.")

        current = (
            db.execute(
                text(f"""
                SELECT {OPERATION_COLUMNS}
                FROM mobile.evaluation_operation
                WHERE business_id = :business AND id = :op_id
                FOR UPDATE
            """),
                {"business": business_id, "op_id": op_id},
            )
            .mappings()
            .one_or_none()
        )
        if current is None:
            raise ApiError(404, "OPERATION_NOT_FOUND", "Evaluation operation not found.")
        if current["status"] != "running" or current.get("claim_token") != claim_token:
            # Claim was lost to another worker or already finalized.
            return _operation_view(current)

        cur_order = (
            db.execute(
                text("""
                SELECT version, status, confirmed_snapshot_id, input_version
                FROM mobile.order_draft
                WHERE business_id = :business AND id = :order_id FOR UPDATE
            """),
                {"business": business_id, "order_id": order_id},
            )
            .mappings()
            .one()
        )
        superseded = (
            cur_order["status"] != "confirmed"
            or cur_order["confirmed_snapshot_id"] != snapshot_id
            or (expected_version is not None and cur_order["version"] != expected_version)
            or cur_order["input_version"] != snap_input_version
            or cur_fin_rev != snap_fin_rev
            or not snapshot_forecast_is_current(snap_payload)
        )
        now = datetime.now(UTC)
        if superseded:
            return _fail_operation(
                db,
                business_id,
                op_id,
                "STALE_INPUT_VERSION",
                "Inputs changed while evaluation was running.",
                now,
            )

        if failure is not None or computed is None:
            err_code, err_msg = failure if failure is not None else (
                "EVALUATION_FAILED",
                "Evaluation failed.",
            )
            return _fail_operation(db, business_id, op_id, err_code, err_msg, now)

        eval_id = uuid4()
        eval_payload = {
            "target_resilience_level": computed.target_resilience_level,
            "reason_codes": computed.reason_codes,
            "summary": computed.summary.model_dump(mode="json") if computed.summary else None,
            "baseline": [b.model_dump(mode="json") for b in computed.baseline],
            "as_is": computed.as_is.model_dump(mode="json"),
            "counter_terms": [c.model_dump(mode="json") for c in computed.counter_terms],
            "minimum_change": (
                computed.minimum_change.model_dump(mode="json")
                if computed.minimum_change is not None
                else None
            ),
            "assumptions": computed.assumptions,
            "alerts": [a.model_dump(mode="json") for a in computed.alerts],
        }
        series_json = {
            opt_key: {
                sc: [pt.model_dump(mode="json") for pt in pts]
                for sc, pts in by_sc.items()
            }
            for opt_key, by_sc in computed.series_by_option.items()
        }
        db.execute(
            text("""
            INSERT INTO mobile.evaluation (
                id, business_id, order_id, snapshot_id, snapshot_hash, input_version,
                financial_revision, engine_version, reference_input_hash, currency,
                decision, risk_level, recommended_option_key, payload, series,
                evaluated_by, evaluated_at
            ) VALUES (
                :id, :business, :order_id, :snapshot_id, :snapshot_hash, :input_version,
                :financial_revision, :engine_version, :ref_hash, 'BDT',
                :decision, :risk_level, :recommended, CAST(:payload AS jsonb),
                CAST(:series AS jsonb), :actor, :now
            )
        """),
            {
                "id": eval_id,
                "business": business_id,
                "order_id": order_id,
                "snapshot_id": snapshot_id,
                "snapshot_hash": snap_hash,
                "input_version": snap_input_version,
                "financial_revision": snap_fin_rev,
                "engine_version": computed.engine_version,
                "ref_hash": bytes.fromhex(computed.reference_input_hash),
                "decision": computed.decision,
                "risk_level": computed.risk_level,
                "recommended": computed.recommended_option_key,
                "payload": json.dumps(eval_payload),
                "series": json.dumps(series_json),
                "actor": actor,
                "now": now,
            },
        )
        db.execute(
            text("""
            UPDATE mobile.order_draft
            SET live_evaluation_id = :eval_id
            WHERE business_id = :business AND id = :order_id
        """),
            {"eval_id": eval_id, "business": business_id, "order_id": order_id},
        )
        db.execute(
            text("""
            INSERT INTO mobile.audit_log (id, business_id, actor_id, action, order_id, payload)
            VALUES (:id, :business, :actor, 'order_evaluated', :order_id, CAST(:payload AS jsonb))
        """),
            {
                "id": uuid4(),
                "business": business_id,
                "actor": actor,
                "order_id": order_id,
                "payload": json.dumps(
                    {
                        "evaluation_id": str(eval_id),
                        "snapshot_id": str(snapshot_id),
                        "decision": computed.decision,
                        "risk_level": computed.risk_level,
                        "engine_version": computed.engine_version,
                    }
                ),
            },
        )
        row = (
            db.execute(
                text(f"""
                UPDATE mobile.evaluation_operation
                SET status = 'succeeded',
                    evaluation_id = :eval_id,
                    completed_at = :now,
                    claim_token = NULL,
                    lease_expires_at = NULL
                WHERE business_id = :business AND id = :op_id
                RETURNING {OPERATION_COLUMNS}
            """),
                {"business": business_id, "op_id": op_id, "eval_id": eval_id, "now": now},
            )
            .mappings()
            .one()
        )
        return _operation_view(row)


def start_and_run_evaluation(
    engine: Engine,
    business_id: UUID,
    actor: UUID,
    key: UUID,
    order_id: UUID,
    body: EvaluateOrderRequest,
    *,
    lease_seconds: int = EVALUATION_LEASE_SECONDS,
) -> OperationView:
    request_digest = sha256(canonical_bytes(body)).digest()
    op_id = uuid4()
    claim_token = uuid4()
    with engine.begin() as db:
        set_scope(db, "user_id", actor)
        set_scope(db, "business_id", business_id)
        fin_rev = db.execute(
            text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
            {"business": business_id},
        ).scalar_one_or_none()
        if fin_rev is None:
            raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot evaluate orders.")

        now = datetime.now(UTC)
        existing = _find_operation(db, business_id, actor, key)
        if existing is not None:
            if (
                existing["order_id"] != order_id
                or bytes(existing["request_digest"]) != request_digest
            ):
                raise ApiError(
                    409, "IDEMPOTENCY_CONFLICT", "This key already evaluated different inputs."
                )
            claimed_token, existing_view = _claim_existing_operation(
                db, business_id, existing, now, lease_seconds
            )
            if claimed_token is None:
                assert existing_view is not None
                return existing_view
            op_id = existing["id"]
            claim_token = claimed_token
        else:
            order_row = (
                db.execute(
                    text("""
                    SELECT version, input_version, status, confirmed_snapshot_id
                    FROM mobile.order_draft
                    WHERE business_id = :business AND id = :order_id FOR UPDATE
                """),
                    {"business": business_id, "order_id": order_id},
                )
                .mappings()
                .one_or_none()
            )
            if order_row is None:
                raise ApiError(404, "ORDER_NOT_FOUND", "Order not found.")
            if order_row["status"] != "confirmed" or order_row["confirmed_snapshot_id"] is None:
                raise ApiError(
                    409, "ORDER_NOT_CONFIRMED", "Confirm order inputs before evaluation."
                )
            if (
                order_row["confirmed_snapshot_id"] != body.snapshot_id
                or order_row["version"] != body.expected_version
                or order_row["input_version"] != body.expected_input_version
                or fin_rev != body.expected_financial_revision
            ):
                raise ApiError(
                    409, "STALE_INPUT_VERSION", "Inputs changed. Refresh review and confirm again."
                )

        snap_row = (
            db.execute(
                text("""
                SELECT snapshot_hash, input_version, financial_revision, payload
                FROM mobile.input_snapshot
                WHERE business_id = :business AND order_id = :order_id AND id = :snapshot_id
            """),
                {"business": business_id, "order_id": order_id, "snapshot_id": body.snapshot_id},
            )
            .mappings()
            .one()
        )
        snap_payload = snap_row["payload"]
        snap_hash = bytes(snap_row["snapshot_hash"])
        snap_input_version = snap_row["input_version"]
        snap_fin_rev = snap_row["financial_revision"]
        if existing is None:
            if not snapshot_forecast_is_current(snap_payload):
                raise ApiError(
                    409, "STALE_INPUT_VERSION", "Cash forecast changed. Review and confirm again."
                )
            db.execute(
                text("""
                INSERT INTO mobile.evaluation_operation (
                    id, business_id, order_id, snapshot_id, actor_id, command_key, request_digest,
                    status, claim_token, lease_expires_at, attempt_count, max_attempts
                ) VALUES (
                    :id, :business, :order_id, :snapshot_id, :actor, :key, :digest,
                    'running', :claim_token, :lease_expires_at, :attempt_count, :max_attempts
                )
            """),
                {
                    "id": op_id,
                    "business": business_id,
                    "order_id": order_id,
                    "snapshot_id": body.snapshot_id,
                    "actor": actor,
                    "key": key,
                    "digest": request_digest,
                    "claim_token": claim_token,
                    "lease_expires_at": now + timedelta(seconds=lease_seconds),
                    "attempt_count": 1,
                    "max_attempts": MAX_EVALUATION_ATTEMPTS,
                },
            )

    return _run_and_finalize_operation(
        engine,
        business_id,
        actor,
        op_id,
        order_id,
        body.snapshot_id,
        claim_token,
        snap_payload,
        snap_hash,
        snap_input_version,
        snap_fin_rev,
        expected_version=body.expected_version,
    )


def resume_evaluation_operation(
    engine: Engine,
    business_id: UUID,
    actor: UUID,
    operation_id: UUID,
    *,
    lease_seconds: int = EVALUATION_LEASE_SECONDS,
) -> OperationView:
    """Resume an interrupted evaluation operation against its confirmed snapshot."""
    with engine.begin() as db:
        set_scope(db, "user_id", actor)
        set_scope(db, "business_id", business_id)
        fin_rev = db.execute(
            text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
            {"business": business_id},
        ).scalar_one_or_none()
        if fin_rev is None:
            raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot evaluate orders.")

        existing = (
            db.execute(
                text(f"""
                SELECT {OPERATION_COLUMNS}
                FROM mobile.evaluation_operation
                WHERE business_id = :business AND id = :op_id
                FOR UPDATE
            """),
                {"business": business_id, "op_id": operation_id},
            )
            .mappings()
            .one_or_none()
        )
        if existing is None:
            raise ApiError(404, "OPERATION_NOT_FOUND", "Evaluation operation not found.")

        now = datetime.now(UTC)
        claim_token, current_view = _claim_existing_operation(
            db, business_id, existing, now, lease_seconds
        )
        if claim_token is None:
            assert current_view is not None
            return current_view

        order_id = existing["order_id"]
        snapshot_id = existing["snapshot_id"]
        snap_row = (
            db.execute(
                text("""
                SELECT snapshot_hash, input_version, financial_revision, payload
                FROM mobile.input_snapshot
                WHERE business_id = :business AND order_id = :order_id AND id = :snapshot_id
            """),
                {"business": business_id, "order_id": order_id, "snapshot_id": snapshot_id},
            )
            .mappings()
            .one()
        )

    return _run_and_finalize_operation(
        engine,
        business_id,
        actor,
        operation_id,
        order_id,
        snapshot_id,
        claim_token,
        snap_row["payload"],
        bytes(snap_row["snapshot_hash"]),
        snap_row["input_version"],
        snap_row["financial_revision"],
    )


def list_order_operations(
    db: Connection, business_id: UUID, order_id: UUID
) -> list[OperationView]:
    exists = db.execute(
        text("SELECT 1 FROM mobile.order_draft WHERE business_id = :business AND id = :order_id"),
        {"business": business_id, "order_id": order_id},
    ).scalar_one_or_none()
    if exists is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order not found.")
    rows = (
        db.execute(
            text(f"""
            SELECT {OPERATION_COLUMNS}
            FROM mobile.evaluation_operation
            WHERE business_id = :business AND order_id = :order_id
            ORDER BY created_at DESC, id DESC
        """),
            {"business": business_id, "order_id": order_id},
        )
        .mappings()
        .all()
    )
    return [_operation_view(row) for row in rows]


def get_operation(db: Connection, business_id: UUID, operation_id: UUID) -> OperationView:
    row = (
        db.execute(
            text(f"""
            SELECT {OPERATION_COLUMNS}
            FROM mobile.evaluation_operation
            WHERE business_id = :business AND id = :op_id
        """),
            {"business": business_id, "op_id": operation_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "OPERATION_NOT_FOUND", "Evaluation operation not found.")
    return _operation_view(row)


def get_evaluation(db: Connection, business_id: UUID, evaluation_id: UUID) -> EvaluationView:
    row = (
        db.execute(
            text("""
            SELECT e.id, e.business_id, e.order_id, e.snapshot_id, e.snapshot_hash,
                   e.input_version, e.financial_revision, e.engine_version,
                   e.reference_input_hash, e.currency, e.evaluated_at,
                   e.decision, e.risk_level, e.recommended_option_key, e.payload,
                   o.live_evaluation_id, o.confirmed_snapshot_id,
                   o.input_version AS current_input_version,
                   b.financial_revision AS current_financial_revision, s.payload AS snapshot_payload
            FROM mobile.evaluation AS e
            JOIN mobile.order_draft AS o
              ON o.business_id = e.business_id AND o.id = e.order_id
            JOIN mobile.input_snapshot AS s
              ON (s.business_id, s.order_id, s.id) = (e.business_id, e.order_id, e.snapshot_id)
            JOIN mobile.business AS b
              ON b.id = e.business_id
            WHERE e.business_id = :business AND e.id = :eval_id
        """),
            {"business": business_id, "eval_id": evaluation_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "EVALUATION_NOT_FOUND", "Evaluation not found.")
    payload = row["payload"]
    is_stale = (
        row["live_evaluation_id"] != row["id"]
        or row["confirmed_snapshot_id"] != row["snapshot_id"]
        or row["current_input_version"] != row["input_version"]
        or row["current_financial_revision"] != row["financial_revision"]
        or not snapshot_forecast_is_current(row["snapshot_payload"])
    )
    return EvaluationView(
        id=row["id"],
        business_id=row["business_id"],
        order_id=row["order_id"],
        snapshot_id=row["snapshot_id"],
        snapshot_hash=bytes(row["snapshot_hash"]).hex(),
        input_version=row["input_version"],
        financial_revision=row["financial_revision"],
        engine_version=row["engine_version"],
        reference_input_hash=bytes(row["reference_input_hash"]).hex(),
        currency=row["currency"],
        evaluated_at=row["evaluated_at"],
        decision=row["decision"],
        summary=payload.get("summary"),
        risk_level=row["risk_level"],
        target_resilience_level=payload.get("target_resilience_level", 2),
        reason_codes=payload["reason_codes"],
        baseline=[ScenarioSummaryView.model_validate(b) for b in payload["baseline"]],
        as_is=CounterTermOptionView.model_validate(payload["as_is"]),
        counter_terms=[CounterTermOptionView.model_validate(c) for c in payload["counter_terms"]],
        recommended_option_key=row["recommended_option_key"],
        minimum_change=(
            MinimumChangeView.model_validate(payload["minimum_change"])
            if payload.get("minimum_change") is not None
            else None
        ),
        assumptions=payload["assumptions"],
        alerts=[ReviewFinding.model_validate(a) for a in payload["alerts"]],
        is_stale=is_stale,
    )


def get_evaluation_series(
    db: Connection,
    business_id: UUID,
    evaluation_id: UUID,
    option_key: str,
    scenario: str,
) -> CashSeriesView:
    row = (
        db.execute(
            text("""
            SELECT id, currency, series
            FROM mobile.evaluation
            WHERE business_id = :business AND id = :eval_id
        """),
            {"business": business_id, "eval_id": evaluation_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "EVALUATION_NOT_FOUND", "Evaluation not found.")
    series_map = row["series"]
    if option_key not in series_map or scenario not in series_map[option_key]:
        raise ApiError(404, "SERIES_NOT_FOUND", "Cash series not found for the requested option.")
    return CashSeriesView(
        evaluation_id=row["id"],
        option_key=option_key,
        scenario=scenario,
        currency=row["currency"],
        points=[CashSeriesPointView.model_validate(p) for p in series_map[option_key][scenario]],
    )
