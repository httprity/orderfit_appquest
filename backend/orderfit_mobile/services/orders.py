import json
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

from pydantic import BaseModel, Field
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
    Dishonour,
    EventInput,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.sectors import context
from orderfit_mobile.services.business_cash_projection import project_business_cash
from orderfit_mobile.services.obligation_forecast import (
    cash_reference_date,
    review_forecast_reference,
    snapshot_forecast_is_current,
)
from orderfit_mobile.services.search import PAGE_SIZE, search_pattern

ORDER_COLUMNS = """
    id, business_id, public_ref, customer_id, order_date, delivery_date,
    payment_days, order_value_minor, cost_date, cost_minor, costing, request_digest,
    version, input_version, status, confirmed_snapshot_id, live_evaluation_id, explicit_terms
"""
ORDER_READ_COLUMNS = ", ".join(
    f"o.{column.strip()}" for column in ORDER_COLUMNS.split(",")
    if column.strip() != "request_digest"
)
ORDER_CUSTOMER_NAME = """
    (SELECT c.name FROM mobile.customer c
     WHERE c.business_id = order_draft.business_id AND c.id = order_draft.customer_id)
    AS customer_name
"""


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
        customer_name=row.get("customer_name"),
        order_date=row["order_date"],
        delivery_date=row["delivery_date"],
        payment_days=None if explicit else row["payment_days"],
        assessment_status=row.get("assessment_status"),
        **(explicit or {}),
        order_value_minor=str(row["order_value_minor"]),
        supplier_cost=SupplierCost(event_date=row["cost_date"], amount_minor=str(row["cost_minor"]))
        if row["cost_date"] is not None
        else None,
        costing=row.get("costing"),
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


def _validate_saved_advance(body: CreateOrder) -> None:
    terms = body.payment_terms
    if terms and terms.advance_date and terms.advance_date > body.delivery_date:
        raise ApiError(
            422, "E-ADVANCE-AFTER-DELIVERY", "Set the advance date on or before delivery."
        )


def _business_sector(db: Connection, business_id: UUID) -> str:
    return db.execute(
        text("SELECT sector FROM mobile.business WHERE id = :business"),
        {"business": business_id},
    ).scalar_one()


def _prior_costed_supplier(current: RowMapping) -> int | None:
    """The saved draft's costed supplier amount, read the way CreateOrder reads a body."""
    explicit = current.get("explicit_terms")
    if explicit is None:
        return current["cost_minor"]
    lines = [c for c in explicit["costs"] if c["kind"] == "supplier_payment"]
    if len(lines) != 1 or lines[0]["amount_minor"] is None:
        return None
    return int(lines[0]["amount_minor"])


def _validate_packaging(db: Connection, business_id: UUID, body: CreateOrder) -> None:
    if body.costing is None or body.costing.packaging is None:
        return
    try:
        body.costing.packaging.validate_sector(_business_sector(db, business_id))
    except ValueError as exc:
        raise ApiError(422, "INVALID_PACKAGING_ITEM", str(exc)) from exc


