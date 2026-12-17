import json
from datetime import date
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import Connection, RowMapping, text

from orderfit_mobile.contracts.settlements import (
    CashPostingPage,
    CashPostingSearchView,
    CashPostingView,
    CorrectSettlement,
    ObligationSummaryPage,
    ObligationSummaryView,
    RecordSettlement,
    RecordUnallocatedCash,
    SettlementReceiptView,
    SettlementView,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.obligation_forecast import (
    LATEST_OBLIGATION_DATE,
    cash_reference_date,
    obligation_forecast,
    validate_actual_cash_date,
)
from orderfit_mobile.services.search import PAGE_SIZE, search_pattern

_SETTLEMENT_LIST_QUERY = """
    SELECT s.id, s.business_id, s.obligation_id, s.cash_posting_id, s.delta_minor,
           s.effective_date, s.corrects_settlement_id, s.reason, s.created_by, s.created_at,
           p.kind AS cash_posting_kind
    FROM mobile.settlement s
    JOIN mobile.cash_posting p ON p.business_id = s.business_id AND p.id = s.cash_posting_id
"""

_POSTING_RECONCILIATION = """
    CASE WHEN p.replacement_cheque_id IS NOT NULL
         THEN p.amount_minor - COALESCE(s.delta_minor, 0) END AS reconciliation_minor
"""

_POSTING_SETTLEMENT_JOIN = """
    LEFT JOIN mobile.settlement s
      ON p.replacement_cheque_id IS NOT NULL
     AND s.business_id = p.business_id AND s.cash_posting_id = p.id
"""


def _digest(payload: dict) -> bytes:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return sha256(raw).digest()


def _posting_view(row: RowMapping) -> CashPostingView:
    return CashPostingView(
        id=row["id"],
        business_id=row["business_id"],
        kind=row["kind"],
        direction=row["direction"],
        amount_minor=str(row["amount_minor"]),
        effective_date=row["effective_date"],
        reference=row["reference"],
        note=row["note"],
        corrects_posting_id=row["corrects_posting_id"],
        correction_reason=row["correction_reason"],
        replacement_cheque_id=row.get("replacement_cheque_id"),
        cancellation_flow_id=row.get("cancellation_flow_id"),
        reconciliation_minor=(
            str(row["reconciliation_minor"])
            if row.get("reconciliation_minor") is not None else None
        ),
        created_by=row["created_by"],
        created_at=row["created_at"],
    )


def _settlement_view(row: RowMapping) -> SettlementView:
    return SettlementView(
        id=row["id"],
        business_id=row["business_id"],
        obligation_id=row["obligation_id"],
        cash_posting_id=row["cash_posting_id"],
        cash_posting_kind=row.get("cash_posting_kind"),
        delta_minor=str(row["delta_minor"]),
        effective_date=row["effective_date"],
        corrects_settlement_id=row["corrects_settlement_id"],
        reason=row["reason"],
        created_by=row["created_by"],
        created_at=row["created_at"],
    )


def _load_obligation_summary(
    db: Connection, business_id: UUID, obligation_id: UUID
) -> ObligationSummaryView:
    row = (
        db.execute(
            text("""
            SELECT id, business_id, direction, amount_minor, event_date,
                   description, source, accepted_order_id
            FROM mobile.obligation AS o
            WHERE business_id = :business AND id = :obligation AND voided_at IS NULL
              AND NOT EXISTS (
                SELECT FROM mobile.obligation AS successor
                WHERE successor.business_id = o.business_id
                  AND successor.corrects_obligation_id = o.id
              )
        """),
            {"business": business_id, "obligation": obligation_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "OBLIGATION_NOT_FOUND", "Obligation is unavailable in this business.")
    settlement_rows = (
        db.execute(
            text(f"""
            {_SETTLEMENT_LIST_QUERY}
            WHERE s.business_id = :business AND s.obligation_id = :obligation
            ORDER BY s.effective_date, s.created_at, s.id
        """),
            {"business": business_id, "obligation": obligation_id},
        )
        .mappings()
        .all()
    )
    cancel_status_row = None
    if row["accepted_order_id"] is not None:
        cancel_status_row = (
            db.execute(
                text("""
                SELECT cs.status
                FROM mobile.order_cancellation AS c
                JOIN mobile.order_cancellation_status AS cs
                  ON cs.business_id = c.business_id AND cs.cancellation_id = c.id
                WHERE c.business_id = :business
                  AND c.order_id = :order_id
                  AND cs.obligation_id = :obligation
                ORDER BY c.revision DESC
                LIMIT 1
            """),
                {
                    "business": business_id,
                    "order_id": row["accepted_order_id"],
                    "obligation": obligation_id,
                },
            )
            .mappings()
            .one_or_none()
        )
    return _build_obligation_summary(
        row, settlement_rows, cancel_status_row["status"] if cancel_status_row else None
    )


def _build_obligation_summary(
    row: RowMapping,
    settlement_rows: list[RowMapping],
    raw_cancel_status: str | None = None,
) -> ObligationSummaryView:
    original = int(row["amount_minor"])
    settled = sum(int(s["delta_minor"]) for s in settlement_rows)
    unsettled = max(0, original - settled)
    cancelled_minor = 0
    cancellation_status = None
    if raw_cancel_status == "unpaid" and unsettled > 0:
        cancelled_minor = unsettled
        remaining = 0
        status = "cancelled"
        cancellation_status = "cancelled"
    elif raw_cancel_status == "avoided" and unsettled > 0:
        cancelled_minor = unsettled
        remaining = 0
        status = "avoided"
        cancellation_status = "avoided"
    else:
        remaining = unsettled
        if raw_cancel_status == "committed":
            cancellation_status = "committed"
        if settled <= 0:
            status = "open"
        elif remaining == 0:
            status = "settled"
        else:
            status = "partial"
    return ObligationSummaryView(
        id=row["id"],
        business_id=row["business_id"],
        direction=row["direction"],
        original_amount_minor=str(original),
        settled_minor=str(settled),
        remaining_minor=str(remaining),
        due_date=row["event_date"],
        description=row["description"],
        source=row["source"],
        accepted_order_id=row["accepted_order_id"],
        status=status,
        cancelled_minor=str(cancelled_minor),
        cancellation_status=cancellation_status,
        settlements=[_settlement_view(s) for s in settlement_rows],
    )


def list_obligations(db: Connection, business_id: UUID) -> list[ObligationSummaryView]:
    obligation_rows = (
        db.execute(
            text(f"""
            SELECT o.id, o.business_id, o.direction, o.amount_minor, o.event_date,
                   o.description, o.source, o.accepted_order_id,
                   dates.revision AS date_revision, dates.expected_date
            FROM mobile.obligation AS o
            {LATEST_OBLIGATION_DATE}
            WHERE o.business_id = :business AND o.voided_at IS NULL
              AND NOT EXISTS (
                SELECT FROM mobile.obligation AS successor
                WHERE successor.business_id = o.business_id
                  AND successor.corrects_obligation_id = o.id
              )
            ORDER BY event_date ASC, id ASC
        """),
            {"business": business_id},
        )
        .mappings()
        .all()
    )
    settlement_rows = (
        db.execute(
            text(f"""
            {_SETTLEMENT_LIST_QUERY}
            WHERE s.business_id = :business
            ORDER BY s.effective_date, s.created_at, s.id
        """),
            {"business": business_id},
        )
        .mappings()
        .all()
    )
    cancel_rows = (
        db.execute(
            text("""
            SELECT DISTINCT ON (c.order_id, cs.obligation_id)
                   cs.obligation_id, cs.status
            FROM mobile.order_cancellation AS c
            JOIN mobile.order_cancellation_status AS cs
              ON cs.business_id = c.business_id AND cs.cancellation_id = c.id
            WHERE c.business_id = :business
            ORDER BY c.order_id, cs.obligation_id, c.revision DESC
        """),
            {"business": business_id},
        )
        .mappings()
        .all()
    )
    cancel_by_obligation = {r["obligation_id"]: r["status"] for r in cancel_rows}
    by_obligation: dict[UUID, list[RowMapping]] = {}
    for row in settlement_rows:
        by_obligation.setdefault(row["obligation_id"], []).append(row)
    reference = cash_reference_date()
    summaries = []
    for row in obligation_rows:
        summary = _build_obligation_summary(
            row,
            by_obligation.get(row["id"], []),
            cancel_by_obligation.get(row["id"]),
        )
        summary.date_revision = row["date_revision"] or 0
        summary.expected_date = row["expected_date"]
        if summary.status not in {"settled", "cancelled", "avoided"}:
            summary.forecast_reference_date = reference
            summary.forecast_date, summary.forecast_status = obligation_forecast(
                reference, summary.due_date, summary.expected_date, summary.direction
            )
        summaries.append(summary)
    return summaries


def search_obligations(
    db: Connection,
    business_id: UUID,
    cursor: UUID | None,
    order_id: UUID | None = None,
) -> ObligationSummaryPage:
    boundary = ""
    params = {
        "business": business_id,
        "order_id": order_id,
        "limit": PAGE_SIZE + 1,
    }
    if cursor is not None:
        boundary = """
            AND (o.event_date, o.id) > (
                SELECT event_date, id FROM mobile.obligation
                WHERE business_id = :business AND id = :cursor AND voided_at IS NULL
                  AND (CAST(:order_id AS uuid) IS NULL OR accepted_order_id = :order_id)
            )
        """
        params["cursor"] = cursor
    rows = db.execute(
        text(f"""
            SELECT o.id, o.business_id, o.direction, o.amount_minor, o.event_date,
                   o.description, o.source, o.accepted_order_id,
                   dates.revision AS date_revision, dates.expected_date
            FROM mobile.obligation AS o
            {LATEST_OBLIGATION_DATE}
            WHERE o.business_id = :business AND o.voided_at IS NULL
              AND NOT EXISTS (
                SELECT FROM mobile.obligation AS successor
                WHERE successor.business_id = o.business_id
                  AND successor.corrects_obligation_id = o.id
              )
              AND (CAST(:order_id AS uuid) IS NULL OR o.accepted_order_id = :order_id)
              {boundary}
            ORDER BY o.event_date, o.id
            LIMIT :limit
        """),
        params,
    ).mappings().all()
    if cursor is not None and not rows:
        anchor = db.execute(
            text("""
                SELECT 1 FROM mobile.obligation
                WHERE business_id = :business AND id = :id AND voided_at IS NULL
                  AND (CAST(:order_id AS uuid) IS NULL OR accepted_order_id = :order_id)
            """),
            {"business": business_id, "id": cursor, "order_id": order_id},
        ).scalar_one_or_none()
        if anchor is None:
            raise ApiError(
                404,
                "OBLIGATION_NOT_FOUND",
                "Obligation is unavailable in this business.",
            )
    if not rows:
        return ObligationSummaryPage(items=[], next_cursor=None)

    obligation_ids = [row["id"] for row in rows[:PAGE_SIZE]]
    settlement_rows = (
        db.execute(
            text(f"""
                {_SETTLEMENT_LIST_QUERY}
                WHERE s.business_id = :business AND s.obligation_id = ANY(:obligation_ids)
                ORDER BY s.effective_date, s.created_at, s.id
            """),
            {"business": business_id, "obligation_ids": obligation_ids},
        )
        .mappings()
        .all()
    )
    cancel_rows = (
        db.execute(
            text("""
                SELECT DISTINCT ON (c.order_id, cs.obligation_id)
                       cs.obligation_id, cs.status
                FROM mobile.order_cancellation AS c
                JOIN mobile.order_cancellation_status AS cs
                  ON cs.business_id = c.business_id AND cs.cancellation_id = c.id
                WHERE c.business_id = :business AND cs.obligation_id = ANY(:obligation_ids)
                ORDER BY c.order_id, cs.obligation_id, c.revision DESC
            """),
            {"business": business_id, "obligation_ids": obligation_ids},
        )
        .mappings()
        .all()
    )
    cancel_by_obligation = {row["obligation_id"]: row["status"] for row in cancel_rows}
    by_obligation: dict[UUID, list[RowMapping]] = {}
    for row in settlement_rows:
        by_obligation.setdefault(row["obligation_id"], []).append(row)
    reference = cash_reference_date()
    items = []
    for row in rows[:PAGE_SIZE]:
        summary = _build_obligation_summary(
            row,
            by_obligation.get(row["id"], []),
            cancel_by_obligation.get(row["id"]),
        )
        summary.date_revision = row["date_revision"] or 0
        summary.expected_date = row["expected_date"]
        if summary.status not in {"settled", "cancelled", "avoided"}:
            summary.forecast_reference_date = reference
            summary.forecast_date, summary.forecast_status = obligation_forecast(
                reference, summary.due_date, summary.expected_date, summary.direction
            )
        items.append(summary)
    return ObligationSummaryPage(
        items=items,
        next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None,
    )


def list_cash_postings(db: Connection, business_id: UUID) -> list[CashPostingView]:
    rows = (
        db.execute(
            text(f"""
            SELECT p.*, {_POSTING_RECONCILIATION}
            FROM mobile.cash_posting AS p
            {_POSTING_SETTLEMENT_JOIN}
            WHERE p.business_id = :business
            ORDER BY p.effective_date DESC, p.created_at DESC, p.id DESC
        """),
            {"business": business_id},
        )
        .mappings()
        .all()
    )
    return [_posting_view(row) for row in rows]


def search_cash_postings(
    db: Connection, business_id: UUID, cursor: UUID | None, query: str | None
) -> CashPostingPage:
    boundary = ""
    params = {"business": business_id, "limit": PAGE_SIZE + 1}
    if cursor is not None:
        boundary = """
            AND (effective_date, created_at, id) < (
                SELECT effective_date, created_at, id FROM mobile.cash_posting
                WHERE business_id = :business AND id = :cursor
            )
        """
        params["cursor"] = cursor
    search = ""
    if pattern := search_pattern(query):
        search = """
            AND (normalize(reference) ILIKE :pattern ESCAPE '!'
                 OR normalize(note) ILIKE :pattern ESCAPE '!')
        """
        params["pattern"] = pattern
    rows = db.execute(
        text(f"""
            SELECT p.*, {_POSTING_RECONCILIATION}, EXISTS (
                SELECT FROM mobile.cash_posting r
                WHERE r.business_id = p.business_id AND r.corrects_posting_id = p.id
            ) AS reversed
            FROM (
                SELECT * FROM mobile.cash_posting
                WHERE business_id = :business {boundary} {search}
                ORDER BY effective_date DESC, created_at DESC, id DESC LIMIT :limit
            ) p
            {_POSTING_SETTLEMENT_JOIN}
            ORDER BY p.effective_date DESC, p.created_at DESC, p.id DESC
        """),
        params,
    ).mappings().all()
    if cursor is not None and not rows:
        anchor = db.execute(
            text("SELECT 1 FROM mobile.cash_posting WHERE business_id = :business AND id = :id"),
            {"business": business_id, "id": cursor},
        ).scalar_one_or_none()
        if anchor is None:
            raise ApiError(
                404, "CASH_POSTING_NOT_FOUND", "Cash entry is unavailable in this business."
            )
    items = [
        CashPostingSearchView(**_posting_view(row).model_dump(), reversed=row["reversed"])
        for row in rows[:PAGE_SIZE]
    ]
    return CashPostingPage(items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None)


def _recover_settlement_receipt(
    db: Connection, business_id: UUID, actor_id: UUID, key: UUID, digest: bytes
) -> SettlementReceiptView | None:
    existing = (
        db.execute(
            text("""
            SELECT id, business_id, obligation_id, cash_posting_id, delta_minor,
                   effective_date, corrects_settlement_id, reason, created_by,
                   created_at, request_digest
            FROM mobile.settlement
            WHERE business_id = :business AND created_by = :actor AND command_key = :key
        """),
            {"business": business_id, "actor": actor_id, "key": key},
        )
        .mappings()
        .one_or_none()
    )
    if existing is None:
        recover_cash_posting(db, business_id, actor_id, key, digest)
        return None
    if bytes(existing["request_digest"]) != digest:
        raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This key was used for another settlement.")
    posting = (
        db.execute(
            text("""
            SELECT id, business_id, kind, direction, amount_minor, effective_date,
                   reference, note, corrects_posting_id, correction_reason,
                   created_by, created_at
            FROM mobile.cash_posting
            WHERE business_id = :business AND id = :posting
        """),
            {"business": business_id, "posting": existing["cash_posting_id"]},
        )
        .mappings()
        .one()
    )
    obligation = _load_obligation_summary(db, business_id, existing["obligation_id"])
    return SettlementReceiptView(
        settlement=_settlement_view(existing),
        cash_posting=_posting_view(posting),
        obligation=obligation,
    )


def _insert_cash_posting(
    db: Connection,
    *,
    business_id: UUID,
    kind: str,
    direction: str,
    amount_minor: int,
    effective_date,
    reference: str | None,
    note: str | None,
    corrects_posting_id: UUID | None,
    correction_reason: str | None,
    actor_id: UUID,
    command_key: UUID,
    request_digest: bytes,
    replacement_cheque_id: UUID | None = None,
    cancellation_flow_id: UUID | None = None,
) -> RowMapping:
    return (
        db.execute(
            text("""
            INSERT INTO mobile.cash_posting (
                id, business_id, kind, direction, amount_minor, effective_date,
                reference, note, corrects_posting_id, correction_reason,
                created_by, command_key, request_digest, replacement_cheque_id,
                cancellation_flow_id
            ) VALUES (
                :id, :business, :kind, :direction, :amount, :effective_date,
                :reference, :note, :corrects_posting_id, :correction_reason,
                :actor, :key, :digest, :replacement_cheque_id,
                :cancellation_flow_id
            )
            RETURNING id, business_id, kind, direction, amount_minor, effective_date,
                      reference, note, corrects_posting_id, correction_reason,
                      replacement_cheque_id, cancellation_flow_id,
                      created_by, created_at
        """),
            {
                "id": uuid4(),
                "business": business_id,
                "kind": kind,
                "direction": direction,
                "amount": amount_minor,
                "effective_date": effective_date,
                "reference": reference,
                "note": note,
                "corrects_posting_id": corrects_posting_id,
                "correction_reason": correction_reason,
                "actor": actor_id,
                "key": command_key,
                "digest": request_digest,
                "replacement_cheque_id": replacement_cheque_id,
                "cancellation_flow_id": cancellation_flow_id,
            },
        )
        .mappings()
        .one()
    )


def _ensure_settlement_allowed(
    db: Connection, business_id: UUID, order_id: UUID | None, obligation_id: UUID,
    *, historical_date: date | None = None,
) -> None:
    if order_id is not None:
        cancel_status = db.execute(
            text("""
            SELECT cs.status, c.cancellation_date
            FROM mobile.order_cancellation AS c
            JOIN mobile.order_cancellation_status AS cs
              ON cs.business_id = c.business_id AND cs.cancellation_id = c.id
            WHERE c.business_id = :business
              AND c.order_id = :order_id
              AND cs.obligation_id = :obligation
            ORDER BY c.revision DESC
            LIMIT 1
        """),
            {
                "business": business_id,
                "order_id": order_id,
                "obligation": obligation_id,
            },
        ).mappings().one_or_none()
        if (
            cancel_status is not None
            and cancel_status["status"] in ("unpaid", "avoided")
            and (historical_date is None or historical_date >= cancel_status["cancellation_date"])
        ):
            raise ApiError(
                409,
                "OBLIGATION_CANCELLED",
                "Cannot record a settlement against an extinguished or avoided obligation.",
            )


def record_settlement(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    obligation_id: UUID,
    body: RecordSettlement,
) -> SettlementReceiptView:
    digest = _digest(
        {
            "op": "record_settlement",
            "obligation_id": str(obligation_id),
            **body.model_dump(mode="json"),
        }
    )
    db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business_id},
    ).scalar_one()

    recovered = _recover_settlement_receipt(db, business_id, actor_id, key, digest)
    if recovered is not None:
        return recovered
    validate_actual_cash_date(body.effective_date, today=cash_reference_date())

    ob = (
        db.execute(
            text("""
            SELECT id, direction, amount_minor, accepted_order_id
            FROM mobile.obligation AS o
            WHERE business_id = :business AND id = :obligation AND voided_at IS NULL
              AND NOT EXISTS (
                SELECT FROM mobile.obligation AS successor
                WHERE successor.business_id = o.business_id
                  AND successor.corrects_obligation_id = o.id
              )
        """),
            {"business": business_id, "obligation": obligation_id},
        )
        .mappings()
        .one_or_none()
    )
    if ob is None:
        raise ApiError(404, "OBLIGATION_NOT_FOUND", "Obligation is unavailable in this business.")

    _ensure_settlement_allowed(db, business_id, ob["accepted_order_id"], obligation_id)

    settled = db.execute(
        text("""
            SELECT COALESCE(SUM(delta_minor), 0)
            FROM mobile.settlement
            WHERE business_id = :business AND obligation_id = :obligation
        """),
        {"business": business_id, "obligation": obligation_id},
    ).scalar_one()
    amount = int(body.amount_minor)
    remaining = int(ob["amount_minor"]) - int(settled)
    if amount > remaining:
        raise ApiError(
            409,
            "OVER_ALLOCATION",
            "Settlement exceeds the remaining outstanding principal.",
        )

    posting = _insert_cash_posting(
        db,
        business_id=business_id,
        kind="settlement",
        direction=ob["direction"],
        amount_minor=amount,
        effective_date=body.effective_date,
        reference=body.reference,
        note=body.note,
        corrects_posting_id=None,
        correction_reason=None,
        actor_id=actor_id,
        command_key=key,
        request_digest=digest,
    )
    settlement = (
        db.execute(
            text("""
            INSERT INTO mobile.settlement (
                id, business_id, obligation_id, cash_posting_id, delta_minor,
                effective_date, created_by, command_key, request_digest
            ) VALUES (
                :id, :business, :obligation, :posting, :delta,
                :effective_date, :actor, :key, :digest
            )
            RETURNING id, business_id, obligation_id, cash_posting_id, delta_minor,
                      effective_date, corrects_settlement_id, reason, created_by, created_at
        """),
            {
                "id": uuid4(),
                "business": business_id,
                "obligation": obligation_id,
                "posting": posting["id"],
                "delta": amount,
                "effective_date": body.effective_date,
                "actor": actor_id,
                "key": key,
                "digest": digest,
            },
        )
        .mappings()
        .one()
    )
    db.execute(
        text("""
            INSERT INTO mobile.audit_log (id, business_id, actor_id, action, order_id, payload)
            VALUES (:audit_id, :business, :actor, 'record_settlement', :order_id,
                    jsonb_build_object(
                        'obligation_id', CAST(:obligation AS uuid),
                        'settlement_id', CAST(:settlement AS uuid),
                        'cash_posting_id', CAST(:posting AS uuid),
                        'amount_minor', CAST(:amount AS text)
                    ))
        """),
        {
            "audit_id": uuid4(),
            "business": business_id,
            "actor": actor_id,
            "order_id": ob["accepted_order_id"],
            "obligation": obligation_id,
            "settlement": settlement["id"],
            "posting": posting["id"],
            "amount": str(amount),
        },
    )
    return SettlementReceiptView(
        settlement=_settlement_view(settlement),
        cash_posting=_posting_view(posting),
        obligation=_load_obligation_summary(db, business_id, obligation_id),
    )


def recover_cash_posting(
    db: Connection, business_id: UUID, actor_id: UUID, key: UUID, digest: bytes
) -> RowMapping | None:
    existing = (
        db.execute(
            text("""
            SELECT id, business_id, kind, direction, amount_minor, effective_date,
                   reference, note, corrects_posting_id, correction_reason,
                   created_by, created_at, request_digest
            FROM mobile.cash_posting
            WHERE business_id = :business AND created_by = :actor AND command_key = :key
        """),
            {"business": business_id, "actor": actor_id, "key": key},
        )
        .mappings()
        .one_or_none()
    )
    if existing is not None:
        if bytes(existing["request_digest"]) != digest:
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This key was used for another posting.")
        return existing
    return None


def record_unallocated_cash(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    body: RecordUnallocatedCash,
) -> CashPostingView:
    digest = _digest({"op": "record_unallocated_cash", **body.model_dump(mode="json")})
    db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business_id},
    ).scalar_one()

    existing = recover_cash_posting(db, business_id, actor_id, key, digest)
    if existing is not None:
        return _posting_view(existing)
    validate_actual_cash_date(body.effective_date, today=cash_reference_date())

    posting = _insert_cash_posting(
        db,
        business_id=business_id,
        kind="unallocated",
        direction=body.direction,
        amount_minor=int(body.amount_minor),
        effective_date=body.effective_date,
        reference=body.reference,
        note=body.note,
        corrects_posting_id=None,
        correction_reason=None,
        actor_id=actor_id,
        command_key=key,
        request_digest=digest,
    )
    db.execute(
        text("""
            INSERT INTO mobile.audit_log (id, business_id, actor_id, action, order_id, payload)
            VALUES (:audit_id, :business, :actor, 'record_unallocated_cash', NULL,
                    jsonb_build_object(
                        'cash_posting_id', CAST(:posting AS uuid),
                        'direction', CAST(:direction AS text),
                        'amount_minor', CAST(:amount AS text)
                    ))
        """),
        {
            "audit_id": uuid4(),
            "business": business_id,
            "actor": actor_id,
            "posting": posting["id"],
            "direction": body.direction,
            "amount": body.amount_minor,
        },
    )
    return _posting_view(posting)


