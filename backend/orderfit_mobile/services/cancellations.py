import json
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import Connection, RowMapping, text

from orderfit_mobile.contracts.cancellations import (
    CancellationFlowPostingReceiptView,
    CancellationFlowView,
    CancellationObligationStatusView,
    CorrectOrderCancellation,
    OrderCancellationView,
    PendingCancellationChequeView,
    RecordCancellationFlowPosting,
    RecordOrderCancellation,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.obligation_forecast import (
    cash_reference_date,
    validate_actual_cash_date,
)
from orderfit_mobile.services.settlements import (
    _insert_cash_posting,
    _posting_view,
    recover_cash_posting,
)

FLOW_DIRECTIONS = {
    "advance_refund": "out",
    "customer_compensation": "in",
    "supplier_cancellation_charge": "out",
    "salvage_proceeds": "in",
}


def _digest(payload: dict) -> bytes:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return sha256(raw).digest()


def _active_flow_postings(
    db: Connection, business_id: UUID, order_ids: list[UUID]
) -> list[RowMapping]:
    return db.execute(
        text("""
            SELECT c.order_id, c.revision, f.id AS flow_id, f.kind,
                   SUM(p.amount_minor) AS total_minor
            FROM mobile.cash_posting AS p
            JOIN mobile.order_cancellation_flow AS f
              ON f.business_id = p.business_id AND f.id = p.cancellation_flow_id
            JOIN mobile.order_cancellation AS c
              ON c.business_id = f.business_id AND c.id = f.cancellation_id
            WHERE p.business_id = :business
              AND c.order_id = ANY(:order_ids)
              AND p.corrects_posting_id IS NULL
              AND NOT EXISTS (
                  SELECT FROM mobile.cash_posting AS rev
                  WHERE rev.business_id = p.business_id
                    AND rev.corrects_posting_id = p.id
              )
            GROUP BY c.order_id, c.revision, f.id, f.kind
        """),
        {"business": business_id, "order_ids": order_ids},
    ).mappings().all()


def allocate_flow_settled(
    db: Connection, business_id: UUID, flow_rows: list[RowMapping]
) -> dict[UUID, int]:
    """Keep direct postings on their source flow and carry older cash forward by kind."""
    revisions = {row["order_id"]: row["revision"] for row in flow_rows}
    if not revisions:
        return {}
    carried: dict[tuple[UUID, str], int] = {}
    direct: dict[UUID, int] = {}
    for posting in _active_flow_postings(db, business_id, list(revisions)):
        order_id = posting["order_id"]
        total = int(posting["total_minor"])
        if posting["revision"] < revisions[order_id]:
            key = (order_id, posting["kind"])
            carried[key] = carried.get(key, 0) + total
        else:
            direct[posting["flow_id"]] = total

    allocated: dict[UUID, int] = {}
    for flow in flow_rows:
        key = (flow["order_id"], flow["kind"])
        pool = carried.get(key, 0)
        posted = direct.get(flow["id"], 0)
        take = min(max(0, int(flow["amount_minor"]) - posted), pool)
        allocated[flow["id"]] = posted + take
        carried[key] = pool - take
    return allocated


def _load_cancellation_view(
    db: Connection,
    business_id: UUID,
    row: RowMapping,
    *,
    financial_revision: int,
    order_version: int,
    is_latest: bool = True,
) -> OrderCancellationView:
    status_rows = (
        db.execute(
            text("""
            SELECT cs.obligation_id, cs.status, o.direction, o.amount_minor,
                   COALESCE((
                       SELECT SUM(s.delta_minor)
                       FROM mobile.settlement AS s
                       WHERE s.business_id = o.business_id AND s.obligation_id = o.id
                   ), 0) AS settled_minor
            FROM mobile.order_cancellation_status AS cs
            JOIN mobile.obligation AS o
              ON o.business_id = cs.business_id AND o.id = cs.obligation_id
            WHERE cs.business_id = :business AND cs.cancellation_id = :cancellation_id
            ORDER BY o.direction ASC, o.id ASC
        """),
            {"business": business_id, "cancellation_id": row["id"]},
        )
        .mappings()
        .all()
    )
    statuses = []
    for sr in status_rows:
        original = int(sr["amount_minor"])
        settled = int(sr["settled_minor"])
        unsettled = max(0, original - settled)
        if sr["status"] in ("unpaid", "avoided"):
            cancelled = unsettled
            remaining = 0
        else:
            cancelled = 0
            remaining = unsettled
        statuses.append(
            CancellationObligationStatusView(
                obligation_id=sr["obligation_id"],
                direction=sr["direction"],
                status=sr["status"],
                original_amount_minor=str(original),
                settled_minor=str(settled),
                cancelled_minor=str(cancelled),
                remaining_minor=str(remaining),
            )
        )
    pending_cheque_rows = (
        db.execute(
            text("""
            SELECT c.id AS cheque_id, c.obligation_id, c.reference, c.amount_minor,
                   latest.status, latest.effective_date
            FROM mobile.cheque AS c
            JOIN mobile.obligation AS o
              ON o.business_id = c.business_id AND o.id = c.obligation_id
            JOIN LATERAL (
                SELECT t.status, t.effective_date
                FROM mobile.cheque_transition AS t
                WHERE t.business_id = c.business_id AND t.cheque_id = c.id
                ORDER BY CASE t.status
                    WHEN 'received' THEN 1
                    WHEN 'deposited' THEN 2
                    WHEN 'cleared' THEN 3
                    ELSE 4
                END DESC
                LIMIT 1
            ) AS latest ON TRUE
            WHERE c.business_id = :business
              AND o.accepted_order_id = :order_id
              AND o.voided_at IS NULL
              AND latest.status IN ('received', 'deposited')
            ORDER BY latest.effective_date ASC, c.id ASC
        """),
            {"business": business_id, "order_id": row["order_id"]},
        )
        .mappings()
        .all()
    )
    pending_cheques = [
        PendingCancellationChequeView(
            cheque_id=cr["cheque_id"],
            obligation_id=cr["obligation_id"],
            reference=cr["reference"],
            amount_minor=str(cr["amount_minor"]),
            status=cr["status"],
            effective_date=cr["effective_date"],
        )
        for cr in pending_cheque_rows
    ]
    return OrderCancellationView(
        id=row["id"],
        business_id=row["business_id"],
        order_id=row["order_id"],
        revision=row["revision"],
        corrects_cancellation_id=row.get("corrects_cancellation_id"),
        cancellation_date=row["cancellation_date"],
        evidence=row["evidence"],
        correction_reason=row["correction_reason"],
        advance_outcome=row["advance_outcome"],
        unrecovered_spend=row["unrecovered_spend"],
        written_off_amount_minor=(
            str(row["written_off_amount_minor"])
            if row["written_off_amount_minor"] is not None
            else None
        ),
        statuses=statuses,
        pending_cheques=pending_cheques,
        flows=_load_flows_for_cancellation(
            db, business_id, row["id"], is_latest=is_latest
        ),
        recorded_by=row["recorded_by"],
        recorded_at=row["recorded_at"],
        financial_revision=financial_revision,
        order_version=order_version,
    )


def _flow_view(row: RowMapping, settled_override: int | None = None) -> CancellationFlowView:
    amount = int(row["amount_minor"])
    settled = settled_override if settled_override is not None else int(row["settled_minor"])
    return CancellationFlowView(
        id=row["id"],
        business_id=row["business_id"],
        cancellation_id=row["cancellation_id"],
        order_id=row["order_id"],
        kind=row["kind"],
        direction=FLOW_DIRECTIONS[row["kind"]],
        amount_minor=str(amount),
        settled_minor=str(settled),
        remaining_minor=str(max(0, amount - settled)),
        effective_date=row["effective_date"],
        certainty=row["certainty"],
        note=row["note"],
        created_by=row["created_by"],
        created_at=row["created_at"],
    )


def _load_flows_for_cancellation(
    db: Connection,
    business_id: UUID,
    cancellation_id: UUID,
    *,
    is_latest: bool,
) -> list[CancellationFlowView]:
    rows = (
        db.execute(
            text("""
            SELECT f.id, f.business_id, f.cancellation_id, c.order_id, c.revision, f.kind,
                   f.amount_minor, f.effective_date, f.certainty, f.note,
                   f.created_by, f.created_at,
                   COALESCE((
                       SELECT SUM(p.amount_minor)
                       FROM mobile.cash_posting AS p
                       WHERE p.business_id = f.business_id
                         AND p.cancellation_flow_id = f.id
                         AND p.corrects_posting_id IS NULL
                         AND NOT EXISTS (
                             SELECT FROM mobile.cash_posting AS rev
                             WHERE rev.business_id = p.business_id
                               AND rev.corrects_posting_id = p.id
                         )
                   ), 0) AS settled_minor
            FROM mobile.order_cancellation_flow AS f
            JOIN mobile.order_cancellation AS c
              ON c.business_id = f.business_id AND c.id = f.cancellation_id
            WHERE f.business_id = :business AND f.cancellation_id = :cancellation_id
            ORDER BY f.effective_date ASC, f.created_at ASC, f.id ASC
        """),
            {"business": business_id, "cancellation_id": cancellation_id},
        )
        .mappings()
        .all()
    )
    if is_latest and rows:
        allocated = allocate_flow_settled(db, business_id, rows)
        return [_flow_view(r, allocated.get(r["id"], 0)) for r in rows]
    return [_flow_view(r) for r in rows]


def list_cancellation_flows(db: Connection, business_id: UUID) -> list[CancellationFlowView]:
    rows = (
        db.execute(
            text("""
            WITH latest AS (
                SELECT DISTINCT ON (order_id) id, order_id, revision
                FROM mobile.order_cancellation
                WHERE business_id = :business
                ORDER BY order_id, revision DESC
            )
            SELECT f.id, f.business_id, f.cancellation_id, l.order_id, l.revision, f.kind,
                   f.amount_minor, f.effective_date, f.certainty, f.note,
                   f.created_by, f.created_at,
                   0 AS settled_minor
            FROM mobile.order_cancellation_flow AS f
            JOIN latest AS l ON l.id = f.cancellation_id
            WHERE f.business_id = :business
            ORDER BY f.effective_date ASC, f.created_at ASC, f.id ASC
        """),
            {"business": business_id},
        )
        .mappings()
        .all()
    )
    if not rows:
        return []
    allocated = allocate_flow_settled(db, business_id, rows)
    return [_flow_view(r, allocated.get(r["id"], 0)) for r in rows]


def list_order_cancellations(
    db: Connection, business_id: UUID, order_id: UUID
) -> list[OrderCancellationView]:
    order_row = (
        db.execute(
            text("""
            SELECT version FROM mobile.order_draft
            WHERE business_id = :business AND id = :order
        """),
            {"business": business_id, "order": order_id},
        )
        .mappings()
        .one_or_none()
    )
    if order_row is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order is unavailable in this business.")
    fin_rev = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business"),
        {"business": business_id},
    ).scalar_one()
    rows = (
        db.execute(
            text("""
            SELECT id, business_id, order_id, revision, corrects_cancellation_id,
                   cancellation_date, evidence, correction_reason, advance_outcome,
                   unrecovered_spend, written_off_amount_minor, recorded_by, recorded_at
            FROM mobile.order_cancellation
            WHERE business_id = :business AND order_id = :order
            ORDER BY revision DESC
        """),
            {"business": business_id, "order": order_id},
        )
        .mappings()
        .all()
    )
    return [
        _load_cancellation_view(
            db,
            business_id,
            row,
            financial_revision=fin_rev,
            order_version=order_row["version"],
            is_latest=(idx == 0),
        )
        for idx, row in enumerate(rows)
    ]


