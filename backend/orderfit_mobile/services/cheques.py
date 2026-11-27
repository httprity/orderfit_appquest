from uuid import UUID, uuid4, uuid5

from sqlalchemy import Connection, text

from orderfit_mobile.contracts.cheques import (
    ChequeTransitionView,
    ChequeView,
    ReconcileCheque,
    RecordCheque,
    TransitionCheque,
)
from orderfit_mobile.contracts.settlements import RecordSettlement, ReplacementPaymentView
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services import obligation_forecast
from orderfit_mobile.services.settlements import (
    _digest,
    _insert_cash_posting,
    _posting_view,
    _settlement_view,
)

POSTING_KINDS = {"credit": "cheque_clearance", "debit": "cheque_return", "fee": "cheque_fee"}

NEXT_STATUS = {
    "received": {"deposited", "dishonoured"},
    "deposited": {"cleared", "dishonoured"},
    "cleared": {"dishonoured"},
    "dishonoured": set(),
}


def list_cheques(
    db: Connection, business: UUID, cheque_id: UUID | None = None, through_id: UUID | None = None
) -> list[ChequeView]:
    condition = "AND c.id = :cheque" if cheque_id is not None else ""
    rows = db.execute(
        text(f"""
            SELECT c.id AS cheque_id, c.obligation_id, c.amount_minor,
                   c.reference AS cheque_reference,
                   t.id, t.status, t.effective_date, t.reference, t.cash_posting_id,
                   t.fee_posting_id, t.allocated_minor, t.reconciliation_minor,
                   t.post_cancellation_reconciliation_required,
                   r.reconciled_at, r.reconciled_by, r.note AS reconciliation_note,
                   t.created_by, t.created_at
            FROM mobile.cheque AS c
            JOIN mobile.cheque_transition AS t
                ON t.business_id = c.business_id AND t.cheque_id = c.id
            LEFT JOIN mobile.cheque_reconciliation AS r
                ON r.business_id = t.business_id
               AND r.cheque_id = t.cheque_id
               AND r.transition_id = t.id
            WHERE c.business_id = :business {condition}
            ORDER BY c.id, CASE t.status
                WHEN 'received' THEN 1 WHEN 'deposited' THEN 2 WHEN 'cleared' THEN 3 ELSE 4 END
        """),
        {"business": business, "cheque": cheque_id},
    ).mappings()
    cheques: dict[UUID, ChequeView] = {}
    for row in rows:
        current_id = row["cheque_id"]
        if current_id not in cheques:
            cheques[current_id] = ChequeView(
                id=current_id,
                obligation_id=row["obligation_id"],
                amount_minor=str(row["amount_minor"]),
                reference=row["cheque_reference"],
                status=row["status"],
                history=[],
            )
        cheque = cheques[current_id]
        cheque.status = row["status"]
        entry = ChequeTransitionView.model_validate(
            dict(row)
            | {
                "allocated_minor": str(row["allocated_minor"]),
                "reconciliation_minor": str(row["reconciliation_minor"]),
            }
        )
        cheque.history.append(entry)
        if entry.post_cancellation_reconciliation_required:
            if entry.reconciled_at is not None:
                cheque.reconciliation_required = False
                cheque.reconciled_at = entry.reconciled_at
                cheque.reconciled_by = entry.reconciled_by
                cheque.reconciliation_note = entry.reconciliation_note
            else:
                cheque.reconciliation_required = True
        if row["id"] == through_id:
            break
    return list(cheques.values())


