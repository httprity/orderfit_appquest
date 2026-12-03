import json
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import Connection, RowMapping, text

from orderfit_mobile.contracts.cash_settings import RecordsCoverageView
from orderfit_mobile.contracts.orders import (
    CalendarDate,
    ConfirmedSnapshotView,
    ConfirmOrderInputs,
    CreateOrder,
    ObligationView,
    OpeningBalanceReconciliationView,
    OpeningCashView,
    OrderPage,
    OrderReviewView,
    OrderView,
    ReopenOrder,
    ReservePolicyView,
    ReviewFinding,
    SupplierCost,
    UpdateOrder,
)
from orderfit_mobile.contracts.settlements import CashPostingView
from orderfit_mobile.engine.models import (
    MAX_BUSINESS_DATE,
    MAX_PAYMENT_DAYS,
    MIN_BUSINESS_DATE,
    BusinessPolicy,
    Cancellation,
    CancellationFlow,
    Dishonour,
    EventInput,
    EventStatus,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.cancellations import (
    allocate_flow_settled,
)
from orderfit_mobile.services.cheque_projection import project_cheque_cash
from orderfit_mobile.services.cheques import list_cheques
from orderfit_mobile.services.obligation_forecast import (
    LATEST_OBLIGATION_DATE,
    cash_reference_date,
    obligation_forecast,
    review_forecast_reference,
    snapshot_forecast_is_current,
)
from orderfit_mobile.services.opening_reconciliation import (
    opening_adjustment,
    read_opening_reconciliation,
)

ORDER_COLUMNS = """
    id, business_id, public_ref, customer_id, order_date, delivery_date,
    payment_days, order_value_minor, cost_date, cost_minor, request_digest,
    version, input_version, status, confirmed_snapshot_id, live_evaluation_id, explicit_terms
"""
PAGE_SIZE = 25


def canonical_bytes(value: BaseModel) -> bytes:
    """Canonical JSON: sorted object keys, compact separators, UTF-8, explicit nulls, no floats."""
    payload = value.model_dump(mode="json", exclude_none=False)
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def order_view(row: RowMapping) -> OrderView:
    explicit = row.get("explicit_terms")
    return OrderView(
        id=row["id"],
        business_id=row["business_id"],
        public_ref=row["public_ref"],
        customer_id=row["customer_id"],
        order_date=row["order_date"],
        delivery_date=row["delivery_date"],
        payment_days=None if explicit else row["payment_days"],
        assessment_status=row.get("assessment_status"),
        **(explicit or {}),
        order_value_minor=str(row["order_value_minor"]),
        supplier_cost=SupplierCost(event_date=row["cost_date"], amount_minor=str(row["cost_minor"]))
        if row["cost_date"] is not None
        else None,
        status=row["status"],
        version=row["version"],
        input_version=row["input_version"],
        confirmed_snapshot_id=row["confirmed_snapshot_id"],
        live_evaluation_id=row["live_evaluation_id"],
    )


def _explicit_terms_json(body: CreateOrder) -> str | None:
    if body.payment_terms is None:
        return None
    return json.dumps(body.model_dump(mode="json", include={"payment_terms", "costs"}))


def create_order(
    db: Connection, business_id: UUID, actor: UUID, key: UUID, body: CreateOrder
) -> OrderView:
    request_digest = sha256(body.model_dump_json().encode("utf-8")).digest()
    params = {
        "id": uuid4(),
        "business": business_id,
        "actor": actor,
        "key": key,
        "digest": request_digest,
        "customer": body.customer_id,
        "reference": body.public_ref,
        "order_date": body.order_date,
        "delivery_date": body.delivery_date,
        "payment_days": body.payment_days or 0,
        "explicit": _explicit_terms_json(body),
        "amount": int(body.order_value_minor),
        "cost_date": body.supplier_cost.event_date if body.supplier_cost else None,
        "cost": int(body.supplier_cost.amount_minor) if body.supplier_cost else None,
    }
    row = (
        db.execute(
            text(f"""
        INSERT INTO mobile.order_draft (
            id, business_id, created_by, command_key, request_digest, customer_id, public_ref,
            order_date, delivery_date, payment_days, order_value_minor, cost_date, cost_minor,
            explicit_terms
        ) SELECT
            :id, :business, :actor, :key, :digest, :customer, :reference,
            :order_date, :delivery_date, :payment_days, :amount, :cost_date, :cost,
            CAST(:explicit AS jsonb)
        FROM mobile.customer WHERE business_id = :business AND id = :customer
        ON CONFLICT (business_id, created_by, command_key) DO NOTHING
        RETURNING {ORDER_COLUMNS}
    """),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        row = (
            db.execute(
                text(f"""
            SELECT {ORDER_COLUMNS} FROM mobile.order_draft
            WHERE business_id = :business AND created_by = :actor AND command_key = :key
        """),
                {"business": business_id, "actor": actor, "key": key},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise ApiError(404, "CUSTOMER_NOT_FOUND", "Customer is unavailable in this business.")
        if row["request_digest"] != request_digest:
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This key already saved a different draft.")
    return order_view(row)


def get_order(db: Connection, business_id: UUID, order_id: UUID) -> OrderView:
    row = (
        db.execute(
            text(f"""
        SELECT {ORDER_COLUMNS} FROM mobile.order_draft
        WHERE business_id = :business AND id = :id
    """),
            {"business": business_id, "id": order_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order is unavailable in this business.")
    return order_view(row)


def list_orders(db: Connection, business_id: UUID, cursor: UUID | None) -> OrderPage:
    anchor = get_order(db, business_id, cursor) if cursor is not None else None
    boundary = "AND (order_date, id) < (:order_date, :cursor)" if anchor else ""
    params = {"business": business_id, "limit": PAGE_SIZE + 1, "today": cash_reference_date()}
    if anchor:
        params.update(order_date=anchor.order_date, cursor=anchor.id)
    rows = (
        db.execute(
            text(f"""
        SELECT {ORDER_COLUMNS}, (
            SELECT e.payload->'summary'->>'status'
            FROM mobile.evaluation e
            JOIN mobile.business b ON b.id = e.business_id
            JOIN mobile.input_snapshot s ON s.id = e.snapshot_id AND s.business_id = e.business_id
            WHERE e.id = o.live_evaluation_id AND e.business_id = o.business_id
              AND e.input_version = o.input_version AND e.financial_revision = b.financial_revision
              AND s.payload->>'forecast_reference_date' = GREATEST(o.order_date, :today)::text
        ) AS assessment_status
        FROM mobile.order_draft o
        WHERE business_id = :business {boundary}
        ORDER BY order_date DESC, id DESC LIMIT :limit
    """),
            params,
        )
        .mappings()
        .all()
    )
    items = [order_view(row) for row in rows[:PAGE_SIZE]]
    return OrderPage(items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None)


class _SnapshotCandidate(BaseModel):
    order_id: UUID
    business_id: UUID
    order_version: int
    input_version: int
    financial_revision: int
    order: OrderView
    forecast_reference_date: CalendarDate
    opening_cash: OpeningCashView
    opening_balance_reconciliation: OpeningBalanceReconciliationView | None = None
    reserve_policy: ReservePolicyView
    policy: BusinessPolicy | None = Field(default=None, exclude_if=lambda value: value is None)
    records_coverage: RecordsCoverageView
    obligations: list[ObligationView]
    cash_postings: list[CashPostingView] = []
    cheque_events: list[EventInput] = []
    known_dishonours: list[Dishonour] = []
    known_cancellations: list[Cancellation] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )
    assumptions: list[str]


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _confirmed_snapshot_view(row: RowMapping) -> ConfirmedSnapshotView:
    return ConfirmedSnapshotView(
        snapshot_id=row["id"],
        order_id=row["order_id"],
        snapshot_hash=row["snapshot_hash"].hex(),
        order_version=row["order_version"],
        input_version=row["input_version"],
        financial_revision=row["financial_revision"],
        confirmed_by=row["confirmed_by"],
        confirmed_at=_as_utc(row["confirmed_at"]),
        forecast_reference_date=row["payload"].get("forecast_reference_date"),
    )


def _resolve_review(
    db: Connection, business_id: UUID, order_id: UUID
) -> tuple[OrderReviewView, _SnapshotCandidate | None]:
    order = get_order(db, business_id, order_id)
    reference = review_forecast_reference(order.order_date)
    biz = (
        db.execute(
            text("""
            SELECT financial_revision, currency, opening_cash_minor,
                   opening_cash_date, opening_cash_source, records_complete_through,
                   records_coverage_recorded_by, records_coverage_recorded_at,
                   max_advance_bps, reserve_buffer_minor
            FROM mobile.business WHERE id = :business
        """),
            {"business": business_id},
        )
        .mappings()
        .one()
    )
    policy_rows = (
        db.execute(
            text("""
            SELECT id, revision, min_reserve_minor, effective_date, source
            FROM mobile.reserve_policy
            WHERE business_id = :business AND is_active = true
            ORDER BY effective_date DESC, revision DESC, id DESC
            LIMIT 2
        """),
            {"business": business_id},
        )
        .mappings()
        .all()
    )
    policy_row = policy_rows[0] if len(policy_rows) == 1 else None
    obligation_rows = (
        db.execute(
            text(f"""
            SELECT o.id, o.revision, o.direction, o.amount_minor, o.event_date,
                   o.description, o.source, o.recorded_by, o.accepted_order_id,
                   dates.expected_date, dates.created_at AS date_revised_at,
                   COALESCE((
                       SELECT SUM(s.delta_minor)
                       FROM mobile.settlement AS s
                       WHERE s.business_id = o.business_id AND s.obligation_id = o.id
                   ), 0) AS settled_minor
            FROM mobile.obligation AS o
            {LATEST_OBLIGATION_DATE}
            WHERE o.business_id = :business AND o.voided_at IS NULL
              AND NOT EXISTS (
                SELECT FROM mobile.obligation AS successor
                WHERE successor.business_id = o.business_id
                  AND successor.corrects_obligation_id = o.id
              )
            ORDER BY o.event_date ASC, o.id ASC
        """),
            {"business": business_id},
        )
        .mappings()
        .all()
    )

    opening_cash_source = biz["opening_cash_source"] or ""
    has_opening_cash = (
        biz["opening_cash_minor"] is not None and biz["opening_cash_date"] is not None
    )
    opening_cash = (
        OpeningCashView(
            amount_minor=str(biz["opening_cash_minor"]),
            as_of_date=biz["opening_cash_date"],
            currency=biz["currency"],
            source=opening_cash_source,
        )
        if has_opening_cash and opening_cash_source.strip()
        else None
    )
    reserve_policy = (
        ReservePolicyView(
            id=policy_row["id"],
            revision=policy_row["revision"],
            min_reserve_minor=str(policy_row["min_reserve_minor"]),
            effective_date=policy_row["effective_date"],
            currency=biz["currency"],
            source=policy_row["source"],
        )
        if policy_row is not None
        else None
    )
    forecasts = {
        r["id"]: obligation_forecast(
            reference, r["event_date"], r["expected_date"], r["direction"]
        )
        for r in obligation_rows
    }
    balances = {r["id"]: int(r["amount_minor"]) - int(r["settled_minor"]) for r in obligation_rows}
    outstanding = {
        r["id"]: (balances[r["id"]], forecasts[r["id"]][0])
        for r in obligation_rows
    }
    revised_at = {
        r["id"]: r["date_revised_at"]
        for r in obligation_rows if forecasts[r["id"]][1] == "revised"
    }
    cash_postings: list[CashPostingView] = []
    if opening_cash is not None:
        posting_rows = (
            db.execute(
                text("""
                SELECT id, business_id, kind, direction, amount_minor, effective_date,
                       reference, note, corrects_posting_id, correction_reason,
                       created_by, created_at
                FROM mobile.cash_posting
                WHERE business_id = :business AND effective_date >= :as_of
                ORDER BY effective_date ASC, created_at ASC, id ASC
            """),
                {"business": business_id, "as_of": opening_cash.as_of_date},
            )
            .mappings()
            .all()
        )
        cash_postings = [
            CashPostingView(
                id=r["id"],
                business_id=r["business_id"],
                kind=r["kind"],
                direction=r["direction"],
                amount_minor=str(r["amount_minor"]),
                effective_date=r["effective_date"],
                reference=r["reference"],
                note=r["note"],
                corrects_posting_id=r["corrects_posting_id"],
                correction_reason=r["correction_reason"],
                created_by=r["created_by"],
                created_at=r["created_at"],
            )
            for r in posting_rows
        ]

    cheque_events: list[EventInput] = []
    known_dishonours: list[Dishonour] = []
    findings: list[ReviewFinding] = []
    today = cash_reference_date()
    if any(p.effective_date > today for p in cash_postings):
        findings.append(
            ReviewFinding(
                code="FUTURE_ACTUAL_CASH_POSTING",
                field="cash_postings",
                message=(
                    f"Historical actual cash postings exist after Bangladesh business today "
                    f"({today.isoformat()}); review them before confirming."
                ),
                blocking=False,
                resolution="acknowledge_coverage",
            )
        )
    cancel_rows = (
        db.execute(
            text("""
            SELECT DISTINCT ON (order_id)
                   id, order_id, cancellation_date, advance_outcome,
                   unrecovered_spend, written_off_amount_minor
            FROM mobile.order_cancellation
            WHERE business_id = :business
            ORDER BY order_id, revision DESC
        """),
            {"business": business_id},
        )
        .mappings()
        .all()
    )
    status_rows = (
        db.execute(
            text("""
            SELECT cs.cancellation_id, cs.obligation_id, cs.status
            FROM mobile.order_cancellation_status AS cs
            WHERE cs.business_id = :business
              AND cs.cancellation_id = ANY(:ids)
            ORDER BY cs.obligation_id ASC
        """),
            {"business": business_id, "ids": [r["id"] for r in cancel_rows]},
        )
        .mappings()
        .all()
        if cancel_rows
        else []
    )
    cancelled_obligation_ids = {
        sr["obligation_id"] for sr in status_rows if sr["status"] == "unpaid"
    }

    if opening_cash is not None:
        try:
            cheque_events, known_dishonours, consumed, outstanding = project_cheque_cash(
                list_cheques(db, business_id),
                outstanding,
                cash_postings,
                opening_cash.as_of_date,
                revised_at=revised_at,
                cancelled_obligation_ids=cancelled_obligation_ids,
            )
        except ValidationError:
            findings.append(ReviewFinding(
                code="UNSUPPORTED_CHEQUE_EVIDENCE", field="obligations", blocking=True,
                message="Review cheque amounts and dates before confirming these inputs.",
                resolution="correct_input",
            ))
        else:
            cash_postings = [p for p in cash_postings if p.id not in consumed]
    obligations = []
    for r in obligation_rows:
        balance = balances[r["id"]]
        forecast_date, forecast_status = forecasts[r["id"]]
        if balance > 0:
            obligations.append(
                ObligationView(
                    id=r["id"],
                    revision=r["revision"],
                    direction=r["direction"],
                    amount_minor=str(balance),
                    event_date=r["event_date"],
                    forecast_date=forecast_date,
                    forecast_amount_minor=str(outstanding[r["id"]][0]) if forecast_date else "0",
                    forecast_status=forecast_status,
                    expected_date=r["expected_date"],
                    description=r["description"],
                    source=r["source"],
                    certainty=(
                        "expected"
                        if r["recorded_by"]
                        or (r["accepted_order_id"] is not None and r["direction"] == "in")
                        else "confirmed"
                    ),
                )
            )

    known_cancellations: list[Cancellation] = []
    if cancel_rows:
        forecastable_ids = {
            ob.id
            for ob in obligations
            if ob.forecast_date is not None and ob.forecast_amount_minor not in (None, "0")
        }
        statuses_by_cancel: dict[UUID, list[RowMapping]] = {}
        for sr in status_rows:
            statuses_by_cancel.setdefault(sr["cancellation_id"], []).append(sr)

        flow_rows = (
            db.execute(
                text("""
                SELECT f.id, f.cancellation_id, c.order_id, c.revision, f.kind, f.amount_minor,
                       f.effective_date, f.certainty
                FROM mobile.order_cancellation_flow AS f
                JOIN mobile.order_cancellation AS c
                  ON c.business_id = f.business_id AND c.id = f.cancellation_id
                WHERE f.business_id = :business
                  AND f.cancellation_id = ANY(:ids)
                ORDER BY f.effective_date ASC, f.created_at ASC, f.id ASC
            """),
                {"business": business_id, "ids": [r["id"] for r in cancel_rows]},
            )
            .mappings()
            .all()
        )
        allocated_flows = allocate_flow_settled(db, business_id, flow_rows)
        flows_by_cancel: dict[UUID, list[RowMapping]] = {}
        for fr in flow_rows:
            flows_by_cancel.setdefault(fr["cancellation_id"], []).append(fr)

        settled_by_order: dict[UUID, dict[str, int]] = {}
        settled_rows = (
            db.execute(
                text("""
                SELECT o.accepted_order_id, o.direction,
                       COALESCE(SUM(s.delta_minor), 0) AS total_minor
                FROM mobile.settlement AS s
                JOIN mobile.obligation AS o
                  ON o.business_id = s.business_id AND o.id = s.obligation_id
                WHERE s.business_id = :business
                  AND o.accepted_order_id = ANY(:order_ids)
                GROUP BY o.accepted_order_id, o.direction
            """),
                {"business": business_id, "order_ids": [r["order_id"] for r in cancel_rows]},
            )
            .mappings()
            .all()
        )
        for sr in settled_rows:
            settled_by_order.setdefault(sr["accepted_order_id"], {})[sr["direction"]] = int(
                sr["total_minor"]
            )

        for cr in cancel_rows:
            c_statuses = statuses_by_cancel.get(cr["id"], [])
            baseline_event_ids = [
                str(sr["obligation_id"])
                for sr in c_statuses
                if sr["obligation_id"] in forecastable_ids
            ]
            engine_statuses = [
                EventStatus(event_id=str(sr["obligation_id"]), status=sr["status"])
                for sr in c_statuses
                if sr["obligation_id"] in forecastable_ids
            ]
            settled = settled_by_order.get(cr["order_id"], {})
            received_evidence = max(0, settled.get("in", 0))
            paid_evidence = max(0, settled.get("out", 0))

            c_flows = flows_by_cancel.get(cr["id"], [])
            total_agreed_refund = sum(
                int(fr["amount_minor"]) for fr in c_flows if fr["kind"] == "advance_refund"
            )
            if total_agreed_refund > received_evidence:
                findings.append(
                    ReviewFinding(
                        code="CANCELLATION_REFUND_EXCEEDS_RECEIPTS",
                        field="cancellations",
                        message=(
                            f"Agreed cancellation refund ({total_agreed_refund}) exceeds "
                            f"recorded receipt evidence ({received_evidence}); review or "
                            "record receipt evidence before confirming."
                        ),
                        blocking=True,
                        resolution="provide_evidence",
                    )
                )

            engine_flows: list[CancellationFlow] = []
            for fr in c_flows:
                remaining = max(0, int(fr["amount_minor"]) - allocated_flows.get(fr["id"], 0))
                if remaining > 0:
                    engine_flows.append(
                        CancellationFlow(
                            kind=fr["kind"],
                            date=fr["effective_date"],
                            amount=remaining,
                            certainty=fr["certainty"],
                            ref=f"cf:{fr['id']}",
                        )
                    )
            advance_outcome = (
                "refunded" if any(f.kind == "advance_refund" for f in engine_flows) else "retained"
            )
            known_cancellations.append(
                Cancellation(
                    id=str(cr["id"]),
                    target_scope="baseline",
                    cancellation_date=cr["cancellation_date"],
                    baseline_event_ids=baseline_event_ids,
                    kept_receipt_bps=0,
                    statuses=engine_statuses,
                    advance_outcome=advance_outcome,
                    flows=engine_flows,
                    received_before_as_of=received_evidence,
                    paid_before_as_of=paid_evidence,
                    unrecovered_spend=cr["unrecovered_spend"],
                    written_off_amount=cr["written_off_amount_minor"],
                )
            )

    opening_reconciliation = None
    if opening_cash is not None:
        preview = read_opening_reconciliation(db, business_id, opening_cash.as_of_date)
        if any(posting.disposition is None for posting in preview.postings):
            findings.append(
                ReviewFinding(
                    code="OPENING_RECONCILIATION_REQUIRED",
                    field="opening_cash",
                    message="Review postings before the opening cash cutoff in Cash settings.",
                    blocking=True,
                    resolution="correct_input",
                )
            )
        elif preview.balance_version is not None:
            dispositions = {
                posting.id: posting.disposition
                for posting in preview.postings
                if posting.disposition is not None
            }
            adjusted = int(opening_cash.amount_minor) + opening_adjustment(
                preview.postings, dispositions
            )
            opening_reconciliation = OpeningBalanceReconciliationView(
                balance_version=preview.balance_version, engine_amount_minor=str(adjusted)
            )
    if len(known_dishonours) > 50:
        findings.append(ReviewFinding(
            code="CHEQUE_FORECAST_LIMIT", field="obligations",
            message="The evaluation supports up to 50 recorded cheque returns per review.",
            blocking=True, resolution="provide_evidence",
        ))
    if opening_cash is None:
        findings.append(
            ReviewFinding(
                code="MISSING_OPENING_CASH_SOURCE" if has_opening_cash else "MISSING_OPENING_CASH",
                field="opening_cash",
                message=(
                    "Record the source of the dated opening cash balance."
                    if has_opening_cash
                    else "Dated opening cash balance is missing for this business."
                ),
                blocking=True,
                resolution="correct_input",
            )
        )
    elif opening_cash.as_of_date > order.order_date:
        findings.append(
            ReviewFinding(
                code="OPENING_CASH_AFTER_ORDER",
                field="opening_cash",
                message="Opening cash is dated after the order date.",
                blocking=True,
                resolution="correct_input",
            )
        )
    elif opening_cash.as_of_date < order.order_date:
        findings.append(
            ReviewFinding(
                code="OPENING_CASH_PRIOR_DATE",
                field="opening_cash",
                message="Opening cash is dated prior to the order date; confirm it still applies.",
                blocking=False,
                resolution="acknowledge_coverage",
            )
        )

    if len(policy_rows) > 1:
        findings.append(
            ReviewFinding(
                code="CONFLICTING_RESERVE_POLICY",
                field="reserve_policy",
                message=(
                    "Multiple active Cash reserve policies exist; "
                    "keep only one active policy."
                ),
                blocking=True,
                resolution="correct_input",
            )
        )
    elif reserve_policy is None:
        findings.append(
            ReviewFinding(
                code="MISSING_RESERVE_POLICY",
                field="reserve_policy",
                message="Active Cash reserve policy is missing for this business.",
                blocking=True,
                resolution="correct_input",
            )
        )
    elif reserve_policy.effective_date > order.order_date:
        findings.append(
            ReviewFinding(
                code="RESERVE_POLICY_AFTER_ORDER",
                field="reserve_policy",
                message="Cash reserve policy is effective after the order date.",
                blocking=True,
                resolution="correct_input",
            )
        )

    if order.payment_days is not None and order.payment_days > MAX_PAYMENT_DAYS:
        findings.append(
            ReviewFinding(
                code="UNSUPPORTED_PAYMENT_TERM",
                field="payment_days",
                message=f"Evaluation supports payment terms up to {MAX_PAYMENT_DAYS} days.",
                blocking=True,
                resolution="correct_input",
            )
        )

    evaluation_dates = [
        ("order_date", order.order_date),
        ("delivery_date", order.delivery_date),
        *(
            (f"obligations.{ob.id}.forecast_date", ob.forecast_date)
            for ob in obligations if ob.forecast_date is not None
        ),
        *((f"cheques.{event.id}.event_date", event.date) for event in cheque_events),
        *(
            (f"cancellations.{c.id}.flows.{f.ref}", f.date)
            for c in known_cancellations
            for f in c.flows
        ),
    ]
    if opening_cash is not None:
        evaluation_dates.append(("opening_cash", opening_cash.as_of_date))
    if order.supplier_cost is not None:
        evaluation_dates.append(("supplier_cost.event_date", order.supplier_cost.event_date))
    if order.payment_terms is not None:
        for key in ("advance_date", "remaining_date"):
            day = getattr(order.payment_terms, key)
            if day is not None:
                evaluation_dates.append((f"payment_terms.{key}", day))
        missing = [cost.id for cost in order.costs if cost.amount_minor is None]
        evaluation_dates.extend((f"costs.{cost.id}.date", cost.date) for cost in order.costs)
        if missing:
            findings.append(ReviewFinding(
                code="MISSING_ORDER_COST",
                field="costs",
                message="Assessment will be withheld until amounts are recorded for: "
                        + ", ".join(missing) + ". Enter zero when a cost does not apply.",
                blocking=False,
                resolution="correct_input",
            ))
    for field, event_date in evaluation_dates:
        if not MIN_BUSINESS_DATE <= event_date <= MAX_BUSINESS_DATE:
            findings.append(
                ReviewFinding(
                    code="UNSUPPORTED_EVALUATION_DATE",
                    field=field,
                    message=f"Date must be between {MIN_BUSINESS_DATE} and {MAX_BUSINESS_DATE}.",
                    blocking=True,
                    resolution="correct_input",
                )
            )
        elif opening_cash is not None and event_date < opening_cash.as_of_date:
            findings.append(
                ReviewFinding(
                    code="EVENT_BEFORE_OPENING_CASH",
                    field=field,
                    message="Reconcile this date against the opening cash balance.",
                    blocking=True,
                    resolution="correct_input",
                )
            )

    assumptions = [
        (
            f"Payment terms of {order.payment_days} days are counted from "
            f"order date {order.order_date.isoformat()}."
            if order.payment_terms is None else
            "Customer receipts follow the saved payment dates and advance."
        ),
        f"All monetary figures are evaluated in {biz['currency']} minor units.",
    ]
    if opening_cash is not None:
        assumptions.append(
            f"Opening cash is sourced from {opening_cash.source} "
            f"as of {opening_cash.as_of_date.isoformat()}."
        )
    if any(ob.forecast_status in {"immediate", "unscheduled", "revised"} for ob in obligations):
        assumptions.append(
            f"Obligation forecast reference is {reference.isoformat()}, the later of the "
            "Bangladesh business date and the order date. "
            "Overdue payables without a current agreed date are funded immediately. "
            "Overdue receivables require a current expected date to enter the forecast."
        )
    if cheque_events or known_dishonours:
        assumptions.append(
            "Pending cheques share the receivable forecast. Returned cheques require "
            "a later explicit forecast revision or confirmed cash to schedule recovery."
        )
    if reserve_policy is not None:
        assumptions.append(
            f"Cash reserve floor is sourced from {reserve_policy.source} "
            f"(effective {reserve_policy.effective_date.isoformat()})."
        )
    if known_cancellations:
        assumptions.append(
            "Recorded order cancellations remove extinguished receivables and avoided costs "
            "while preserving actual receipts and committed supplier bills."
        )

    has_blocking = any(f.blocking for f in findings)
    candidate: _SnapshotCandidate | None = None
    snapshot_hash: str | None = None
    if (
        order.status != "accepted"
        and not has_blocking
        and opening_cash is not None
        and reserve_policy is not None
    ):
        candidate = _SnapshotCandidate(
            order_id=order.id,
            business_id=business_id,
            order_version=order.version,
            input_version=order.input_version,
            financial_revision=biz["financial_revision"],
            order=order.model_copy(
                update={"status": "draft", "version": order.version, "confirmed_snapshot_id": None}
            ),
            forecast_reference_date=reference,
            opening_cash=opening_cash,
            opening_balance_reconciliation=opening_reconciliation,
            reserve_policy=reserve_policy,
            policy=(
                BusinessPolicy(
                    max_advance_bps=biz["max_advance_bps"],
                    reserve_buffer_minor=biz["reserve_buffer_minor"],
                )
                if biz["max_advance_bps"] is not None or biz["reserve_buffer_minor"] is not None
                else None
            ),
            records_coverage=RecordsCoverageView(
                complete_through=biz["records_complete_through"],
                recorded_by=biz["records_coverage_recorded_by"],
                recorded_at=biz["records_coverage_recorded_at"],
            ),
            obligations=obligations,
            cash_postings=cash_postings,
            cheque_events=cheque_events,
            known_dishonours=known_dishonours,
            known_cancellations=known_cancellations,
            assumptions=assumptions,
        )
        snapshot_hash = sha256(canonical_bytes(candidate)).hexdigest()

    confirmed_snapshot: ConfirmedSnapshotView | None = None
    if order.confirmed_snapshot_id is not None:
        snap = (
            db.execute(
                text("""
                SELECT id, order_id, snapshot_hash, order_version, input_version,
                       financial_revision, confirmed_by, confirmed_at, payload
                FROM mobile.input_snapshot
                WHERE business_id = :business AND id = :snap_id
            """),
                {"business": business_id, "snap_id": order.confirmed_snapshot_id},
            )
            .mappings()
            .one_or_none()
        )
        if (
            candidate is not None
            and snap is not None
            and snap["input_version"] == order.input_version
            and snap["financial_revision"] == biz["financial_revision"]
            and snapshot_forecast_is_current(snap["payload"], reference)
        ):
            confirmed_snapshot = _confirmed_snapshot_view(snap)

    is_stale = False
    if confirmed_snapshot is None and order.status != "accepted":
        prior = db.execute(
            text("""
            SELECT 1 FROM mobile.input_snapshot
            WHERE business_id = :business AND order_id = :order_id
            LIMIT 1
        """),
            {"business": business_id, "order_id": order.id},
        ).scalar_one_or_none()
        is_stale = prior is not None

    latest_evaluation_id = order.live_evaluation_id
    if latest_evaluation_id is None:
        latest_evaluation_id = db.execute(
            text("""
            SELECT id FROM mobile.evaluation
            WHERE business_id = :business AND order_id = :order_id
            ORDER BY evaluated_at DESC
            LIMIT 1
        """),
            {"business": business_id, "order_id": order.id},
        ).scalar_one_or_none()

    review = OrderReviewView(
        order_id=order.id,
        order=order,
        version=order.version,
        input_version=order.input_version,
        financial_revision=biz["financial_revision"],
        opening_cash=opening_cash,
        opening_balance_reconciliation=opening_reconciliation,
        reserve_policy=reserve_policy,
        obligations=obligations,
        forecast_reference_date=reference,
        assumptions=assumptions,
        findings=findings,
        snapshot_hash=snapshot_hash,
        confirmed_snapshot=confirmed_snapshot,
        latest_evaluation_id=latest_evaluation_id,
        is_stale=is_stale,
    )
    return review, candidate


def build_order_review(db: Connection, business_id: UUID, order_id: UUID) -> OrderReviewView:
    review, _ = _resolve_review(db, business_id, order_id)
    return review


def confirm_order_inputs(
    db: Connection,
    business_id: UUID,
    actor: UUID,
    key: UUID,
    order_id: UUID,
    body: ConfirmOrderInputs,
) -> ConfirmedSnapshotView:
    request_digest = sha256(canonical_bytes(body)).digest()
    # Serialize the receipt lookup with confirmation and financial input changes.
    fin_rev = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business_id},
    ).scalar_one_or_none()
    if fin_rev is None:
        raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot confirm order inputs.")
    existing = (
        db.execute(
            text("""
            SELECT id, order_id, snapshot_hash, order_version, input_version,
                   financial_revision, confirmed_by, confirmed_at, request_digest, payload
            FROM mobile.input_snapshot
            WHERE business_id = :business AND confirmed_by = :actor AND command_key = :key
        """),
            {"business": business_id, "actor": actor, "key": key},
        )
        .mappings()
        .one_or_none()
    )
    if existing is not None:
        if existing["order_id"] != order_id or existing["request_digest"] != request_digest:
            raise ApiError(
                409, "IDEMPOTENCY_CONFLICT", "This key already confirmed different inputs."
            )
        return _confirmed_snapshot_view(existing)

    if fin_rev != body.expected_financial_revision:
        raise ApiError(
            409, "STALE_INPUT_VERSION", "Financial inputs changed. Refresh and review again."
        )

    order_row = (
        db.execute(
            text("""
            SELECT version, input_version, status FROM mobile.order_draft
            WHERE business_id = :business AND id = :order_id FOR UPDATE
        """),
            {"business": business_id, "order_id": order_id},
        )
        .mappings()
        .one_or_none()
    )
    if order_row is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order is unavailable in this business.")
    if order_row["status"] == "accepted":
        raise ApiError(409, "ORDER_ALREADY_ACCEPTED", "This order has already been accepted.")
    if (order_row["version"], order_row["input_version"]) != (
        body.expected_version,
        body.expected_input_version,
    ):
        raise ApiError(
            409, "STALE_INPUT_VERSION", "Order draft changed. Refresh and review again."
        )

    review, candidate = _resolve_review(db, business_id, order_id)
    if candidate is None or review.snapshot_hash != body.snapshot_hash:
        raise ApiError(
            409, "SNAPSHOT_HASH_MISMATCH", "Reviewed inputs changed. Refresh and review again."
        )

    unack = [
        f.code
        for f in review.findings
        if not f.blocking and f.code not in body.acknowledged_warning_codes
    ]
    if unack:
        raise ApiError(
            422, "UNACKNOWLEDGED_WARNINGS", "Acknowledge all review warnings before confirming."
        )

    snap_id = uuid4()
    now = datetime.now(UTC)
    cbytes = canonical_bytes(candidate)
    hbytes = bytes.fromhex(review.snapshot_hash)
    db.execute(
        text("""
        INSERT INTO mobile.input_snapshot (
            id, business_id, order_id, order_version, input_version, financial_revision,
            snapshot_hash, payload, canonical_payload, acknowledged_warning_codes,
            confirmed_by, confirmed_at, command_key, request_digest
        ) VALUES (
            :id, :business, :order_id, :order_version, :input_version, :financial_revision,
            :hbytes, CAST(:payload AS jsonb), :cbytes, CAST(:ack AS jsonb),
            :actor, :now, :key, :digest
        )
    """),
        {
            "id": snap_id,
            "business": business_id,
            "order_id": order_id,
            "order_version": order_row["version"],
            "input_version": order_row["input_version"],
            "financial_revision": fin_rev,
            "hbytes": hbytes,
            "payload": cbytes.decode("utf-8"),
            "cbytes": cbytes,
            "ack": json.dumps(list(body.acknowledged_warning_codes)),
            "actor": actor,
            "now": now,
            "key": key,
            "digest": request_digest,
        },
    )
    db.execute(
        text("""
        INSERT INTO mobile.audit_log (
            id, business_id, actor_id, action, order_id, payload, created_at
        )
        VALUES (
            :id, :business, :actor, 'confirm_order_inputs',
            :order_id, CAST(:payload AS jsonb), :now
        )
    """),
        {
            "id": uuid4(),
            "business": business_id,
            "actor": actor,
            "order_id": order_id,
            "payload": json.dumps(
                {
                    "snapshot_id": str(snap_id),
                    "snapshot_hash": review.snapshot_hash,
                    "order_version": order_row["version"],
                    "input_version": order_row["input_version"],
                    "financial_revision": fin_rev,
                }
            ),
            "now": now,
        },
    )
    db.execute(
        text("""
        UPDATE mobile.order_draft
        SET status = 'confirmed', confirmed_snapshot_id = :snap_id,
            live_evaluation_id = NULL, version = version + 1
        WHERE business_id = :business AND id = :order_id
    """),
        {"snap_id": snap_id, "business": business_id, "order_id": order_id},
    )
    return ConfirmedSnapshotView(
        snapshot_id=snap_id,
        order_id=order_id,
        snapshot_hash=review.snapshot_hash,
        order_version=order_row["version"],
        input_version=order_row["input_version"],
        financial_revision=fin_rev,
        confirmed_by=actor,
        confirmed_at=now,
        forecast_reference_date=candidate.forecast_reference_date,
    )


def _lock_editable_order(
    db: Connection,
    business_id: UUID,
    order_id: UUID,
    expected_version: int,
    *,
    actor: UUID | None = None,
    key: UUID | None = None,
    operation: str | None = None,
    request_digest: bytes | None = None,
) -> RowMapping | OrderView:
    """Lock an unaccepted order row and enforce optimistic version currency."""
    row = (
        db.execute(
            text("""
            SELECT version, input_version, status, explicit_terms
            FROM mobile.order_draft
            WHERE business_id = :business AND id = :order_id
            FOR UPDATE
        """),
            {"business": business_id, "order_id": order_id},
        )
        .mappings()
        .one_or_none()
    )
    if (
        actor is not None
        and key is not None
        and operation is not None
        and request_digest is not None
    ):
        replayed = _find_order_command(
            db, business_id, actor, key, order_id, operation, request_digest
        )
        if replayed is not None:
            return replayed
    if row is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order is unavailable in this business.")
    if row["status"] == "accepted":
        raise ApiError(409, "ORDER_ALREADY_ACCEPTED", "This order has already been accepted.")
    if row["version"] != expected_version:
        raise ApiError(
            409, "STALE_ORDER_VERSION", "Order draft changed. Refresh and review again."
        )
    return row


def _record_order_revision_audit(
    db: Connection,
    business_id: UUID,
    actor: UUID,
    order_id: UUID,
    action: str,
    previous_status: str,
    updated: RowMapping,
) -> None:
    db.execute(
        text("""
        INSERT INTO mobile.audit_log (
            id, business_id, actor_id, action, order_id, payload, created_at
        )
        VALUES (
            :id, :business, :actor, :action, :order_id, CAST(:payload AS jsonb), :now
        )
    """),
        {
            "id": uuid4(),
            "business": business_id,
            "actor": actor,
            "action": action,
            "order_id": order_id,
            "payload": json.dumps(
                {
                    "previous_status": previous_status,
                    "version": updated["version"],
                    "input_version": updated["input_version"],
                }
            ),
            "now": datetime.now(UTC),
        },
    )


def _find_order_command(
    db: Connection,
    business_id: UUID,
    actor: UUID,
    key: UUID,
    order_id: UUID,
    operation: str,
    request_digest: bytes,
) -> OrderView | None:
    existing = (
        db.execute(
            text("""
            SELECT order_id, operation, request_digest, response_payload
            FROM mobile.order_command
            WHERE business_id = :business AND actor_id = :actor AND command_key = :key
        """),
            {"business": business_id, "actor": actor, "key": key},
        )
        .mappings()
        .one_or_none()
    )
    if existing is None:
        return None
    if (
        existing["order_id"] != order_id
        or existing["operation"] != operation
        or bytes(existing["request_digest"]) != request_digest
    ):
        raise ApiError(
            409,
            "IDEMPOTENCY_CONFLICT",
            "This key was already used for a different order command.",
        )
    return OrderView.model_validate(existing["response_payload"])


def _record_order_command(
    db: Connection,
    business_id: UUID,
    actor: UUID,
    key: UUID,
    order_id: UUID,
    operation: str,
    request_digest: bytes,
    receipt: OrderView,
) -> None:
    inserted = db.execute(
        text("""
        INSERT INTO mobile.order_command (
            id, business_id, order_id, actor_id, command_key, operation,
            request_digest, response_payload
        )
        VALUES (
            :id, :business, :order_id, :actor, :key, :operation,
            :digest, CAST(:response_payload AS jsonb)
        )
        ON CONFLICT (business_id, actor_id, command_key) DO NOTHING
        RETURNING id
    """),
        {
            "id": uuid4(),
            "business": business_id,
            "order_id": order_id,
            "actor": actor,
            "key": key,
            "operation": operation,
            "digest": request_digest,
            "response_payload": receipt.model_dump_json(),
        },
    ).scalar_one_or_none()
    if inserted is None:
        # A different order can have claimed the key while this order was locked.
        # Let the transaction roll back the order mutation and its audit entry.
        raise ApiError(
            409,
            "IDEMPOTENCY_CONFLICT",
            "This key was already used for a different order command.",
        )


def update_order(
    db: Connection,
    business_id: UUID,
    actor: UUID,
    key: UUID,
    order_id: UUID,
    body: UpdateOrder,
) -> OrderView:
    """Correct a draft or unaccepted confirmed order, invalidating active snapshots/evaluations."""
    request_digest = sha256(canonical_bytes(body)).digest()
    replayed = _find_order_command(
        db, business_id, actor, key, order_id, "update_order", request_digest
    )
    if replayed is not None:
        return replayed

    current = _lock_editable_order(
        db, business_id, order_id, body.expected_version, actor=actor, key=key,
        operation="update_order", request_digest=request_digest,
    )
    if isinstance(current, OrderView):
        return current
    if current.get("explicit_terms") is not None and body.payment_terms is None:
        raise ApiError(
            422, "EXPLICIT_TERMS_REQUIRED", "Keep the saved payment terms and cost lines."
        )
    customer_exists = db.execute(
        text("SELECT 1 FROM mobile.customer WHERE business_id = :business AND id = :customer"),
        {"business": business_id, "customer": body.customer_id},
    ).scalar_one_or_none()
    if customer_exists is None:
        raise ApiError(404, "CUSTOMER_NOT_FOUND", "Customer is unavailable in this business.")

    updated = (
        db.execute(
            text(f"""
        UPDATE mobile.order_draft
        SET customer_id = :customer,
            public_ref = :reference,
            order_date = :order_date,
            delivery_date = :delivery_date,
            payment_days = :payment_days,
            order_value_minor = :amount,
            cost_date = :cost_date,
            cost_minor = :cost,
            explicit_terms = CAST(:explicit AS jsonb),
            status = 'draft',
            confirmed_snapshot_id = NULL,
            live_evaluation_id = NULL,
            version = version + 1,
            input_version = input_version + 1
        WHERE business_id = :business AND id = :order_id
        RETURNING {ORDER_COLUMNS}
    """),
            {
                "business": business_id,
                "order_id": order_id,
                "customer": body.customer_id,
                "reference": body.public_ref,
                "order_date": body.order_date,
                "delivery_date": body.delivery_date,
                "payment_days": body.payment_days or 0,
                "explicit": _explicit_terms_json(body),
                "amount": int(body.order_value_minor),
                "cost_date": body.supplier_cost.event_date if body.supplier_cost else None,
                "cost": int(body.supplier_cost.amount_minor) if body.supplier_cost else None,
            },
        )
        .mappings()
        .one()
    )
    _record_order_revision_audit(
        db, business_id, actor, order_id, "correct_order", current["status"], updated
    )
    receipt = order_view(updated)
    _record_order_command(
        db, business_id, actor, key, order_id, "update_order", request_digest, receipt
    )
    return receipt


def reopen_order(
    db: Connection,
    business_id: UUID,
    actor: UUID,
    key: UUID,
    order_id: UUID,
    body: ReopenOrder,
) -> OrderView:
    """Return an unaccepted confirmed order to draft so inputs can be reviewed or corrected."""
    request_digest = sha256(canonical_bytes(body)).digest()
    replayed = _find_order_command(
        db, business_id, actor, key, order_id, "reopen_order", request_digest
    )
    if replayed is not None:
        return replayed

    current = _lock_editable_order(
        db, business_id, order_id, body.expected_version, actor=actor, key=key,
        operation="reopen_order", request_digest=request_digest,
    )
    if isinstance(current, OrderView):
        return current
    if current["status"] != "confirmed":
        raise ApiError(409, "ORDER_NOT_CONFIRMED", "Only confirmed orders can be reopened.")

    updated = (
        db.execute(
            text(f"""
        UPDATE mobile.order_draft
        SET status = 'draft',
            confirmed_snapshot_id = NULL,
            live_evaluation_id = NULL,
            version = version + 1,
            input_version = input_version + 1
        WHERE business_id = :business AND id = :order_id
        RETURNING {ORDER_COLUMNS}
    """),
            {"business": business_id, "order_id": order_id},
        )
        .mappings()
        .one()
    )
    _record_order_revision_audit(
        db, business_id, actor, order_id, "reopen_order", current["status"], updated
    )
    receipt = order_view(updated)
    _record_order_command(
        db, business_id, actor, key, order_id, "reopen_order", request_digest, receipt
    )
    return receipt