def _recover_cancellation_command(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    digest: bytes,
    fin_rev: int,
) -> OrderCancellationView | None:
    prior = (
        db.execute(
            text("""
            SELECT id, business_id, order_id, revision, corrects_cancellation_id,
                   cancellation_date, evidence, correction_reason, advance_outcome,
                   unrecovered_spend, written_off_amount_minor, recorded_by,
                   recorded_at, request_digest
            FROM mobile.order_cancellation
            WHERE business_id = :business AND recorded_by = :actor AND command_key = :key
        """),
            {"business": business_id, "actor": actor_id, "key": key},
        )
        .mappings()
        .one_or_none()
    )
    if prior is None:
        return None
    if bytes(prior["request_digest"]) != digest:
        raise ApiError(
            409, "IDEMPOTENCY_CONFLICT", "This key was used for another cancellation."
        )
    order_ver = db.execute(
        text("SELECT version FROM mobile.order_draft WHERE business_id = :b AND id = :o"),
        {"b": business_id, "o": prior["order_id"]},
    ).scalar_one()
    has_successor = db.execute(
        text("""
        SELECT 1 FROM mobile.order_cancellation
        WHERE business_id = :b AND corrects_cancellation_id = :cid
        LIMIT 1
    """),
        {"b": business_id, "cid": prior["id"]},
    ).scalar_one_or_none()
    return _load_cancellation_view(
        db,
        business_id,
        prior,
        financial_revision=fin_rev,
        order_version=order_ver,
        is_latest=(has_successor is None),
    )


