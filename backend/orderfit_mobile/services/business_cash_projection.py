"""The business cash records shared by order review and the cash forecast."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Connection, RowMapping, text

from orderfit_mobile.contracts.cash_settings import RecordsCoverageView
from orderfit_mobile.contracts.orders import (
    ObligationView,
    OpeningBalanceReconciliationView,
    OpeningCashView,
    ReservePolicyView,
    ReviewFinding,
)
from orderfit_mobile.contracts.settlements import CashPostingView
from orderfit_mobile.engine.models import (
    BusinessPolicy,
    Cancellation,
    CancellationFlow,
    Dishonour,
    EventInput,
    EventStatus,
)
from orderfit_mobile.services.cancellations import allocate_flow_settled
from orderfit_mobile.services.cheque_projection import project_cheque_cash
from orderfit_mobile.services.cheques import list_cheques
from orderfit_mobile.services.obligation_forecast import LATEST_OBLIGATION_DATE, obligation_forecast
from orderfit_mobile.services.opening_reconciliation import (
    opening_adjustment,
    read_opening_reconciliation,
)


@dataclass(frozen=True)
class BusinessCashProjection:
    financial_revision: int
    sector: str
    currency: str
    opening_cash: OpeningCashView | None
    opening_reconciliation: OpeningBalanceReconciliationView | None
    reserve_policy: ReservePolicyView | None
    policy: BusinessPolicy | None
    records_coverage: RecordsCoverageView
    obligations: list[ObligationView]
    cash_postings: list[CashPostingView]
    cheque_events: list[EventInput]
    known_dishonours: list[Dishonour]
    known_cancellations: list[Cancellation]
    findings: list[ReviewFinding]


def project_business_cash(
    db: Connection, business_id: UUID, reference: date, *, today: date
) -> BusinessCashProjection:
    biz = (
        db.execute(
            text("""
            SELECT financial_revision, sector, currency, opening_cash_minor,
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

    return BusinessCashProjection(
        financial_revision=biz["financial_revision"],
        sector=biz["sector"],
        currency=biz["currency"],
        opening_cash=opening_cash,
        opening_reconciliation=opening_reconciliation,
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
        findings=findings,
    )