def _recover(db: Connection, business: UUID, actor: UUID, key: UUID, digest: bytes):
    # Share the same lock order as settlements and review confirmation.
    db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business},
    ).scalar_one()
    row = (
        db.execute(
            text("""
            SELECT id, cheque_id, request_digest
            FROM mobile.cheque_transition
            WHERE business_id = :business AND created_by = :actor AND command_key = :key
        """),
            {"business": business, "actor": actor, "key": key},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    if bytes(row["request_digest"]) != digest:
        raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This key was used for another cheque command.")
    return list_cheques(db, business, row["cheque_id"], row["id"])[0]


def _receivable(db: Connection, business: UUID, obligation: UUID):
    row = (
        db.execute(
            text("""
            SELECT o.id, o.direction, o.accepted_order_id, o.amount_minor - COALESCE((
                SELECT SUM(s.delta_minor) FROM mobile.settlement AS s
                WHERE s.business_id = o.business_id AND s.obligation_id = o.id
            ), 0) AS remaining_minor
            FROM mobile.obligation AS o
            WHERE o.business_id = :business AND o.id = :obligation AND o.voided_at IS NULL
              AND NOT EXISTS (
                  SELECT FROM mobile.obligation AS successor
                  WHERE successor.business_id = o.business_id
                    AND successor.corrects_obligation_id = o.id
              )
        """),
            {"business": business, "obligation": obligation},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "OBLIGATION_NOT_FOUND", "Obligation is unavailable in this business.")
    if row["direction"] != "in":
        raise ApiError(422, "CHEQUE_REQUIRES_RECEIVABLE", "Link the cheque to a receivable.")
    return row


def _obligation_cancellation_status(
    db: Connection, business: UUID, accepted_order_id: UUID | None, obligation_id: UUID
) -> str | None:
    if accepted_order_id is None:
        return None
    return db.execute(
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
        {"business": business, "order_id": accepted_order_id, "obligation": obligation_id},
    ).scalar_one_or_none()


def _append_transition(
    db: Connection,
    command: dict,
    cheque_id: UUID,
    obligation,
    status: str,
    effective_date,
    reference: str | None,
    *,
    posting: UUID | None = None,
    fee: UUID | None = None,
    allocated: int = 0,
    excess: int = 0,
    post_cancellation_reconciliation_required: bool = False,
) -> ChequeView:
    transition_id = uuid4()
    db.execute(
        text("""
            INSERT INTO mobile.cheque_transition (
                id, business_id, cheque_id, status, effective_date, reference, cash_posting_id,
                fee_posting_id, allocated_minor, reconciliation_minor,
                post_cancellation_reconciliation_required, created_by,
                command_key, request_digest
            ) VALUES (
                :id, :business, :cheque, :status, :date, :reference, :posting, :fee, :allocated,
                :excess, :reconcile_req, :actor, :key, :digest
            )
        """),
        command
        | {
            "id": transition_id,
            "cheque": cheque_id,
            "status": status,
            "date": effective_date,
            "reference": reference,
            "posting": posting,
            "fee": fee,
            "allocated": allocated,
            "excess": excess,
            "reconcile_req": post_cancellation_reconciliation_required,
        },
    )
    db.execute(
        text("""
            INSERT INTO mobile.audit_log (id, business_id, actor_id, action, order_id, payload)
            VALUES (:id, :business, :actor, 'record_cheque_transition', :order_id,
                jsonb_build_object('cheque_id', CAST(:cheque AS uuid),
                                   'transition_id', CAST(:transition AS uuid),
                                   'status', CAST(:status AS text),
                                   'post_cancellation_reconciliation_required',
                                   CAST(:reconcile_req AS boolean)))
        """),
        command
        | {
            "id": uuid4(),
            "order_id": obligation["accepted_order_id"],
            "cheque": cheque_id,
            "transition": transition_id,
            "status": status,
            "reconcile_req": post_cancellation_reconciliation_required,
        },
    )
    return list_cheques(db, command["business"], cheque_id)[0]


def record_cheque(
    db: Connection,
    business: UUID,
    actor: UUID,
    key: UUID,
    obligation_id: UUID,
    body: RecordCheque,
) -> ChequeView:
    digest = _digest({"obligation": obligation_id, **body.model_dump(mode="json")})
    existing = _recover(db, business, actor, key, digest)
    if existing is not None:
        return existing
    obligation_forecast.validate_actual_cash_date(body.effective_date)
    receivable = _receivable(db, business, obligation_id)
    if _obligation_cancellation_status(
        db, business, receivable["accepted_order_id"], obligation_id
    ) in ("unpaid", "avoided"):
        raise ApiError(
            409,
            "OBLIGATION_CANCELLED",
            "Cannot record a cheque against an extinguished obligation.",
        )
    if int(body.amount_minor) > receivable["remaining_minor"]:
        raise ApiError(409, "CHEQUE_OVER_ALLOCATION", "Cheque exceeds the outstanding receivable.")
    if db.execute(
        text("""
            SELECT EXISTS (
                SELECT FROM mobile.cheque
                WHERE business_id = :business AND obligation_id = :obligation
                    AND reference = :reference
            )
        """),
        {"business": business, "obligation": obligation_id, "reference": body.reference},
    ).scalar_one():
        raise ApiError(
            409, "DUPLICATE_CHEQUE", "This receivable already has that cheque reference."
        )
    cheque_id = uuid4()
    command = {"business": business, "actor": actor, "key": key, "digest": digest}
    db.execute(
        text("""
            INSERT INTO mobile.cheque (
                id, business_id, obligation_id, amount_minor, reference, created_by
            )
            VALUES (:id, :business, :obligation, :amount, :reference, :actor)
        """),
        command
        | {
            "id": cheque_id,
            "obligation": obligation_id,
            "amount": int(body.amount_minor),
            "reference": body.reference,
        },
    )
    return _append_transition(
        db, command, cheque_id, receivable, "received", body.effective_date, body.reference
    )


def _insert_cheque_settlement(
    db: Connection,
    command: dict,
    cheque_id: UUID,
    posting_id: UUID,
    allocated: int,
    effective_date,
    posting_key: UUID,
    original: UUID | None = None,
) -> None:
    db.execute(
        text("""
                INSERT INTO mobile.settlement (
                    id, business_id, obligation_id, cash_posting_id, delta_minor, effective_date,
                    corrects_settlement_id, reason, created_by, command_key, request_digest
                )
                SELECT :id, business_id, obligation_id, :posting, :delta, :date,
                       :original, :reason, :actor, :posting_key, :digest
                FROM mobile.cheque WHERE business_id = :business AND id = :cheque
            """),
        command
        | {
            "id": uuid4(),
            "cheque": cheque_id,
            "posting": posting_id,
            "delta": allocated,
            "date": effective_date,
            "original": original,
            "posting_key": posting_key,
            "reason": "Bank reversal" if original is not None else None,
        },
    )


def _post_cheque_cash(
    db: Connection,
    command: dict,
    cheque_id: UUID,
    body: TransitionCheque,
    *,
    suffix: str,
    amount: int,
    direction: str,
    effective_date,
    reference: str,
    corrects=None,
    allocated: int = 0,
):
    # Posting keys are scoped to individual legs of a cheque command.
    posting_key = uuid5(cheque_id, f"{command['actor']}:{command['key']}:{suffix}")
    posting = _insert_cash_posting(
        db,
        business_id=command["business"],
        kind=POSTING_KINDS[suffix],
        direction=direction,
        amount_minor=amount,
        effective_date=effective_date,
        reference=reference,
        note=None,
        corrects_posting_id=corrects,
        correction_reason="Bank reversal" if corrects else None,
        actor_id=command["actor"],
        command_key=posting_key,
        request_digest=command["digest"],
    )
    if allocated:
        original = None
        if corrects is not None:
            original = db.execute(
                text("""
                    SELECT id FROM mobile.settlement
                    WHERE business_id = :business AND cash_posting_id = :posting
                """),
                command | {"posting": corrects},
            ).scalar_one()
        _insert_cheque_settlement(
            db,
            command,
            cheque_id,
            posting["id"],
            allocated,
            body.effective_date,
            posting_key,
            original,
        )
    return posting["id"]


def transition_cheque(
    db: Connection,
    business: UUID,
    actor: UUID,
    key: UUID,
    cheque_id: UUID,
    body: TransitionCheque,
) -> ChequeView:
    digest = _digest({"cheque": cheque_id, **body.model_dump(mode="json")})
    existing = _recover(db, business, actor, key, digest)
    if existing is not None:
        return existing
    obligation_forecast.validate_actual_cash_date(body.effective_date)
    if body.fee is not None:
        obligation_forecast.validate_actual_cash_date(body.fee.effective_date)
    cheques = list_cheques(db, business, cheque_id)
    if not cheques:
        raise ApiError(404, "CHEQUE_NOT_FOUND", "Cheque is unavailable in this business.")
    cheque = cheques[0]
    previous = cheque.history[-1]
    if (
        body.status not in NEXT_STATUS[previous.status]
        or body.effective_date < previous.effective_date
    ):
        raise ApiError(
            409, "INVALID_CHEQUE_TRANSITION", "Transition conflicts with the cheque history."
        )
    receivable = _receivable(db, business, cheque.obligation_id)
    command = {"business": business, "actor": actor, "key": key, "digest": digest}
    posting = fee = None
    allocated = excess = 0
    post_cancel_reconcile = False
    amount = int(cheque.amount_minor)
    if body.status == "cleared":
        cancel_status = _obligation_cancellation_status(
            db, business, receivable["accepted_order_id"], cheque.obligation_id
        )
        if cancel_status in ("unpaid", "avoided"):
            allocated = 0
            excess = amount
            post_cancel_reconcile = True
        else:
            allocated = min(amount, int(receivable["remaining_minor"]))
            excess = amount - allocated
        posting = _post_cheque_cash(
            db,
            command,
            cheque_id,
            body,
            suffix="credit",
            amount=amount,
            direction="in",
            effective_date=body.effective_date,
            reference=body.reference or cheque.reference,
            allocated=allocated,
        )
    elif previous.status == "cleared":
        if body.reference is None:
            raise ApiError(
                422, "BANK_REVERSAL_EVIDENCE_REQUIRED", "Provide the bank debit reference."
            )
        posting = _post_cheque_cash(
            db,
            command,
            cheque_id,
            body,
            suffix="debit",
            amount=amount,
            direction="out",
            effective_date=body.effective_date,
            reference=body.reference,
            corrects=previous.cash_posting_id,
            allocated=-int(previous.allocated_minor),
        )
    if body.fee is not None:
        fee = _post_cheque_cash(
            db,
            command,
            cheque_id,
            body,
            suffix="fee",
            amount=int(body.fee.amount_minor),
            direction="out",
            effective_date=body.fee.effective_date,
            reference=body.fee.reference,
        )
    return _append_transition(
        db,
        command,
        cheque_id,
        receivable,
        body.status,
        body.effective_date,
        body.reference,
        posting=posting,
        fee=fee,
        allocated=allocated,
        excess=excess,
        post_cancellation_reconciliation_required=post_cancel_reconcile,
    )


def record_replacement_payment(
    db: Connection,
    business: UUID,
    actor: UUID,
    key: UUID,
    cheque_id: UUID,
    body: RecordSettlement,
) -> ReplacementPaymentView:
    digest = _digest({"replacement_for": cheque_id, **body.model_dump(mode="json")})
    db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business},
    ).scalar_one()
    params = {"business": business, "actor": actor, "key": key, "cheque": cheque_id}
    cheque = (
        db.execute(
            text("""
            SELECT obligation_id FROM mobile.cheque WHERE business_id = :business AND id = :cheque
        """),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if cheque is None:
        raise ApiError(404, "CHEQUE_NOT_FOUND", "Cheque is unavailable in this business.")

    posting = (
        db.execute(
            text("""
            SELECT * FROM mobile.cash_posting
            WHERE business_id = :business AND created_by = :actor AND command_key = :key
        """),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if posting is not None and bytes(posting["request_digest"]) != digest:
        raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This key was used for another posting.")
    amount = int(body.amount_minor)
    if posting is None:
        receivable = _receivable(db, business, cheque["obligation_id"])
        cancel_status = _obligation_cancellation_status(
            db, business, receivable["accepted_order_id"], cheque["obligation_id"]
        )
        allocated = (
            0
            if cancel_status in ("unpaid", "avoided")
            else min(amount, int(receivable["remaining_minor"]))
        )
        posting = _insert_cash_posting(
            db,
            business_id=business,
            kind="settlement" if allocated else "unallocated",
            direction="in",
            amount_minor=amount,
            effective_date=body.effective_date,
            reference=body.reference,
            note=body.note,
            corrects_posting_id=None,
            correction_reason=None,
            actor_id=actor,
            command_key=key,
            request_digest=digest,
            replacement_cheque_id=cheque_id,
        )
        if allocated:
            _insert_cheque_settlement(
                db,
                params | {"digest": digest},
                cheque_id,
                posting["id"],
                allocated,
                body.effective_date,
                key,
            )
        db.execute(
            text("""
                INSERT INTO mobile.audit_log (id, business_id, actor_id, action, order_id, payload)
                VALUES (:audit_id, :business, :actor, 'record_cheque_replacement', :order_id,
                    jsonb_build_object('cheque_id', CAST(:cheque AS uuid),
                                       'cash_posting_id', CAST(:posting AS uuid)))
            """),
            params
            | {
                "audit_id": uuid4(),
                "posting": posting["id"],
                "order_id": receivable["accepted_order_id"],
            },
        )
    settlement = (
        db.execute(
            text("""
            SELECT * FROM mobile.settlement WHERE business_id = :business AND cash_posting_id = :id
        """),
            {"business": business, "id": posting["id"]},
        )
        .mappings()
        .one_or_none()
    )
    return ReplacementPaymentView(
        settlement=_settlement_view(settlement) if settlement is not None else None,
        cash_posting=_posting_view(
            dict(posting) | {"replacement_cheque_id": cheque_id}
        ),
        reconciliation_minor=str(amount - int(settlement["delta_minor"]) if settlement else amount),
    )


def reconcile_cheque(
    db: Connection,
    business: UUID,
    actor: UUID,
    key: UUID,
    cheque_id: UUID,
    body: ReconcileCheque,
) -> ChequeView:
    digest = _digest(
        {"op": "reconcile_cheque", "cheque": cheque_id, **body.model_dump(mode="json")}
    )
    db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        {"business": business},
    ).scalar_one()
    existing = (
        db.execute(
            text("""
            SELECT cheque_id, request_digest
            FROM mobile.cheque_reconciliation
            WHERE business_id = :business AND reconciled_by = :actor AND command_key = :key
        """),
            {"business": business, "actor": actor, "key": key},
        )
        .mappings()
        .one_or_none()
    )
    if existing is not None:
        if bytes(existing["request_digest"]) != digest:
            raise ApiError(
                409, "IDEMPOTENCY_CONFLICT", "This key was used for another cheque reconciliation."
            )
        return list_cheques(db, business, existing["cheque_id"])[0]

    cheques = list_cheques(db, business, cheque_id)
    if not cheques:
        raise ApiError(404, "CHEQUE_NOT_FOUND", "Cheque is unavailable in this business.")
    cheque = cheques[0]
    flagged = next(
        (t for t in cheque.history if t.post_cancellation_reconciliation_required),
        None,
    )
    if flagged is None:
        raise ApiError(
            409,
            "CHEQUE_RECONCILIATION_NOT_REQUIRED",
            "This cheque does not have a post-cancellation clearance requiring reconciliation.",
        )
    if flagged.reconciled_at is not None:
        raise ApiError(
            409,
            "CHEQUE_ALREADY_RECONCILED",
            "This post-cancellation cheque movement has already been reconciled.",
        )

    receivable = _receivable(db, business, cheque.obligation_id)
    reconciliation_id = uuid4()
    db.execute(
        text("""
            INSERT INTO mobile.cheque_reconciliation (
                id, business_id, cheque_id, transition_id, note,
                reconciled_by, command_key, request_digest
            ) VALUES (
                :id, :business, :cheque, :transition, :note,
                :actor, :key, :digest
            )
        """),
        {
            "id": reconciliation_id,
            "business": business,
            "cheque": cheque_id,
            "transition": flagged.id,
            "note": body.note,
            "actor": actor,
            "key": key,
            "digest": digest,
        },
    )
    db.execute(
        text("""
            INSERT INTO mobile.audit_log (id, business_id, actor_id, action, order_id, payload)
            VALUES (:audit_id, :business, :actor, 'reconcile_cheque', :order_id,
                jsonb_build_object(
                    'cheque_id', CAST(:cheque AS uuid),
                    'transition_id', CAST(:transition AS uuid),
                    'reconciliation_id', CAST(:reconciliation AS uuid),
                    'note', CAST(:note AS text)
                ))
        """),
        {
            "audit_id": uuid4(),
            "business": business,
            "actor": actor,
            "order_id": receivable["accepted_order_id"],
            "cheque": cheque_id,
            "transition": flagged.id,
            "reconciliation": reconciliation_id,
            "note": body.note,
        },
    )
    return list_cheques(db, business, cheque_id)[0]