def _lock_accepted_order(
    db: Connection,
    business_id: UUID,
    order_id: UUID,
    *,
    expected_version: int,
    expected_financial_revision: int,
    fin_rev: int,
) -> RowMapping:
    order_row = (
        db.execute(
            text("""
            SELECT id, status, version, order_date
            FROM mobile.order_draft
            WHERE business_id = :business AND id = :order
            FOR UPDATE
        """),
            {"business": business_id, "order": order_id},
        )
        .mappings()
        .one_or_none()
    )
    if order_row is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order is unavailable in this business.")
    if order_row["status"] != "accepted":
        raise ApiError(409, "ORDER_NOT_ACCEPTED", "Only accepted orders can be cancelled.")
    if expected_version != order_row["version"] or expected_financial_revision != fin_rev:
        raise ApiError(
            409,
            "STALE_ORDER",
            "Order or cash state changed; refresh before recording cancellation.",
        )
    return order_row


def _validate_cancellation_inputs(
    db: Connection,
    business_id: UUID,
    order_id: UUID,
    order_date,
    body: RecordOrderCancellation,
) -> list[tuple[UUID, str]]:
    validate_actual_cash_date(body.cancellation_date, today=cash_reference_date())
    if body.cancellation_date < order_date:
        raise ApiError(
            422,
            "CANCELLATION_BEFORE_ORDER",
            "Cancellation date cannot precede the order date.",
        )
    for fl in body.flows:
        if fl.effective_date < body.cancellation_date:
            raise ApiError(
                422,
                "CANCELLATION_FLOW_BEFORE_CANCELLATION",
                "Cancellation flow date cannot precede the cancellation date.",
            )

    ob_rows = (
        db.execute(
            text("""
            SELECT o.id, o.direction, o.amount_minor, o.event_date,
                   COALESCE((
                       SELECT SUM(s.delta_minor)
                       FROM mobile.settlement AS s
                       WHERE s.business_id = o.business_id AND s.obligation_id = o.id
                   ), 0) AS settled_minor
            FROM mobile.obligation AS o
            WHERE o.business_id = :business AND o.accepted_order_id = :order
              AND o.voided_at IS NULL
              AND NOT EXISTS (
                  SELECT FROM mobile.obligation AS successor
                  WHERE successor.business_id = o.business_id
                    AND successor.corrects_obligation_id = o.id
              )
            ORDER BY o.direction ASC, o.id ASC
        """),
            {"business": business_id, "order": order_id},
        )
        .mappings()
        .all()
    )

    cost_map: dict[UUID, str] = {}
    for item in body.cost_statuses:
        if item.obligation_id in cost_map:
            raise ApiError(422, "DUPLICATE_COST_STATUS", "Duplicate obligation in cost_statuses.")
        cost_map[item.obligation_id] = item.status

    ob_by_id = {r["id"]: r for r in ob_rows}
    for ob_id in cost_map:
        if ob_id not in ob_by_id or ob_by_id[ob_id]["direction"] != "out":
            raise ApiError(
                422,
                "INVALID_COST_STATUS",
                "cost_statuses may only reference supplier payables of this accepted order.",
            )

    resolved_statuses: list[tuple[UUID, str]] = []
    for ob in ob_rows:
        remaining = max(0, int(ob["amount_minor"]) - int(ob["settled_minor"]))
        if ob["direction"] == "in":
            resolved_statuses.append((ob["id"], "settled" if remaining == 0 else "unpaid"))
        else:
            if remaining == 0:
                if cost_map.get(ob["id"]) == "avoided":
                    raise ApiError(
                        409,
                        "COST_ALREADY_SETTLED",
                        "An already-settled supplier payable cannot be marked avoided.",
                    )
                resolved_statuses.append((ob["id"], "settled"))
            else:
                chosen = cost_map.get(ob["id"])
                if chosen is None:
                    raise ApiError(
                        422,
                        "CANCELLATION_COST_STATUS_REQUIRED",
                        "Specify whether each unpaid supplier payable is committed or avoided.",
                    )
                resolved_statuses.append((ob["id"], chosen))
    return resolved_statuses


