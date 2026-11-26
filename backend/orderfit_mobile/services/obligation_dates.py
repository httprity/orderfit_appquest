from uuid import UUID

from sqlalchemy import Connection, text

from orderfit_mobile.contracts.cash_entries import (
    ObligationDateRevisionView,
    RecordObligationDateRevision,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.cash_entries import _audit, _lock_business
from orderfit_mobile.services.settlements import _digest, _load_obligation_summary

_FIELDS = "obligation_id, revision, expected_date, reason, created_by, created_at"


def list_obligation_date_revisions(
    db: Connection, business_id: UUID, obligation_id: UUID
) -> list[ObligationDateRevisionView]:
    if not db.execute(
        text("SELECT 1 FROM mobile.obligation WHERE business_id = :business AND id = :obligation"),
        {"business": business_id, "obligation": obligation_id},
    ).scalar_one_or_none():
        raise ApiError(404, "OBLIGATION_NOT_FOUND", "Obligation is unavailable in this business.")
    rows = db.execute(
        text(f"""
            SELECT {_FIELDS} FROM mobile.obligation_date_revision
            WHERE business_id = :business AND obligation_id = :obligation
            ORDER BY revision
        """),
        {"business": business_id, "obligation": obligation_id},
    ).mappings()
    return [ObligationDateRevisionView.model_validate(row) for row in rows]


def record_obligation_date_revision(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    key: UUID,
    obligation_id: UUID,
    body: RecordObligationDateRevision,
) -> ObligationDateRevisionView:
    _lock_business(db, business_id)
    params = {"business": business_id, "actor": actor_id, "key": key, "obligation": obligation_id}
    digest = _digest({"obligation_id": obligation_id, **body.model_dump(mode="json")})
    existing = (
        db.execute(
            text(f"""
            SELECT {_FIELDS}, request_digest FROM mobile.obligation_date_revision
            WHERE business_id = :business AND created_by = :actor AND command_key = :key
        """),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if existing is not None:
        if bytes(existing["request_digest"]) != digest:
            raise ApiError(
                409, "IDEMPOTENCY_CONFLICT", "This key was used for another date revision."
            )
        return ObligationDateRevisionView.model_validate(existing)

    obligation = _load_obligation_summary(db, business_id, obligation_id)
    if obligation.status == "settled":
        raise ApiError(409, "OBLIGATION_SETTLED", "A settled obligation has no forecast to revise.")
    if body.expected_date <= obligation.due_date:
        raise ApiError(
            422, "INVALID_EXPECTED_DATE", "Use an expected date after the original due date."
        )
    current = db.execute(
        text("""
            SELECT COALESCE(MAX(revision), 0) FROM mobile.obligation_date_revision
            WHERE business_id = :business AND obligation_id = :obligation
        """),
        params,
    ).scalar_one()
    if current != body.expected_revision:
        raise ApiError(
            409, "STALE_OBLIGATION_DATE", "Refresh the obligation and review its latest date."
        )

    row = (
        db.execute(
            text(f"""
            INSERT INTO mobile.obligation_date_revision (
                business_id, obligation_id, revision, expected_date, reason,
                created_by, command_key, request_digest
            ) VALUES (
                :business, :obligation, :revision, :date, :reason, :actor, :key, :digest
            )
            RETURNING {_FIELDS}
        """),
            params
            | {
                "revision": current + 1,
                "date": body.expected_date,
                "reason": body.reason,
                "digest": digest,
            },
        )
        .mappings()
        .one()
    )
    _audit(
        db,
        business_id,
        actor_id,
        "revise_obligation_date",
        {
            "obligation_id": obligation_id,
            "revision": row["revision"],
            "original_due_date": obligation.due_date,
            "expected_date": body.expected_date,
            "reason": body.reason,
        },
    )
    return ObligationDateRevisionView.model_validate(row)
