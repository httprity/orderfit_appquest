import json
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import Connection, RowMapping, text

from orderfit_mobile.contracts.cancellations import (
    CancellationObligationStatusView,
    OrderCancellationView,
    PendingCancellationChequeView,
    RecordOrderCancellation,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.obligation_forecast import (
    cash_reference_date,
    validate_actual_cash_date,
)


def _digest(payload: dict) -> bytes:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return sha256(raw).digest()


def _load_cancellation_view(
    db: Connection,
    business_id: UUID,
    row: RowMapping,
    *,
    financial_revision: int,
    order_version: int,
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
        recorded_by=row["recorded_by"],
        recorded_at=row["recorded_at"],
        financial_revision=financial_revision,
        order_version=order_version,
    )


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
            SELECT id, business_id, order_id, revision, cancellation_date, evidence,
                   correction_reason, advance_outcome, unrecovered_spend,
                   written_off_amount_minor, recorded_by, recorded_at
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
        )
        for row in rows
    ]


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

    prior = (
        db.execute(
            text("""
            SELECT id, business_id, order_id, revision, cancellation_date, evidence,
                   correction_reason, advance_outcome, unrecovered_spend,
                   written_off_amount_minor, recorded_by, recorded_at, request_digest
            FROM mobile.order_cancellation
            WHERE business_id = :business AND recorded_by = :actor AND command_key = :key
        """),
            {"business": business_id, "actor": actor_id, "key": key},
        )
        .mappings()
        .one_or_none()
    )
    if prior is not None:
        if bytes(prior["request_digest"]) != digest:
            raise ApiError(
                409, "IDEMPOTENCY_CONFLICT", "This key was used for another cancellation."
            )
        order_ver = db.execute(
            text("SELECT version FROM mobile.order_draft WHERE business_id = :b AND id = :o"),
            {"b": business_id, "o": prior["order_id"]},
        ).scalar_one()
        return _load_cancellation_view(
            db,
            business_id,
            prior,
            financial_revision=fin_rev,
            order_version=order_ver,
        )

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
    if (
        body.expected_version != order_row["version"]
        or body.expected_financial_revision != fin_rev
    ):
        raise ApiError(
            409,
            "STALE_ORDER",
            "Order or cash state changed; refresh before recording cancellation.",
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

    validate_actual_cash_date(body.cancellation_date, today=cash_reference_date())
    if body.cancellation_date < order_row["order_date"]:
        raise ApiError(
            422,
            "CANCELLATION_BEFORE_ORDER",
            "Cancellation date cannot precede the order date.",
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
                id, business_id, order_id, revision, cancellation_date, evidence,
                advance_outcome, unrecovered_spend, written_off_amount_minor,
                recorded_by, command_key, request_digest
            ) VALUES (
                :id, :business, :order, 1, :cancellation_date, :evidence,
                'retained', :unrecovered_spend, :written_off_amount_minor,
                :actor, :key, :digest
            )
            RETURNING id, business_id, order_id, revision, cancellation_date, evidence,
                      correction_reason, advance_outcome, unrecovered_spend,
                      written_off_amount_minor, recorded_by, recorded_at
        """),
            {
                "id": cancellation_id,
                "business": business_id,
                "order": order_id,
                "cancellation_date": body.cancellation_date,
                "evidence": body.evidence,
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
        VALUES (:audit_id, :business, :actor, 'record_order_cancellation', :order,
                jsonb_build_object(
                    'cancellation_id', CAST(:cancellation_id AS uuid),
                    'revision', 1,
                    'cancellation_date', CAST(:cancellation_date AS text),
                    'evidence', CAST(:evidence AS text)
                ))
    """),
        {
            "audit_id": uuid4(),
            "business": business_id,
            "actor": actor_id,
            "order": order_id,
            "cancellation_id": cancellation_id,
            "cancellation_date": body.cancellation_date.isoformat(),
            "evidence": body.evidence,
        },
    )

    return _load_cancellation_view(
        db,
        business_id,
        inserted,
        financial_revision=new_fin_rev,
        order_version=new_order_ver,
    )