def _insert_cancellation_revision(
    db: Connection,
    *,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    order_id: UUID,
    revision: int,
    corrects_cancellation_id: UUID | None,
    correction_reason: str | None,
    audit_action: str,
    digest: bytes,
    body: RecordOrderCancellation,
    resolved_statuses: list[tuple[UUID, str]],
) -> OrderCancellationView:
    advance_outcome = (
        "refunded" if any(f.kind == "advance_refund" for f in body.flows) else "retained"
    )
    cancellation_id = uuid4()
    written_off = (
        int(body.written_off_amount_minor)
        if body.written_off_amount_minor is not None
        else None
    )
    inserted = (
        db.execute(
            text("""
            INSERT INTO mobile.order_cancellation (
                id, business_id, order_id, revision, corrects_cancellation_id,
                cancellation_date, evidence, correction_reason, advance_outcome,
                unrecovered_spend, written_off_amount_minor, recorded_by,
                command_key, request_digest
            ) VALUES (
                :id, :business, :order, :revision, :corrects_cancellation_id,
                :cancellation_date, :evidence, :correction_reason, :advance_outcome,
                :unrecovered_spend, :written_off_amount_minor, :actor,
                :key, :digest
            )
            RETURNING id, business_id, order_id, revision, corrects_cancellation_id,
                      cancellation_date, evidence, correction_reason, advance_outcome,
                      unrecovered_spend, written_off_amount_minor, recorded_by, recorded_at
        """),
            {
                "id": cancellation_id,
                "business": business_id,
                "order": order_id,
                "revision": revision,
                "corrects_cancellation_id": corrects_cancellation_id,
                "cancellation_date": body.cancellation_date,
                "evidence": body.evidence,
                "correction_reason": correction_reason,
                "advance_outcome": advance_outcome,
                "unrecovered_spend": body.unrecovered_spend,
                "written_off_amount_minor": written_off,
                "actor": actor_id,
                "key": key,
                "digest": digest,
            },
        )
        .mappings()
        .one()
    )

    for fl in body.flows:
        db.execute(
            text("""
            INSERT INTO mobile.order_cancellation_flow (
                id, business_id, cancellation_id, kind, amount_minor,
                effective_date, certainty, note, created_by
            ) VALUES (
                :id, :business, :cancellation_id, :kind, :amount_minor,
                :effective_date, :certainty, :note, :created_by
            )
        """),
            {
                "id": uuid4(),
                "business": business_id,
                "cancellation_id": cancellation_id,
                "kind": fl.kind,
                "amount_minor": int(fl.amount_minor),
                "effective_date": fl.effective_date,
                "certainty": fl.certainty,
                "note": fl.note,
                "created_by": actor_id,
            },
        )

    for ob_id, st in resolved_statuses:
        db.execute(
            text("""
            INSERT INTO mobile.order_cancellation_status (
                business_id, cancellation_id, obligation_id, status
            ) VALUES (:business, :cancellation_id, :obligation_id, :status)
        """),
            {
                "business": business_id,
                "cancellation_id": cancellation_id,
                "obligation_id": ob_id,
                "status": st,
            },
        )

    new_order_ver = db.execute(
        text("""
        UPDATE mobile.order_draft
        SET version = version + 1
        WHERE business_id = :business AND id = :order
        RETURNING version
    """),
        {"business": business_id, "order": order_id},
    ).scalar_one()

    new_fin_rev = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business"),
        {"business": business_id},
    ).scalar_one()

    db.execute(
        text("""
        INSERT INTO mobile.audit_log (id, business_id, actor_id, action, order_id, payload)
        VALUES (:audit_id, :business, :actor, :action, :order,
                jsonb_build_object(
                    'cancellation_id', CAST(:cancellation_id AS uuid),
                    'revision', CAST(:revision AS integer),
                    'corrects_cancellation_id', CAST(:corrects_id AS uuid),
                    'cancellation_date', CAST(:cancellation_date AS text),
                    'evidence', CAST(:evidence AS text),
                    'correction_reason', CAST(:correction_reason AS text)
                ))
    """),
        {
            "audit_id": uuid4(),
            "business": business_id,
            "actor": actor_id,
            "action": audit_action,
            "order": order_id,
            "cancellation_id": cancellation_id,
            "revision": revision,
            "corrects_id": corrects_cancellation_id,
            "cancellation_date": body.cancellation_date.isoformat(),
            "evidence": body.evidence,
            "correction_reason": correction_reason,
        },
    )

    return _load_cancellation_view(
        db,
        business_id,
        inserted,
        financial_revision=new_fin_rev,
        order_version=new_order_ver,
        is_latest=True,
    )


