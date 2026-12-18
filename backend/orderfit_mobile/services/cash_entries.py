import json
from uuid import UUID, uuid4

from sqlalchemy import Connection, RowMapping, text

from orderfit_mobile.contracts.cash_entries import (
    CashObligationPage,
    CashObligationView,
    CorrectCashObligation,
    RecordCashObligation,
    RecordCashPosting,
    ReverseCashPosting,
)
from orderfit_mobile.contracts.settlements import CashPostingView
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services import obligation_forecast
from orderfit_mobile.services.search import PAGE_SIZE
from orderfit_mobile.services.settlements import (
    _digest,
    _insert_cash_posting,
    _posting_view,
    recover_cash_posting,
)

_OBLIGATION_FIELDS = """
    o.id, o.business_id, o.direction, o.amount_minor, o.event_date,
    o.description, o.source, o.corrects_obligation_id, o.correction_reason,
    o.recorded_by, o.recorded_at
"""


def _obligation_view(row: RowMapping, superseded_by_id: UUID | None = None) -> CashObligationView:
    return CashObligationView(
        id=row["id"],
        business_id=row["business_id"],
        direction=row["direction"],
        amount_minor=str(row["amount_minor"]),
        due_date=row["event_date"],
        description=row["description"],
        source=row["source"],
        corrects_obligation_id=row["corrects_obligation_id"],
        superseded_by_id=superseded_by_id,
        superseded_by_reason=row.get("superseded_by_reason"),
        correction_reason=row["correction_reason"],
        recorded_by=row["recorded_by"],
        recorded_at=row["recorded_at"],
    )


def list_cash_obligations(db: Connection, business_id: UUID) -> list[CashObligationView]:
    rows = db.execute(
        text(f"""
            SELECT {_OBLIGATION_FIELDS}, successor.id AS superseded_by_id,
                   successor.correction_reason AS superseded_by_reason
            FROM mobile.obligation AS o
            LEFT JOIN mobile.obligation AS successor
              ON successor.business_id = o.business_id AND successor.corrects_obligation_id = o.id
            WHERE o.business_id = :business AND o.recorded_by IS NOT NULL
            ORDER BY o.event_date, o.recorded_at, o.id
        """),
        {"business": business_id},
    ).mappings()
    return [_obligation_view(row, row["superseded_by_id"]) for row in rows]


def search_cash_obligations(
    db: Connection, business_id: UUID, cursor: UUID | None
) -> CashObligationPage:
    boundary = ""
    params = {"business": business_id, "limit": PAGE_SIZE + 1}
    if cursor is not None:
        boundary = """
            AND (o.event_date, o.id) > (
                SELECT event_date, id FROM mobile.obligation
                WHERE business_id = :business AND id = :cursor AND recorded_by IS NOT NULL
            )
        """
        params["cursor"] = cursor
    rows = db.execute(
        text(f"""
            SELECT {_OBLIGATION_FIELDS}, successor.id AS superseded_by_id,
                   successor.correction_reason AS superseded_by_reason
            FROM mobile.obligation AS o
            LEFT JOIN mobile.obligation AS successor
              ON successor.business_id = o.business_id
             AND successor.corrects_obligation_id = o.id
            WHERE o.business_id = :business AND o.recorded_by IS NOT NULL {boundary}
            ORDER BY o.event_date, o.id
            LIMIT :limit
        """),
        params,
    ).mappings().all()
    if cursor is not None and not rows:
        anchor = db.execute(
            text("""
                SELECT 1 FROM mobile.obligation
                WHERE business_id = :business AND id = :id AND recorded_by IS NOT NULL
            """),
            {"business": business_id, "id": cursor},
        ).scalar_one_or_none()
        if anchor is None:
            raise ApiError(
                404,
                "CASH_OBLIGATION_NOT_FOUND",
                "Cash entry is unavailable in this business.",
            )
    items = [_obligation_view(row, row["superseded_by_id"]) for row in rows[:PAGE_SIZE]]
    return CashObligationPage(
        items=items,
        next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None,
    )