def correct_settlement(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    settlement_id: UUID,
    body: CorrectSettlement,
) -> SettlementReceiptView:
    digest = _digest(
        {
            "op": "correct_settlement",
            "settlement_id": str(settlement_id),
            **body.model_dump(mode="json"),
        }
    )
    db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business_id},
    ).scalar_one()

    recovered = _recover_settlement_receipt(db, business_id, actor_id, key, digest)
    if recovered is not None:
        return recovered

    target = (
        db.execute(
            text("""
            SELECT id, obligation_id, cash_posting_id, delta_minor, effective_date,
                   corrects_settlement_id
            FROM mobile.settlement
            WHERE business_id = :business AND id = :settlement
        """),
            {"business": business_id, "settlement": settlement_id},
        )
        .mappings()
        .one_or_none()
    )
    if target is None:
        raise ApiError(404, "SETTLEMENT_NOT_FOUND", "Settlement is unavailable in this business.")
    if db.execute(
        text("""
            SELECT EXISTS (
                SELECT FROM mobile.cheque_transition
                WHERE business_id = :business AND cash_posting_id = :posting
            )
        """),
        {"business": business_id, "posting": target["cash_posting_id"]},
    ).scalar_one():
        raise ApiError(
            409, "CHEQUE_TRANSITION_REQUIRED", "Use the cheque return to reverse its cash."
        )
    if target["corrects_settlement_id"] is not None:
        raise ApiError(
            409,
            "CANNOT_CORRECT_CORRECTION",
            "Correct the original settlement instead of a correction entry.",
        )
    validate_actual_cash_date(body.effective_date, today=cash_reference_date())
    if body.effective_date < target["effective_date"]:
        raise ApiError(
            422,
            "INVALID_CORRECTION_DATE",
            "Settlement adjustment cannot predate the original settlement.",
        )

    ob = (
        db.execute(
            text("""
            SELECT id, direction, amount_minor, accepted_order_id
            FROM mobile.obligation AS o
            WHERE business_id = :business AND id = :obligation AND voided_at IS NULL
              AND NOT EXISTS (
                SELECT FROM mobile.obligation AS successor
                WHERE successor.business_id = o.business_id
                  AND successor.corrects_obligation_id = o.id
              )
        """),
            {"business": business_id, "obligation": target["obligation_id"]},
        )
        .mappings()
        .one_or_none()
    )
    if ob is None:
        raise ApiError(404, "OBLIGATION_NOT_FOUND", "Obligation is unavailable in this business.")

    prior_corrections = db.execute(
        text("""
            SELECT COALESCE(SUM(delta_minor), 0)
            FROM mobile.settlement
            WHERE business_id = :business AND corrects_settlement_id = :settlement
        """),
        {"business": business_id, "settlement": settlement_id},
    ).scalar_one()
    current_settlement_amount = int(target["delta_minor"]) + int(prior_corrections)
    delta_minor = int(body.corrected_amount_minor) - current_settlement_amount
    if delta_minor == 0:
        raise ApiError(
            422, "INVALID_CORRECTION", "Corrected amount matches the current settled amount."
        )

    total_settled = int(
        db.execute(
            text("""
            SELECT COALESCE(SUM(delta_minor), 0)
            FROM mobile.settlement
            WHERE business_id = :business AND obligation_id = :obligation
        """),
            {"business": business_id, "obligation": target["obligation_id"]},
        ).scalar_one()
    )
    new_total_settled = total_settled + delta_minor
    if new_total_settled > int(ob["amount_minor"]):
        raise ApiError(
            409, "OVER_ALLOCATION", "Correction exceeds the obligation's outstanding principal."
        )
    if new_total_settled < 0:
        raise ApiError(
            409,
            "INVALID_SETTLEMENT_BALANCE",
            "Correction would make total settled amount negative.",
        )

    if delta_minor > 0:
        _ensure_settlement_allowed(
            db, business_id, ob["accepted_order_id"], target["obligation_id"],
            historical_date=body.effective_date,
        )
        posting_direction = ob["direction"]
        posting_amount = delta_minor
    else:
        posting_direction = "out" if ob["direction"] == "in" else "in"
        posting_amount = -delta_minor

    posting = _insert_cash_posting(
        db,
        business_id=business_id,
        kind="settlement",
        direction=posting_direction,
        amount_minor=posting_amount,
        effective_date=body.effective_date,
        reference=body.reference,
        note=body.note,
        corrects_posting_id=target["cash_posting_id"],
        correction_reason=body.reason,
        actor_id=actor_id,
        command_key=key,
        request_digest=digest,
    )
    correction = (
        db.execute(
            text("""
            INSERT INTO mobile.settlement (
                id, business_id, obligation_id, cash_posting_id, delta_minor,
                effective_date, corrects_settlement_id, reason,
                created_by, command_key, request_digest
            ) VALUES (
                :id, :business, :obligation, :posting, :delta,
                :effective_date, :corrects_settlement_id, :reason,
                :actor, :key, :digest
            )
            RETURNING id, business_id, obligation_id, cash_posting_id, delta_minor,
                      effective_date, corrects_settlement_id, reason, created_by, created_at
        """),
            {
                "id": uuid4(),
                "business": business_id,
                "obligation": target["obligation_id"],
                "posting": posting["id"],
                "delta": delta_minor,
                "effective_date": body.effective_date,
                "corrects_settlement_id": settlement_id,
                "reason": body.reason,
                "actor": actor_id,
                "key": key,
                "digest": digest,
            },
        )
        .mappings()
        .one()
    )
    db.execute(
        text("""
            INSERT INTO mobile.audit_log (id, business_id, actor_id, action, order_id, payload)
            VALUES (:audit_id, :business, :actor, 'correct_settlement', :order_id,
                    jsonb_build_object(
                        'obligation_id', CAST(:obligation AS uuid),
                        'original_settlement_id', CAST(:original_settlement AS uuid),
                        'correction_settlement_id', CAST(:correction_settlement AS uuid),
                        'cash_posting_id', CAST(:posting AS uuid),
                        'delta_minor', CAST(:delta AS text),
                        'reason', CAST(:reason AS text)
                    ))
        """),
        {
            "audit_id": uuid4(),
            "business": business_id,
            "actor": actor_id,
            "order_id": ob["accepted_order_id"],
            "obligation": target["obligation_id"],
            "original_settlement": settlement_id,
            "correction_settlement": correction["id"],
            "posting": posting["id"],
            "delta": str(delta_minor),
            "reason": body.reason,
        },
    )
    return SettlementReceiptView(
        settlement=_settlement_view(correction),
        cash_posting=_posting_view(posting),
        obligation=_load_obligation_summary(db, business_id, target["obligation_id"]),
    )