def record_order_cancellation(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    order_id: UUID,
    body: RecordOrderCancellation,
) -> OrderCancellationView:
    digest = _digest(
        {
            "op": "record_order_cancellation",
            "order_id": str(order_id),
            **body.model_dump(mode="json"),
        }
    )
    # Serialize with settlements, cheques, and order commands on this business.
    fin_rev = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business_id},
    ).scalar_one()

    recovered = _recover_cancellation_command(db, business_id, actor_id, key, digest, fin_rev)
    if recovered is not None:
        return recovered

    order_row = _lock_accepted_order(
        db,
        business_id,
        order_id,
        expected_version=body.expected_version,
        expected_financial_revision=body.expected_financial_revision,
        fin_rev=fin_rev,
    )

    existing_order_cancel = db.execute(
        text("""
        SELECT 1 FROM mobile.order_cancellation
        WHERE business_id = :business AND order_id = :order
        LIMIT 1
    """),
        {"business": business_id, "order": order_id},
    ).scalar_one_or_none()
    if existing_order_cancel is not None:
        raise ApiError(
            409, "ORDER_ALREADY_CANCELLED", "This order already has a recorded cancellation."
        )

    resolved_statuses = _validate_cancellation_inputs(
        db, business_id, order_id, order_row["order_date"], body
    )
    return _insert_cancellation_revision(
        db,
        business_id=business_id,
        actor_id=actor_id,
        key=key,
        order_id=order_id,
        revision=1,
        corrects_cancellation_id=None,
        correction_reason=None,
        audit_action="record_order_cancellation",
        digest=digest,
        body=body,
        resolved_statuses=resolved_statuses,
    )


