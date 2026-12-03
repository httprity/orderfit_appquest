import json
from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from orderfit_mobile.contracts.cash_settings import (
    CashReserve,
    CashSettingsUpdate,
    CashSettingsView,
    OpeningCash,
    RecordsCoverageView,
)
from orderfit_mobile.engine.models import MAX_MONEY_ABS
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.opening_reconciliation import (
    opening_adjustment,
    read_opening_reconciliation,
)


def read_cash_settings(db: Connection, business_id: UUID) -> CashSettingsView:
    rows = (
        db.execute(
            text("""
            SELECT b.financial_revision, b.opening_cash_minor, b.opening_cash_date,
                   b.opening_cash_source, b.max_advance_bps, b.reserve_buffer_minor,
                   b.records_complete_through,
                   b.records_coverage_recorded_by,
                   b.records_coverage_recorded_at, r.min_reserve_minor, r.effective_date, r.source
            FROM mobile.business AS b
            LEFT JOIN mobile.reserve_policy AS r ON r.business_id = b.id AND r.is_active
            WHERE b.id = :business
            LIMIT 2
        """),
            {"business": business_id},
        )
        .mappings()
        .all()
    )
    row = rows[0]
    opening = None
    if (
        row["opening_cash_minor"] is not None
        and row["opening_cash_date"] is not None
        and (row["opening_cash_source"] or "").strip()
    ):
        opening = OpeningCash(
            amount_minor=str(row["opening_cash_minor"]),
            as_of_date=row["opening_cash_date"],
            source=row["opening_cash_source"],
        )
    reserve = None
    if len(rows) == 1 and row["min_reserve_minor"] is not None and row["source"].strip():
        reserve = CashReserve(
            min_reserve_minor=str(row["min_reserve_minor"]),
            effective_date=row["effective_date"],
            source=row["source"],
        )
    return CashSettingsView(
        financial_revision=row["financial_revision"],
        max_advance_bps=row["max_advance_bps"],
        reserve_buffer_minor=(
            str(row["reserve_buffer_minor"]) if row["reserve_buffer_minor"] is not None else None
        ),
        opening_cash=opening,
        reserve_policy=reserve,
        records_coverage=RecordsCoverageView(
            complete_through=row["records_complete_through"],
            recorded_by=row["records_coverage_recorded_by"],
            recorded_at=row["records_coverage_recorded_at"],
        ),
    )