def _lock_business(db: Connection, business_id: UUID) -> None:
    db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business_id},
    ).scalar_one()


def _audit(db: Connection, business_id: UUID, actor_id: UUID, action: str, payload: dict) -> None:
    db.execute(
        text("""
            INSERT INTO mobile.audit_log (id, business_id, actor_id, action, payload)
            VALUES (:id, :business, :actor, :action, CAST(:payload AS jsonb))
        """),
        {
            "id": uuid4(),
            "business": business_id,
            "actor": actor_id,
            "action": action,
            "payload": json.dumps(payload, default=str),
        },
    )


def record_cash_obligation(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    body: RecordCashObligation | CorrectCashObligation,
    *,
    original_id: UUID | None = None,
) -> CashObligationView:
    action = "correct_cash_obligation" if original_id else "record_cash_obligation"
    reason = body.reason if isinstance(body, CorrectCashObligation) else None
    digest = _digest(
        {
            "op": action,
            "original_id": original_id,
            **body.model_dump(mode="json"),
        }
    )
    _lock_business(db, business_id)
    params = {"business": business_id, "actor": actor_id, "key": key}
    existing = (
        db.execute(
            text(f"""
            SELECT {_OBLIGATION_FIELDS}, o.request_digest
            FROM mobile.obligation AS o
            WHERE o.business_id = :business AND o.recorded_by = :actor AND o.command_key = :key
        """),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if existing is not None:
        if bytes(existing["request_digest"]) != digest:
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This key was used for another obligation.")
        return _obligation_view(existing)

    accepted_order_id = accepted_schedule_line_id = None
    source = body.source
    if original_id is not None:
        result = (
            db.execute(
                text("""
                SELECT o.accepted_order_id, o.accepted_schedule_line_id, o.direction,
                       o.voided_at, EXISTS (
                    SELECT FROM mobile.order_cancellation AS cancellation
                    WHERE cancellation.business_id = o.business_id
                      AND cancellation.order_id = o.accepted_order_id
                ) AS has_cancellation, EXISTS (
                    SELECT FROM mobile.obligation AS successor
                    WHERE successor.business_id = o.business_id
                      AND successor.corrects_obligation_id = o.id
                ) AS has_successor, EXISTS (
                    SELECT FROM mobile.settlement AS s
                    WHERE s.business_id = o.business_id AND s.obligation_id = o.id
                ) AS has_settlement, EXISTS (
                    SELECT FROM mobile.cheque AS c
                    WHERE c.business_id = o.business_id AND c.obligation_id = o.id
                      AND NOT EXISTS (
                          SELECT FROM mobile.cheque_transition AS t
                          WHERE t.business_id = c.business_id AND t.cheque_id = c.id
                            AND t.status IN ('cleared', 'dishonoured')
                      )
                ) AS has_pending_cheque
                FROM mobile.obligation AS o
                WHERE o.business_id = :business AND o.id = :original
                  AND (o.recorded_by IS NOT NULL OR o.accepted_order_id IS NOT NULL)
            """),
                {"business": business_id, "original": original_id},
            )
            .mappings()
            .one_or_none()
        )
        if result is None:
            raise ApiError(404, "OBLIGATION_NOT_FOUND", "Cash obligation is unavailable.")
        accepted_order_id = result["accepted_order_id"]
        accepted_schedule_line_id = result["accepted_schedule_line_id"]
        if (
            result["has_successor"]
            or result["has_settlement"]
            or result["has_pending_cheque"]
            or result["voided_at"] is not None
            or result["has_cancellation"]
            or (accepted_order_id is not None and result["direction"] != body.direction)
        ):
            raise ApiError(
                409,
                "OBLIGATION_CORRECTION_CONFLICT",
                "The obligation cannot be corrected in its current state or direction.",
            )
        if accepted_order_id is not None:
            source = "Accepted order"

    row = (
        db.execute(
            text(f"""
            INSERT INTO mobile.obligation AS o (
                id, business_id, direction, amount_minor, event_date, description,
                source, recorded_by, command_key, request_digest,
                corrects_obligation_id, correction_reason,
                accepted_order_id, accepted_schedule_line_id
            ) VALUES (
                :id, :business, :direction, :amount, :due_date, :description,
                :source, :actor, :key, :digest, :original, :reason,
                :accepted_order, :accepted_line
            ) RETURNING {_OBLIGATION_FIELDS}
        """),
            params
            | {
                "id": uuid4(),
                "direction": body.direction,
                "amount": int(body.amount_minor),
                "due_date": body.due_date,
                "description": body.description,
                "source": source,
                "accepted_order": accepted_order_id,
                "accepted_line": accepted_schedule_line_id,
                "digest": digest,
                "original": original_id,
                "reason": reason,
            },
        )
        .mappings()
        .one()
    )
    _audit(
        db,
        business_id,
        actor_id,
        action,
        {
            "obligation_id": row["id"],
            "corrects_obligation_id": original_id,
            "reason": reason,
        },
    )
    return _obligation_view(row)


def record_cash_posting(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    body: RecordCashPosting | ReverseCashPosting,
    *,
    original_id: UUID | None = None,
) -> CashPostingView:
    action = "reverse_cash_posting" if original_id else "record_cash_posting"
    digest = _digest(
        {
            "op": action,
            "original_id": original_id,
            **body.model_dump(mode="json"),
        }
    )
    _lock_business(db, business_id)
    existing = recover_cash_posting(db, business_id, actor_id, key, digest)
    if existing is not None:
        return _posting_view(existing)
    obligation_forecast.validate_actual_cash_date(body.effective_date)

    if isinstance(body, ReverseCashPosting):
        original = (
            db.execute(
                text("""
                SELECT p.direction, p.amount_minor, p.effective_date, EXISTS (
                    SELECT FROM mobile.cash_posting AS reversal
                    WHERE reversal.business_id = p.business_id
                      AND reversal.corrects_posting_id = p.id
                      AND reversal.kind = 'cash_entry'
                ) AS is_reversed
                FROM mobile.cash_posting AS p
                WHERE p.business_id = :business AND p.id = :original
                  AND p.kind IN ('cash_entry', 'unallocated') AND p.corrects_posting_id IS NULL
            """),
                {"business": business_id, "original": original_id},
            )
            .mappings()
            .one_or_none()
        )
        if original is None:
            raise ApiError(404, "POSTING_NOT_FOUND", "Standalone cash posting is unavailable.")
        if original["is_reversed"]:
            raise ApiError(409, "POSTING_ALREADY_REVERSED", "This posting already has a reversal.")
        if body.effective_date < original["effective_date"]:
            raise ApiError(422, "INVALID_REVERSAL_DATE", "A reversal cannot predate its posting.")
        direction = "out" if original["direction"] == "in" else "in"
        amount = original["amount_minor"]
        reason, note = body.reason, None
    else:
        direction, amount = body.direction, int(body.amount_minor)
        reason, note = None, body.note

    posting = _insert_cash_posting(
        db,
        business_id=business_id,
        kind="cash_entry",
        direction=direction,
        amount_minor=amount,
        effective_date=body.effective_date,
        reference=body.reference,
        note=note,
        corrects_posting_id=original_id,
        correction_reason=reason,
        actor_id=actor_id,
        command_key=key,
        request_digest=digest,
    )
    _audit(
        db,
        business_id,
        actor_id,
        action,
        {
            "cash_posting_id": posting["id"],
            "corrects_posting_id": original_id,
            "reason": reason,
        },
    )
    return _posting_view(posting)