def correct_order_cancellation(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    order_id: UUID,
    cancellation_id: UUID,
    body: CorrectOrderCancellation,
) -> OrderCancellationView:
    digest = _digest(
        {
            "op": "correct_order_cancellation",
            "order_id": str(order_id),
            "cancellation_id": str(cancellation_id),
            **body.model_dump(mode="json"),
        }
    )
    fin_rev = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business_id},
    ).scalar_one()

    recovered = _recover_cancellation_command(db, business_id, actor_id, key, digest, fin_rev)
    if recovered is not None:
        return recovered

    order_row = _lock_accepted_order(
        db,
        business_id,
        order_id,
        expected_version=body.expected_version,
        expected_financial_revision=body.expected_financial_revision,
        fin_rev=fin_rev,
    )

    target = (
        db.execute(
            text("""
            SELECT id, revision
            FROM mobile.order_cancellation
            WHERE business_id = :business AND order_id = :order AND id = :cid
        """),
            {"business": business_id, "order": order_id, "cid": cancellation_id},
        )
        .mappings()
        .one_or_none()
    )
    if target is None:
        raise ApiError(404, "CANCELLATION_NOT_FOUND", "Cancellation revision not found.")

    superseded = db.execute(
        text("""
        SELECT 1 FROM mobile.order_cancellation
        WHERE business_id = :business AND order_id = :order AND revision > :rev
        LIMIT 1
    """),
        {"business": business_id, "order": order_id, "rev": target["revision"]},
    ).scalar_one_or_none()
    if superseded is not None:
        raise ApiError(
            409,
            "CANCELLATION_SUPERSEDED",
            "This cancellation revision has already been corrected; refresh before correcting.",
        )

    resolved_statuses = _validate_cancellation_inputs(
        db, business_id, order_id, order_row["order_date"], body
    )

    # Validate against all active cash postings linked to this order's cancellation flows.
    posted_by_kind: dict[str, int] = {}
    for posting in _active_flow_postings(db, business_id, [order_id]):
        kind = posting["kind"]
        posted_by_kind[kind] = posted_by_kind.get(kind, 0) + int(posting["total_minor"])
    new_totals: dict[str, int] = {}
    for fl in body.flows:
        new_totals[fl.kind] = new_totals.get(fl.kind, 0) + int(fl.amount_minor)
    for kind in FLOW_DIRECTIONS:
        posted = posted_by_kind.get(kind, 0)
        if new_totals.get(kind, 0) < posted:
            raise ApiError(
                409,
                "CANCELLATION_CONFLICTS_WITH_CASH",
                f"Cannot reduce {kind} below already recorded cash ({posted}).",
            )

    earliest_posting_date = db.execute(
        text("""
        SELECT MIN(p.effective_date)
        FROM mobile.cash_posting AS p
        JOIN mobile.order_cancellation_flow AS f
          ON f.business_id = p.business_id AND f.id = p.cancellation_flow_id
        JOIN mobile.order_cancellation AS c
          ON c.business_id = f.business_id AND c.id = f.cancellation_id
        WHERE p.business_id = :business
          AND c.order_id = :order
          AND p.corrects_posting_id IS NULL
          AND NOT EXISTS (
              SELECT FROM mobile.cash_posting AS rev
              WHERE rev.business_id = p.business_id
                AND rev.corrects_posting_id = p.id
          )
    """),
        {"business": business_id, "order": order_id},
    ).scalar_one_or_none()
    if earliest_posting_date is not None and body.cancellation_date > earliest_posting_date:
        raise ApiError(
            409,
            "CANCELLATION_CONFLICTS_WITH_CASH",
            "Cancellation date cannot be moved after an already recorded cash movement.",
        )

    return _insert_cancellation_revision(
        db,
        business_id=business_id,
        actor_id=actor_id,
        key=key,
        order_id=order_id,
        revision=int(target["revision"]) + 1,
        corrects_cancellation_id=target["id"],
        correction_reason=body.reason,
        audit_action="correct_order_cancellation",
        digest=digest,
        body=body,
        resolved_statuses=resolved_statuses,
    )