def create_order(
    db: Connection, business_id: UUID, actor: UUID, key: UUID, body: CreateOrder
) -> OrderView:
    _validate_saved_advance(body)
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
        "costing": body.costing.model_dump_json() if body.costing else None,
        "cost_date": body.supplier_cost.event_date if body.supplier_cost else None,
        "cost": int(body.supplier_cost.amount_minor) if body.supplier_cost else None,
    }
    row = (
        db.execute(
            text(f"""
        INSERT INTO mobile.order_draft (
            id, business_id, created_by, command_key, request_digest, customer_id, public_ref,
            order_date, delivery_date, payment_days, order_value_minor, cost_date, cost_minor,
            explicit_terms, costing
        ) SELECT
            :id, :business, :actor, :key, :digest, :customer, :reference,
            :order_date, :delivery_date, :payment_days, :amount, :cost_date, :cost,
            CAST(:explicit AS jsonb), CAST(:costing AS jsonb)
        FROM mobile.customer WHERE business_id = :business AND id = :customer
        ON CONFLICT (business_id, created_by, command_key) DO NOTHING
        RETURNING {ORDER_COLUMNS}, {ORDER_CUSTOMER_NAME}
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
            SELECT {ORDER_COLUMNS}, {ORDER_CUSTOMER_NAME} FROM mobile.order_draft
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
    else:
        _validate_packaging(db, business_id, body)
    return order_view(row)


def get_order(db: Connection, business_id: UUID, order_id: UUID) -> OrderView:
    row = (
        db.execute(
            text(f"""
        SELECT {ORDER_READ_COLUMNS}, c.name AS customer_name
        FROM mobile.order_draft o
        JOIN mobile.customer c ON c.business_id = o.business_id AND c.id = o.customer_id
        WHERE o.business_id = :business AND o.id = :id
    """),
            {"business": business_id, "id": order_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order is unavailable in this business.")
    return order_view(row)


def list_orders(
    db: Connection, business_id: UUID, cursor: UUID | None, query: str | None = None
) -> OrderPage:
    boundary = ""
    params = {"business": business_id, "limit": PAGE_SIZE + 1, "today": cash_reference_date()}
    if cursor is not None:
        boundary = """
            AND (o.order_date, o.id) < (
                SELECT order_date, id FROM mobile.order_draft
                WHERE business_id = :business AND id = :cursor
            )
        """
        params["cursor"] = cursor
    search = ""
    if pattern := search_pattern(query):
        search = """
            AND (normalize(o.public_ref) ILIKE :pattern ESCAPE '!'
                 OR o.customer_id IN (
                    SELECT id FROM mobile.customer
                    WHERE business_id = :business AND normalize(name) ILIKE :pattern ESCAPE '!'
                 ))
        """
        params["pattern"] = pattern
    rows = (
        db.execute(
            text(f"""
        SELECT o.*, c.name AS customer_name, (
            SELECT e.payload->'summary'->>'status'
            FROM mobile.evaluation e
            JOIN mobile.business b ON b.id = e.business_id
            JOIN mobile.input_snapshot s ON s.id = e.snapshot_id AND s.business_id = e.business_id
            WHERE e.id = o.live_evaluation_id AND e.business_id = o.business_id
              AND e.input_version = o.input_version AND e.financial_revision = b.financial_revision
              AND s.payload->>'forecast_reference_date' = GREATEST(o.order_date, :today)::text
        ) AS assessment_status
        FROM (
            SELECT {ORDER_READ_COLUMNS}
            FROM mobile.order_draft o
            WHERE o.business_id = :business {boundary} {search}
            ORDER BY o.order_date DESC, o.id DESC LIMIT :limit
        ) o
        JOIN mobile.customer c ON c.business_id = o.business_id AND c.id = o.customer_id
        ORDER BY o.order_date DESC, o.id DESC
    """),
            params,
        )
        .mappings()
        .all()
    )
    if cursor is not None and not rows:
        anchor = db.execute(
            text("SELECT 1 FROM mobile.order_draft WHERE business_id = :business AND id = :id"),
            {"business": business_id, "id": cursor},
        ).scalar_one_or_none()
        if anchor is None:
            raise ApiError(404, "ORDER_NOT_FOUND", "Order is unavailable in this business.")
    items = [order_view(row) for row in rows[:PAGE_SIZE]]
    return OrderPage(items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None)


class _SnapshotCandidate(BaseModel):
    sector: str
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
    projection = project_business_cash(db, business_id, reference, today=cash_reference_date())
    opening_cash = projection.opening_cash
    reserve_policy = projection.reserve_policy
    obligations = projection.obligations
    cheque_events = projection.cheque_events
    known_cancellations = projection.known_cancellations
    # Keep historical finding order for existing review clients.
    reserve_findings = [
        f for f in projection.findings if f.field == "reserve_policy"
    ]
    findings = [f for f in projection.findings if f.field != "reserve_policy"]
    if opening_cash is not None and opening_cash.as_of_date > order.order_date:
        findings.append(
            ReviewFinding(
                code="OPENING_CASH_AFTER_ORDER",
                field="opening_cash",
                message="Opening cash is dated after the order date.",
                blocking=True,
                resolution="correct_input",
            )
        )
    elif opening_cash is not None and opening_cash.as_of_date < order.order_date:
        findings.append(
            ReviewFinding(
                code="OPENING_CASH_PRIOR_DATE",
                field="opening_cash",
                message="Opening cash is dated prior to the order date; confirm it still applies.",
                blocking=False,
                resolution="acknowledge_coverage",
            )
        )

    findings.extend(reserve_findings)
    if reserve_policy is not None and reserve_policy.effective_date > order.order_date:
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
        f"All monetary figures are evaluated in {projection.currency} minor units.",
    ]
    assumptions.append(context(projection.sector))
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
    if cheque_events or projection.known_dishonours:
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
            sector=projection.sector,
            order_id=order.id,
            business_id=business_id,
            order_version=order.version,
            input_version=order.input_version,
            financial_revision=projection.financial_revision,
            order=order.model_copy(
                update={"status": "draft", "confirmed_snapshot_id": None, "customer_name": None}
            ),
            forecast_reference_date=reference,
            opening_cash=opening_cash,
            opening_balance_reconciliation=projection.opening_reconciliation,
            reserve_policy=reserve_policy,
            policy=projection.policy,
            records_coverage=projection.records_coverage,
            obligations=obligations,
            cash_postings=projection.cash_postings,
            cheque_events=cheque_events,
            known_dishonours=projection.known_dishonours,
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
            and snap["financial_revision"] == projection.financial_revision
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
        financial_revision=projection.financial_revision,
        opening_cash=opening_cash,
        opening_balance_reconciliation=projection.opening_reconciliation,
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
            SELECT version, input_version, status, explicit_terms, costing, order_value_minor,
                   cost_minor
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
    # Explicit null clears evidence; omitting the field keeps legacy edits compatible.
    content = canonical_bytes(body)
    if "costing" in body.model_fields_set and body.costing is None:
        content += b"\nclear-costing"
    request_digest = sha256(content).digest()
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
    _validate_saved_advance(body)
    if current.get("explicit_terms") is not None and body.payment_terms is None:
        raise ApiError(
            422, "EXPLICIT_TERMS_REQUIRED", "Keep the saved payment terms and cost lines."
        )
    _validate_packaging(db, business_id, body)
    costing = body.costing.model_dump_json() if body.costing else None
    if "costing" not in body.model_fields_set and current.get("costing"):
        prior_amounts = (current["order_value_minor"], _prior_costed_supplier(current))
        if (int(body.order_value_minor), body.costed_supplier_minor()) != prior_amounts:
            raise ApiError(
                409, "COSTING_REVIEW_REQUIRED", "Review costing evidence before changing amounts."
            )
        costing = json.dumps(current["costing"])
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
            costing = CAST(:costing AS jsonb),
            status = 'draft',
            confirmed_snapshot_id = NULL,
            live_evaluation_id = NULL,
            version = version + 1,
            input_version = input_version + 1
        WHERE business_id = :business AND id = :order_id
          AND EXISTS (SELECT FROM mobile.customer WHERE business_id = :business AND id = :customer)
        RETURNING {ORDER_COLUMNS}, {ORDER_CUSTOMER_NAME}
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
                "costing": costing,
                "cost_date": body.supplier_cost.event_date if body.supplier_cost else None,
                "cost": int(body.supplier_cost.amount_minor) if body.supplier_cost else None,
            },
        )
        .mappings()
        .one_or_none()
    )
    if updated is None:
        raise ApiError(404, "CUSTOMER_NOT_FOUND", "Customer is unavailable in this business.")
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
        RETURNING {ORDER_COLUMNS}, {ORDER_CUSTOMER_NAME}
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