def save_cash_settings(
    db: Connection, business_id: UUID, settings: CashSettingsUpdate, *, actor: UUID
) -> CashSettingsView:
    params = {"business": business_id}
    revision = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        params,
    ).scalar_one()
    if revision != settings.expected_financial_revision:
        raise ApiError(
            409, "STALE_CASH_SETTINGS", "Business financial inputs changed. Reload settings."
        )

    current = read_cash_settings(db, business_id).model_dump()
    opening = settings.opening_cash
    changed_opening = opening is not None and opening.model_dump() != current["opening_cash"]
    if opening is not None and (changed_opening or settings.opening_reconciliation is not None):
        preview = read_opening_reconciliation(db, business_id, opening.as_of_date)
        decisions = settings.opening_reconciliation or []
        dispositions = {item.posting_id: item.disposition for item in decisions}
        if len(dispositions) != len(decisions) or dispositions.keys() != {
            posting.id for posting in preview.postings
        }:
            raise ApiError(
                409, "OPENING_RECONCILIATION_REQUIRED",
                "Review each posting before the opening cash cutoff and resubmit.",
            )
        amount = int(opening.amount_minor)
        adjusted = amount + opening_adjustment(preview.postings, dispositions)
        if not -MAX_MONEY_ABS <= adjusted <= MAX_MONEY_ABS:
            raise ApiError(
                422, "UNSUPPORTED_ADJUSTED_OPENING_CASH",
                "The adjusted opening cash is outside the supported evaluation range.",
            )
        if changed_opening or any(
            posting.disposition != dispositions[posting.id] for posting in preview.postings
        ):
            db.execute(
                text("""
                    INSERT INTO mobile.opening_cash_version
                        (business_id, version, amount_minor, cutoff, source,
                         dispositions, recorded_by)
                    SELECT :business, COALESCE(MAX(version), 0) + 1, :amount, :cutoff,
                           :source, CAST(:dispositions AS jsonb),
                           nullif(current_setting('mobile.user_id', true), '')::uuid
                    FROM mobile.opening_cash_version WHERE business_id = :business
                """),
                params | {
                    "amount": amount, "cutoff": opening.as_of_date, "source": opening.source,
                    "dispositions": json.dumps(
                        {str(key): value for key, value in dispositions.items()}
                    ),
                },
            )
    if changed_opening:
        db.execute(
            text("""
                UPDATE mobile.business
                SET opening_cash_minor = :amount, opening_cash_date = :day,
                    opening_cash_source = :source
                WHERE id = :business
            """),
            params
            | {
                "amount": int(opening.amount_minor),
                "day": opening.as_of_date,
                "source": opening.source,
            },
        )
    reserve = settings.reserve_policy
    if reserve is not None and reserve.model_dump() != current["reserve_policy"]:
        db.execute(
            text(
                "UPDATE mobile.reserve_policy SET is_active = false "
                "WHERE business_id = :business AND is_active"
            ),
            params,
        )
        db.execute(
            text("""
                INSERT INTO mobile.reserve_policy
                    (id, business_id, revision, min_reserve_minor, effective_date, source)
                SELECT :id, :business, COALESCE(MAX(revision), 0) + 1, :amount, :day, :source
                FROM mobile.reserve_policy WHERE business_id = :business
            """),
            params
            | {
                "id": uuid4(),
                "amount": int(reserve.min_reserve_minor),
                "day": reserve.effective_date,
                "source": reserve.source,
            },
        )
    policy_fields = ("max_advance_bps", "reserve_buffer_minor")
    previous_policy = {field: current[field] for field in policy_fields}
    policy = {
        field: getattr(settings, field) if field in settings.model_fields_set else current[field]
        for field in policy_fields
    }
    if policy != previous_policy:
        db.execute(
            text("""
                WITH changed AS (
                    UPDATE mobile.business
                    SET max_advance_bps = :max_advance_bps,
                        reserve_buffer_minor = CAST(:reserve_buffer_minor AS bigint)
                    WHERE id = :business
                    RETURNING id
                )
                INSERT INTO mobile.audit_log (
                    id, business_id, actor_id, action, payload, created_at
                )
                SELECT :id, changed.id, :actor, 'business_policy_changed',
                       CAST(:payload AS jsonb), now()
                FROM changed
            """),
            params | policy | {
                "id": uuid4(),
                "actor": actor,
                "payload": json.dumps({"previous": previous_policy, "current": policy}),
            },
        )
    previous = current["records_coverage"]["complete_through"]
    through = settings.records_coverage.complete_through
    if "records_coverage" in settings.model_fields_set and through != previous:
        db.execute(
            text("""
                WITH changed AS (
                    UPDATE mobile.business
                    SET records_complete_through = :through,
                        records_coverage_recorded_by = :actor,
                        records_coverage_recorded_at = now()
                    WHERE id = :business
                    RETURNING records_coverage_recorded_at
                )
                INSERT INTO mobile.audit_log (
                    id, business_id, actor_id, action, payload, created_at
                )
                SELECT :id, :business, :actor, 'records_coverage_changed',
                       CAST(:payload AS jsonb), records_coverage_recorded_at
                FROM changed
            """),
            params | {
                "id": uuid4(),
                "actor": actor,
                "through": through,
                "payload": json.dumps({
                    "old_complete_through": previous.isoformat() if previous else None,
                    "new_complete_through": through.isoformat() if through else None,
                }),
            },
        )
    return read_cash_settings(db, business_id)