def _load_single_flow_view(
    db: Connection, business_id: UUID, flow_id: UUID
) -> CancellationFlowView:
    row = (
        db.execute(
            text("""
            SELECT f.id, f.business_id, f.cancellation_id, c.order_id, c.revision, f.kind,
                   f.amount_minor, f.effective_date, f.certainty, f.note,
                   f.created_by, f.created_at, 0 AS settled_minor
            FROM mobile.order_cancellation_flow AS f
            JOIN mobile.order_cancellation AS c
              ON c.business_id = f.business_id AND c.id = f.cancellation_id
            WHERE f.business_id = :business AND f.id = :flow_id
        """),
            {"business": business_id, "flow_id": flow_id},
        )
        .mappings()
        .one()
    )
    sibling_rows = (
        db.execute(
            text("""
            SELECT f.id, c.order_id, c.revision, f.kind, f.amount_minor
            FROM mobile.order_cancellation_flow AS f
            JOIN mobile.order_cancellation AS c
              ON c.business_id = f.business_id AND c.id = f.cancellation_id
            WHERE f.business_id = :business AND f.cancellation_id = :cid
            ORDER BY f.effective_date ASC, f.created_at ASC, f.id ASC
        """),
            {"business": business_id, "cid": row["cancellation_id"]},
        )
        .mappings()
        .all()
    )
    allocated = allocate_flow_settled(db, business_id, sibling_rows)
    return _flow_view(row, allocated.get(flow_id, 0))


