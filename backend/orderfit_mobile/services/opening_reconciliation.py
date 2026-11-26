from datetime import date
from uuid import UUID

from sqlalchemy import Connection, text

from orderfit_mobile.contracts.cash_settings import (
    OpeningCashReconciliationView,
    OpeningDisposition,
    OpeningReconciliationPosting,
)


def read_opening_reconciliation(
    db: Connection, business_id: UUID, cutoff: date
) -> OpeningCashReconciliationView:
    # Read the posting set and financial revision from the same database snapshot.
    rows = (
        db.execute(
            text("""
            SELECT b.financial_revision, v.version, p.id, p.amount_minor, p.direction,
                   p.effective_date, p.kind, p.reference, p.corrects_posting_id,
                   v.dispositions ->> CAST(p.id AS text) AS disposition
            FROM mobile.business AS b
            LEFT JOIN LATERAL (
                SELECT * FROM mobile.opening_cash_version AS v
                WHERE v.business_id = b.id ORDER BY v.version DESC LIMIT 1
            ) AS v ON v.cutoff = :cutoff
                  AND (v.amount_minor, v.cutoff, v.source) =
                      (b.opening_cash_minor, b.opening_cash_date, b.opening_cash_source)
            LEFT JOIN mobile.cash_posting AS p
              ON p.business_id = b.id AND p.effective_date < :cutoff
            WHERE b.id = :business
            ORDER BY p.effective_date, p.created_at, p.id
        """),
            {"business": business_id, "cutoff": cutoff},
        )
        .mappings()
        .all()
    )
    return OpeningCashReconciliationView(
        cutoff=cutoff,
        financial_revision=rows[0]["financial_revision"],
        balance_version=rows[0]["version"],
        postings=[
            OpeningReconciliationPosting(
                id=row["id"],
                amount_minor=str(row["amount_minor"]),
                direction=row["direction"],
                effective_date=row["effective_date"],
                kind=row["kind"],
                reference=row["reference"],
                corrects_posting_id=row["corrects_posting_id"],
                disposition=row["disposition"],
            )
            for row in rows
            if row["id"] is not None
        ],
    )


def opening_adjustment(
    postings: list[OpeningReconciliationPosting],
    dispositions: dict[UUID, OpeningDisposition],
) -> int:
    return sum(
        int(posting.amount_minor) * (1 if posting.direction == "in" else -1)
        for posting in postings
        if dispositions.get(posting.id) == "apply"
    )