def record_cancellation_flow_posting(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    flow_id: UUID,
    body: RecordCancellationFlowPosting,
) -> CancellationFlowPostingReceiptView:
    digest = _digest(
        {
            "op": "record_cancellation_flow_posting",
            "flow_id": str(flow_id),
            **body.model_dump(mode="json"),
        }
    )
    fin_rev = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business_id},
    ).scalar_one()

    existing = recover_cash_posting(db, business_id, actor_id, key, digest)
    if existing is not None:
        return CancellationFlowPostingReceiptView(
            flow=_load_single_flow_view(db, business_id, flow_id),
            cash_posting=_posting_view(existing),
            financial_revision=fin_rev,
        )

    validate_actual_cash_date(body.effective_date, today=cash_reference_date())

    flow_row = (
        db.execute(
            text("""
            SELECT f.id, f.cancellation_id, f.kind, f.amount_minor,
                   c.order_id, c.cancellation_date
            FROM mobile.order_cancellation_flow AS f
            JOIN mobile.order_cancellation AS c
              ON c.business_id = f.business_id AND c.id = f.cancellation_id
            WHERE f.business_id = :business AND f.id = :flow_id
        """),
            {"business": business_id, "flow_id": flow_id},
        )
        .mappings()
        .one_or_none()
    )
    if flow_row is None:
        raise ApiError(404, "CANCELLATION_FLOW_NOT_FOUND", "Cancellation flow is unavailable.")
    superseded = db.execute(
        text("""
        SELECT 1 FROM mobile.order_cancellation
        WHERE business_id = :business AND corrects_cancellation_id = :cid
        LIMIT 1
    """),
        {"business": business_id, "cid": flow_row["cancellation_id"]},
    ).scalar_one_or_none()
    if superseded is not None:
        raise ApiError(
            409,
            "CANCELLATION_SUPERSEDED",
            "This cancellation revision has been corrected; post against the latest revision.",
        )
    if body.effective_date < flow_row["cancellation_date"]:
        raise ApiError(
            422,
            "CANCELLATION_FLOW_BEFORE_CANCELLATION",
            "Cash movement date cannot precede the cancellation date.",
        )

    sibling_rows = (
        db.execute(
            text("""
            SELECT f.id, c.order_id, c.revision, f.kind, f.amount_minor
            FROM mobile.order_cancellation_flow AS f
            JOIN mobile.order_cancellation AS c
              ON c.business_id = f.business_id AND c.id = f.cancellation_id
            WHERE f.business_id = :business AND f.cancellation_id = :cid
            ORDER BY f.effective_date ASC, f.created_at ASC, f.id ASC
        """),
            {"business": business_id, "cid": flow_row["cancellation_id"]},
        )
        .mappings()
        .all()
    )
    allocated = allocate_flow_settled(db, business_id, sibling_rows)
    settled_minor = allocated.get(flow_id, 0)
    amount = int(body.amount_minor)
    remaining = max(0, int(flow_row["amount_minor"]) - settled_minor)
    if amount > remaining:
        raise ApiError(
            409,
            "OVER_ALLOCATION",
            "Cannot post more than the remaining cancellation flow amount.",
        )

    if flow_row["kind"] == "advance_refund":
        received_evidence = int(
            db.execute(
                text("""
                SELECT COALESCE(SUM(s.delta_minor), 0)
                FROM mobile.settlement AS s
                JOIN mobile.obligation AS o
                  ON o.business_id = s.business_id AND o.id = s.obligation_id
                WHERE o.business_id = :business
                  AND o.accepted_order_id = :order_id
                  AND o.direction = 'in'
                  AND s.effective_date <= :effective_date
            """),
                {"business": business_id, "order_id": flow_row["order_id"],
                 "effective_date": body.effective_date},
            ).scalar_one()
        )
        already_refunded = int(
            db.execute(
                text("""
                SELECT COALESCE(SUM(p.amount_minor), 0)
                FROM mobile.cash_posting AS p
                JOIN mobile.order_cancellation_flow AS f
                  ON f.business_id = p.business_id AND f.id = p.cancellation_flow_id
                JOIN mobile.order_cancellation AS c
                  ON c.business_id = f.business_id AND c.id = f.cancellation_id
                WHERE p.business_id = :business
                  AND c.order_id = :order_id
                  AND f.kind = 'advance_refund'
                  AND p.corrects_posting_id IS NULL
                  AND NOT EXISTS (
                      SELECT FROM mobile.cash_posting AS rev
                      WHERE rev.business_id = p.business_id
                        AND rev.corrects_posting_id = p.id
                  )
            """),
                {"business": business_id, "order_id": flow_row["order_id"]},
            ).scalar_one()
        )
        if already_refunded + amount > received_evidence:
            raise ApiError(
                409,
                "REFUND_EXCEEDS_RECEIPT_EVIDENCE",
                "Refund exceeds recorded receipt evidence for this order.",
            )

    posting = _insert_cash_posting(
        db,
        business_id=business_id,
        kind="cancellation_flow",
        direction=FLOW_DIRECTIONS[flow_row["kind"]],
        amount_minor=amount,
        effective_date=body.effective_date,
        reference=body.reference,
        note=body.note,
        corrects_posting_id=None,
        correction_reason=None,
        actor_id=actor_id,
        command_key=key,
        request_digest=digest,
        cancellation_flow_id=flow_id,
    )
    new_fin_rev = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business"),
        {"business": business_id},
    ).scalar_one()
    db.execute(
        text("""
        INSERT INTO mobile.audit_log (id, business_id, actor_id, action, order_id, payload)
        VALUES (:audit_id, :business, :actor, 'record_cancellation_flow_posting', :order_id,
                jsonb_build_object(
                    'flow_id', CAST(:flow_id AS uuid),
                    'cash_posting_id', CAST(:posting_id AS uuid),
                    'amount_minor', CAST(:amount_minor AS text),
                    'effective_date', CAST(:effective_date AS text)
                ))
    """),
        {
            "audit_id": uuid4(),
            "business": business_id,
            "actor": actor_id,
            "order_id": flow_row["order_id"],
            "flow_id": flow_id,
            "posting_id": posting["id"],
            "amount_minor": str(amount),
            "effective_date": body.effective_date.isoformat(),
        },
    )
    return CancellationFlowPostingReceiptView(
        flow=_load_single_flow_view(db, business_id, flow_id),
        cash_posting=_posting_view(posting),
        financial_revision=new_fin_rev,
    )
