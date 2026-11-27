import hmac
import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import Connection, RowMapping, text
from sqlalchemy.exc import IntegrityError

from orderfit_mobile.contracts.bundles import (
    ApprovalView,
    ApproveBundleRequest,
    BundleView,
    ExecuteBundleRequest,
    ExecutionRunView,
    PrepareBundleRequest,
    SandboxReceiptView,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.obligation_forecast import snapshot_forecast_is_current

BUNDLE_LIFETIME = timedelta(hours=24)


def _canonical_json_bytes(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def _format_bdt(amount_minor: int) -> str:
    sign = "-" if amount_minor < 0 else ""
    whole, frac = divmod(abs(amount_minor), 100)
    return f"{sign}BDT {whole:,}.{frac:02d}"


def _render_email(
    order: RowMapping,
    customer_name: str,
    option: dict,
) -> tuple[str, str]:
    public_ref = order["public_ref"]
    order_value = _format_bdt(int(order["order_value_minor"]))
    deposit_pct = int(option["deposit_pct"])
    extension_days = int(option["extension_days"])
    payment_days = int(order["payment_days"])

    subject = f"[SANDBOX] OrderFit payment terms for {public_ref}"
    terms_lines = [
        f"Hello {customer_name},",
        "",
        f"Please review the proposed payment terms for order {public_ref} ({order_value}):",
        f"- Order date: {order['order_date'].isoformat()}",
        f"- Delivery date: {order['delivery_date'].isoformat()}",
        f"- Payment terms: {payment_days} days from order date",
        f"- Deposit requested: {deposit_pct}%",
    ]
    if extension_days > 0:
        terms_lines.append(f"- Supplier extension: +{extension_days} days")
    terms_lines.extend(
        [
            "",
            "Sandbox mode: this preview is simulated and will not send an external email.",
        ]
    )
    return subject, "\n".join(terms_lines)


def _find_option(evaluation_payload: dict, option_key: str) -> dict | None:
    as_is = evaluation_payload.get("as_is")
    if isinstance(as_is, dict) and as_is.get("option_key") == option_key:
        return as_is
    for item in evaluation_payload.get("counter_terms", []):
        if isinstance(item, dict) and item.get("option_key") == option_key:
            return item
    return None


def _has_newer_bundle(db: Connection, bundle: RowMapping) -> bool:
    return (
        db.execute(
            text("""
            SELECT 1 FROM mobile.action_bundle
            WHERE business_id = :business
              AND order_id = :order
              AND (created_at, id) > (:created_at, :bundle_id)
            LIMIT 1
        """),
            {
                "business": bundle["business_id"],
                "order": bundle["order_id"],
                "created_at": bundle["created_at"],
                "bundle_id": bundle["id"],
            },
        ).scalar_one_or_none()
        is not None
    )


def _is_bundle_stale(order_state: RowMapping, bundle: RowMapping) -> bool:
    return (
        order_state["version"] != bundle["order_version"]
        or order_state["input_version"] != bundle["input_version"]
        or order_state["financial_revision"] != bundle["financial_revision"]
        or order_state["confirmed_snapshot_id"] != bundle["snapshot_id"]
        or order_state["live_evaluation_id"] != bundle["evaluation_id"]
        or not snapshot_forecast_is_current(order_state["snapshot_payload"])
    )


def _approval_view(row: RowMapping) -> ApprovalView:
    return ApprovalView(
        id=row["id"],
        business_id=row["business_id"],
        bundle_id=row["bundle_id"],
        order_id=row["order_id"],
        bundle_hash=bytes(row["bundle_hash"]).hex(),
        decision="approved",
        step_up_grant_id=row["step_up_grant_id"],
        approved_by=row["approved_by"],
        approved_at=row["approved_at"],
    )


def _execution_run_view(row: RowMapping) -> ExecutionRunView:
    return ExecutionRunView(
        id=row["id"],
        business_id=row["business_id"],
        bundle_id=row["bundle_id"],
        approval_id=row["approval_id"],
        order_id=row["order_id"],
        bundle_hash=bytes(row["bundle_hash"]).hex(),
        purpose="send_message",
        channel="email",
        sandbox_mode=True,
        status="recorded",
        recipient=row["recipient"],
        subject=row["subject"],
        body=row["body"],
        receipt=SandboxReceiptView.model_validate(row["receipt"]),
        executed_by=row["executed_by"],
        executed_at=row["executed_at"],
    )


def _load_order_state(db: Connection, business_id: UUID, order_id: UUID) -> RowMapping | None:
    return (
        db.execute(
            text("""
            SELECT o.version, o.input_version, o.confirmed_snapshot_id, o.live_evaluation_id,
                   b.financial_revision, s.payload AS snapshot_payload
            FROM mobile.order_draft AS o
            JOIN mobile.business AS b ON b.id = o.business_id
            LEFT JOIN mobile.input_snapshot AS s
              ON (s.business_id, s.order_id, s.id) = (o.business_id, o.id, o.confirmed_snapshot_id)
            WHERE o.business_id = :business AND o.id = :order
        """),
            {"business": business_id, "order": order_id},
        )
        .mappings()
        .one_or_none()
    )


def _bundle_view(
    db: Connection,
    row: RowMapping,
    approval_row: RowMapping | None = None,
    execution_row: RowMapping | None = None,
    *,
    order_state: RowMapping | None = None,
    latest_bundle_key: tuple[datetime, UUID] | None = None,
) -> BundleView:
    if order_state is None:
        order_state = _load_order_state(db, row["business_id"], row["order_id"])
        assert order_state is not None
    superseded = (
        (row["created_at"], row["id"]) < latest_bundle_key
        if latest_bundle_key is not None
        else _has_newer_bundle(db, row)
    )
    approval = _approval_view(approval_row) if approval_row is not None else None
    execution = _execution_run_view(execution_row) if execution_row is not None else None
    return BundleView(
        id=row["id"],
        business_id=row["business_id"],
        order_id=row["order_id"],
        evaluation_id=row["evaluation_id"],
        snapshot_id=row["snapshot_id"],
        order_version=row["order_version"],
        input_version=row["input_version"],
        financial_revision=row["financial_revision"],
        option_key=row["option_key"],
        purpose="send_message",
        channel="email",
        sandbox_mode=True,
        recipient=row["recipient"],
        subject=row["subject"],
        body=row["body"],
        bundle_hash=bytes(row["bundle_hash"]).hex(),
        created_by=row["created_by"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
        is_stale=_is_bundle_stale(order_state, row) or superseded,
        approval=approval,
        execution=execution,
    )


def _load_bundle_row(db: Connection, business_id: UUID, bundle_id: UUID) -> RowMapping | None:
    return (
        db.execute(
            text("""
            SELECT * FROM mobile.action_bundle
            WHERE business_id = :business AND id = :bundle
        """),
            {"business": business_id, "bundle": bundle_id},
        )
        .mappings()
        .one_or_none()
    )


def _load_approval_row(db: Connection, business_id: UUID, bundle_id: UUID) -> RowMapping | None:
    return (
        db.execute(
            text("""
            SELECT * FROM mobile.bundle_approval
            WHERE business_id = :business AND bundle_id = :bundle
        """),
            {"business": business_id, "bundle": bundle_id},
        )
        .mappings()
        .one_or_none()
    )


def _load_execution_row(db: Connection, business_id: UUID, bundle_id: UUID) -> RowMapping | None:
    return (
        db.execute(
            text("""
            SELECT * FROM mobile.execution_run
            WHERE business_id = :business AND bundle_id = :bundle
        """),
            {"business": business_id, "bundle": bundle_id},
        )
        .mappings()
        .one_or_none()
    )


def get_bundle(db: Connection, business_id: UUID, bundle_id: UUID) -> BundleView:
    row = _load_bundle_row(db, business_id, bundle_id)
    if row is None:
        raise ApiError(404, "BUNDLE_NOT_FOUND", "Bundle not found.")
    # Runs commit after their immutable approvals. Read the run first under READ COMMITTED.
    execution = _load_execution_row(db, business_id, bundle_id)
    approval = _load_approval_row(db, business_id, bundle_id)
    return _bundle_view(db, row, approval, execution)


def list_order_bundles(db: Connection, business_id: UUID, order_id: UUID) -> list[BundleView]:
    """List persisted action bundles and any approval/sandbox receipt for an order, newest first."""
    order_state = _load_order_state(db, business_id, order_id)
    if order_state is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order not found.")

    rows = (
        db.execute(
            text("""
            SELECT * FROM mobile.action_bundle
            WHERE business_id = :business AND order_id = :order
            ORDER BY created_at DESC, id DESC
        """),
            {"business": business_id, "order": order_id},
        )
        .mappings()
        .all()
    )
    if not rows:
        return []

    # Runs commit after their immutable approvals. Read runs first under READ COMMITTED.
    executions = {
        r["bundle_id"]: r
        for r in db.execute(
            text("""
            SELECT * FROM mobile.execution_run
            WHERE business_id = :business AND order_id = :order
        """),
            {"business": business_id, "order": order_id},
        )
        .mappings()
        .all()
    }
    approvals = {
        r["bundle_id"]: r
        for r in db.execute(
            text("""
            SELECT * FROM mobile.bundle_approval
            WHERE business_id = :business AND order_id = :order
        """),
            {"business": business_id, "order": order_id},
        )
        .mappings()
        .all()
    }
    latest_key = (rows[0]["created_at"], rows[0]["id"])
    return [
        _bundle_view(
            db,
            row,
            approvals.get(row["id"]),
            executions.get(row["id"]),
            order_state=order_state,
            latest_bundle_key=latest_key,
        )
        for row in rows
    ]


def _find_idempotent_bundle(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    command_key: UUID,
    request_digest: bytes,
) -> BundleView | None:
    existing = (
        db.execute(
            text("""
            SELECT * FROM mobile.action_bundle
            WHERE business_id = :business AND created_by = :actor AND command_key = :key
        """),
            {"business": business_id, "actor": actor_id, "key": command_key},
        )
        .mappings()
        .one_or_none()
    )
    if existing is None:
        return None
    if bytes(existing["request_digest"]) != request_digest:
        raise ApiError(
            409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was reused with a different request."
        )
    return get_bundle(db, business_id, existing["id"])


def prepare_bundle(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    command_key: UUID,
    order_id: UUID,
    body: PrepareBundleRequest,
) -> BundleView:
    request_digest = sha256(
        _canonical_json_bytes(
            {
                "order_id": str(order_id),
                **body.model_dump(mode="json"),
            }
        )
    ).digest()

    replayed = _find_idempotent_bundle(db, business_id, actor_id, command_key, request_digest)
    if replayed is not None:
        return replayed

    financial_revision = _lock_financial_revision(db, business_id)
    order = (
        db.execute(
            text("""
            SELECT o.*, c.name AS customer_name
            FROM mobile.order_draft AS o
            JOIN mobile.customer AS c ON c.business_id = o.business_id AND c.id = o.customer_id
            WHERE o.business_id = :business AND o.id = :order
            FOR UPDATE OF o
        """),
            {"business": business_id, "order": order_id},
        )
        .mappings()
        .one_or_none()
    )
    if order is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order not found.")

    replayed = _find_idempotent_bundle(db, business_id, actor_id, command_key, request_digest)
    if replayed is not None:
        return replayed

    if (
        order["status"] != "confirmed"
        or order["confirmed_snapshot_id"] is None
        or order["live_evaluation_id"] is None
    ):
        raise ApiError(409, "EVALUATION_REQUIRED", "Evaluate the confirmed order first.")

    if (
        order["version"],
        order["input_version"],
        financial_revision,
    ) != (
        body.expected_version,
        body.expected_input_version,
        body.expected_financial_revision,
    ):
        raise ApiError(
            409, "STALE_INPUT_VERSION", "Inputs changed. Refresh review and evaluate again."
        )

    if order["live_evaluation_id"] != body.evaluation_id:
        raise ApiError(409, "STALE_EVALUATION", "Evaluation is no longer current.")

    evaluation = (
        db.execute(
            text("""
            SELECT e.id, e.snapshot_id, e.snapshot_hash, e.input_version, e.financial_revision,
                   e.engine_version, e.payload, s.payload AS snapshot_payload
            FROM mobile.evaluation AS e
            JOIN mobile.input_snapshot AS s
              ON (s.business_id, s.order_id, s.id) = (e.business_id, e.order_id, e.snapshot_id)
            WHERE e.business_id = :business AND e.order_id = :order AND e.id = :eval_id
        """),
            {"business": business_id, "order": order_id, "eval_id": body.evaluation_id},
        )
        .mappings()
        .one_or_none()
    )
    if (
        evaluation is None
        or evaluation["snapshot_id"] != order["confirmed_snapshot_id"]
        or evaluation["financial_revision"] != financial_revision
        or not snapshot_forecast_is_current(evaluation["snapshot_payload"])
    ):
        raise ApiError(409, "STALE_EVALUATION", "Evaluation is no longer current.")

    payload = evaluation["payload"]
    option = _find_option(payload, body.option_key)
    if option is None:
        raise ApiError(404, "OPTION_NOT_FOUND", "Selected option was not found in the evaluation.")
    if option.get("kind") != "accept" or not option.get("hard_feasible"):
        raise ApiError(
            409, "OPTION_NOT_FEASIBLE", "Only a feasible accept option can be prepared."
        )

    now = db.execute(text("SELECT clock_timestamp()")).scalar_one()
    max_expiry = now + BUNDLE_LIFETIME
    if body.source_expires_at is not None:
        source_exp = body.source_expires_at.astimezone(UTC)
        expires_at = min(max_expiry, source_exp)
    else:
        expires_at = max_expiry

    if expires_at <= now:
        raise ApiError(409, "BUNDLE_EXPIRED", "Source expiry has already passed.")

    subject, email_body = _render_email(order, order["customer_name"], option)
    bundle_id = uuid4()
    manifest = {
        "schema_version": "action-bundle.v1",
        "id": str(bundle_id),
        "business_id": str(business_id),
        "order_id": str(order_id),
        "evaluation_id": str(body.evaluation_id),
        "snapshot_id": str(evaluation["snapshot_id"]),
        "snapshot_hash": bytes(evaluation["snapshot_hash"]).hex(),
        "order_version": order["version"],
        "input_version": order["input_version"],
        "financial_revision": financial_revision,
        "engine_version": evaluation["engine_version"],
        "purpose": "send_message",
        "channel": "email",
        "sandbox_mode": True,
        "recipient": body.recipient,
        "subject": subject,
        "body": email_body,
        "option_key": body.option_key,
        "option": {
            "kind": option["kind"],
            "deposit_pct": option["deposit_pct"],
            "extension_days": option["extension_days"],
            "extension_surcharge_bps": option["extension_surcharge_bps"],
        },
        "created_at": now.astimezone(UTC).isoformat(),
        "expires_at": expires_at.astimezone(UTC).isoformat(),
    }
    bundle_hash = sha256(_canonical_json_bytes(manifest)).digest()

    try:
        with db.begin_nested():
            row = (
                db.execute(
                    text("""
                    INSERT INTO mobile.action_bundle (
                        id, business_id, order_id, evaluation_id, snapshot_id,
                        order_version, input_version, financial_revision,
                        option_key, purpose, channel, sandbox_mode,
                        recipient, subject, body, manifest, bundle_hash,
                        created_by, command_key, request_digest, created_at, expires_at
                    ) VALUES (
                        :id, :business, :order, :evaluation, :snapshot,
                        :order_version, :input_version, :financial_revision,
                        :option_key, 'send_message', 'email', true,
                        :recipient, :subject, :body, CAST(:manifest AS jsonb), :bundle_hash,
                        :created_by, :command_key, :request_digest, :created_at, :expires_at
                    )
                    RETURNING *
                """),
                    {
                        "id": bundle_id,
                        "business": business_id,
                        "order": order_id,
                        "evaluation": body.evaluation_id,
                        "snapshot": evaluation["snapshot_id"],
                        "order_version": order["version"],
                        "input_version": order["input_version"],
                        "financial_revision": financial_revision,
                        "option_key": body.option_key,
                        "recipient": body.recipient,
                        "subject": subject,
                        "body": email_body,
                        "manifest": json.dumps(manifest),
                        "bundle_hash": bundle_hash,
                        "created_by": actor_id,
                        "command_key": command_key,
                        "request_digest": request_digest,
                        "created_at": now,
                        "expires_at": expires_at,
                    },
                )
                .mappings()
                .one()
            )
    except IntegrityError as exc:
        replayed = _find_idempotent_bundle(db, business_id, actor_id, command_key, request_digest)
        if replayed is not None:
            return replayed
        raise ApiError(409, "BUNDLE_CONFLICT", "Bundle could not be created.") from exc

    return _bundle_view(db, row)


def _find_idempotent_approval(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    command_key: UUID,
    request_digest: bytes,
) -> ApprovalView | None:
    existing = (
        db.execute(
            text("""
            SELECT * FROM mobile.bundle_approval
            WHERE business_id = :business AND approved_by = :actor AND command_key = :key
        """),
            {"business": business_id, "actor": actor_id, "key": command_key},
        )
        .mappings()
        .one_or_none()
    )
    if existing is None:
        return None
    if bytes(existing["request_digest"]) != request_digest:
        raise ApiError(
            409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was reused with a different request."
        )
    return _approval_view(existing)


def _lock_financial_revision(db: Connection, business_id: UUID) -> int:
    # Follow evaluation's lock order so revision updates and approval serialize.
    revision = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR SHARE"),
        {"business": business_id},
    ).scalar_one_or_none()
    if revision is None:
        raise ApiError(403, "BUSINESS_FORBIDDEN", "Business access is unavailable.")
    return revision


def _lock_bundle_order(
    db: Connection, business_id: UUID, bundle: RowMapping
) -> RowMapping:
    financial_revision = _lock_financial_revision(db, business_id)
    return (
        db.execute(
            text("""
            SELECT o.version, o.input_version, o.confirmed_snapshot_id, o.live_evaluation_id,
                   CAST(:revision AS bigint) AS financial_revision, s.payload AS snapshot_payload
            FROM mobile.order_draft AS o
            LEFT JOIN mobile.input_snapshot AS s
              ON (s.business_id, s.order_id, s.id) = (o.business_id, o.id, o.confirmed_snapshot_id)
            WHERE o.business_id = :business AND o.id = :order
            FOR UPDATE OF o
        """),
            {"business": business_id, "order": bundle["order_id"], "revision": financial_revision},
        )
        .mappings()
        .one()
    )


def _validate_bundle(
    db: Connection,
    order_state: RowMapping,
    bundle: RowMapping,
    body: ApproveBundleRequest | ExecuteBundleRequest,
) -> datetime:
    if (
        order_state["version"],
        order_state["input_version"],
        order_state["financial_revision"],
    ) != (
        body.expected_version,
        body.expected_input_version,
        body.expected_financial_revision,
    ) or _is_bundle_stale(order_state, bundle):
        raise ApiError(409, "STALE_INPUT_VERSION", "Inputs changed. Prepare a fresh bundle.")

    if _has_newer_bundle(db, bundle):
        raise ApiError(409, "BUNDLE_SUPERSEDED", "A newer bundle has been prepared for this order.")

    now = db.execute(text("SELECT clock_timestamp()")).scalar_one()
    if bundle["expires_at"] <= now:
        raise ApiError(409, "BUNDLE_EXPIRED", "Bundle has expired.")

    if not hmac.compare_digest(bytes(bundle["bundle_hash"]).hex(), body.bundle_hash):
        raise ApiError(409, "BUNDLE_HASH_MISMATCH", "Bundle hash does not match.")

    return now


def approve_bundle(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    session_digest: bytes,
    command_key: UUID,
    bundle_id: UUID,
    body: ApproveBundleRequest,
) -> ApprovalView:
    if body.bundle_id != bundle_id:
        raise ApiError(422, "BUNDLE_ID_MISMATCH", "Bundle ID in body does not match path.")

    request_digest = sha256(_canonical_json_bytes(body.model_dump(mode="json"))).digest()
    replayed = _find_idempotent_approval(db, business_id, actor_id, command_key, request_digest)
    if replayed is not None:
        return replayed

    bundle = _load_bundle_row(db, business_id, bundle_id)
    if bundle is None:
        raise ApiError(404, "BUNDLE_NOT_FOUND", "Bundle not found.")

    order_state = _lock_bundle_order(db, business_id, bundle)
    replayed = _find_idempotent_approval(db, business_id, actor_id, command_key, request_digest)
    if replayed is not None:
        return replayed

    _validate_bundle(db, order_state, bundle, body)
    if _load_approval_row(db, business_id, bundle_id) is not None:
        raise ApiError(409, "BUNDLE_ALREADY_APPROVED", "Bundle has already been approved.")

    consumed = db.execute(
        text("""
        UPDATE mobile.step_up_grant
        SET consumed_at = clock_timestamp()
        WHERE id = :grant_id
          AND business_id = :business
          AND user_id = :user
          AND session_token_digest = :session_digest
          AND bundle_id = :bundle_id
          AND purpose = :purpose
          AND bundle_hash = :bundle_hash
          AND consumed_at IS NULL
          AND expires_at > clock_timestamp()
        RETURNING id
    """),
        {
            "grant_id": body.step_up_grant_id,
            "business": business_id,
            "user": actor_id,
            "session_digest": session_digest,
            "bundle_id": bundle_id,
            "purpose": bundle["purpose"],
            "bundle_hash": bytes.fromhex(body.bundle_hash),
        },
    ).scalar_one_or_none()
    if consumed is None:
        raise ApiError(403, "STEP_UP_INVALID", "Step-up verification is invalid or expired.")

    approval_id = uuid4()
    try:
        with db.begin_nested():
            row = (
                db.execute(
                    text("""
                    INSERT INTO mobile.bundle_approval (
                        id, business_id, bundle_id, order_id, bundle_hash,
                        decision, step_up_grant_id, approved_by, command_key, request_digest
                    ) VALUES (
                        :id, :business, :bundle_id, :order_id, :bundle_hash,
                        'approved', :grant_id, :approved_by, :command_key, :request_digest
                    )
                    RETURNING *
                """),
                    {
                        "id": approval_id,
                        "business": business_id,
                        "bundle_id": bundle_id,
                        "order_id": bundle["order_id"],
                        "bundle_hash": bytes.fromhex(body.bundle_hash),
                        "grant_id": body.step_up_grant_id,
                        "approved_by": actor_id,
                        "command_key": command_key,
                        "request_digest": request_digest,
                    },
                )
                .mappings()
                .one()
            )
            db.execute(
                text("""
                INSERT INTO mobile.audit_log (
                    id, business_id, actor_id, action, order_id, payload
                ) VALUES (
                    :id, :business, :actor, 'approve_action_bundle', :order_id,
                    CAST(:payload AS jsonb)
                )
            """),
                {
                    "id": uuid4(),
                    "business": business_id,
                    "actor": actor_id,
                    "order_id": bundle["order_id"],
                    "payload": json.dumps(
                        {
                            "approval_id": str(approval_id),
                            "bundle_id": str(bundle_id),
                            "bundle_hash": body.bundle_hash,
                            "step_up_grant_id": str(body.step_up_grant_id),
                        }
                    ),
                },
            )
    except IntegrityError as exc:
        replayed = _find_idempotent_approval(
            db, business_id, actor_id, command_key, request_digest
        )
        if replayed is not None:
            return replayed
        raise ApiError(409, "BUNDLE_ALREADY_APPROVED", "Bundle has already been approved.") from exc

    return _approval_view(row)


def _find_idempotent_execution(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    command_key: UUID,
    request_digest: bytes,
) -> ExecutionRunView | None:
    existing = (
        db.execute(
            text("""
            SELECT * FROM mobile.execution_run
            WHERE business_id = :business AND executed_by = :actor AND command_key = :key
        """),
            {"business": business_id, "actor": actor_id, "key": command_key},
        )
        .mappings()
        .one_or_none()
    )
    if existing is None:
        return None
    if bytes(existing["request_digest"]) != request_digest:
        raise ApiError(
            409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was reused with a different request."
        )
    return _execution_run_view(existing)


def execute_bundle(
    db: Connection,
    business_id: UUID,
    actor_id: UUID,
    command_key: UUID,
    bundle_id: UUID,
    body: ExecuteBundleRequest,
) -> ExecutionRunView:
    request_digest = sha256(
        _canonical_json_bytes({"bundle_id": str(bundle_id), **body.model_dump(mode="json")})
    ).digest()
    replayed = _find_idempotent_execution(db, business_id, actor_id, command_key, request_digest)
    if replayed is not None:
        return replayed

    bundle = _load_bundle_row(db, business_id, bundle_id)
    if bundle is None:
        raise ApiError(404, "BUNDLE_NOT_FOUND", "Bundle not found.")

    order_state = _lock_bundle_order(db, business_id, bundle)
    replayed = _find_idempotent_execution(db, business_id, actor_id, command_key, request_digest)
    if replayed is not None:
        return replayed

    existing = _load_execution_row(db, business_id, bundle_id)
    if existing is not None and bytes(existing["request_digest"]) == request_digest:
        return _execution_run_view(existing)

    now = _validate_bundle(db, order_state, bundle, body)
    approval = _load_approval_row(db, business_id, bundle_id)
    if approval is None:
        raise ApiError(409, "BUNDLE_NOT_APPROVED", "Bundle must be approved before execution.")
    if approval["id"] != body.approval_id:
        raise ApiError(409, "APPROVAL_MISMATCH", "Approval ID does not match the approved bundle.")

    if existing is not None:
        raise ApiError(409, "BUNDLE_ALREADY_EXECUTED", "Bundle has already been executed.")

    run_id = uuid4()
    receipt = {
        "mode": "sandbox",
        "simulated_transport": "none",
        "channel": "email",
        "purpose": "send_message",
        "recipient": bundle["recipient"],
        "subject": bundle["subject"],
        "bundle_hash": body.bundle_hash,
        "approval_id": str(approval["id"]),
        "recorded_at": now.astimezone(UTC).isoformat(),
    }
    try:
        with db.begin_nested():
            row = (
                db.execute(
                    text("""
                    INSERT INTO mobile.execution_run (
                        id, business_id, bundle_id, approval_id, order_id, bundle_hash,
                        purpose, channel, sandbox_mode, status,
                        recipient, subject, body, receipt,
                        executed_by, command_key, request_digest, executed_at
                    ) VALUES (
                        :id, :business, :bundle_id, :approval_id, :order_id, :bundle_hash,
                        'send_message', 'email', true, 'recorded',
                        :recipient, :subject, :body, CAST(:receipt AS jsonb),
                        :executed_by, :command_key, :request_digest, :executed_at
                    )
                    RETURNING *
                """),
                    {
                        "id": run_id,
                        "business": business_id,
                        "bundle_id": bundle_id,
                        "approval_id": approval["id"],
                        "order_id": bundle["order_id"],
                        "bundle_hash": bytes.fromhex(body.bundle_hash),
                        "recipient": bundle["recipient"],
                        "subject": bundle["subject"],
                        "body": bundle["body"],
                        "receipt": json.dumps(receipt),
                        "executed_by": actor_id,
                        "command_key": command_key,
                        "request_digest": request_digest,
                        "executed_at": now,
                    },
                )
                .mappings()
                .one()
            )
            db.execute(
                text("""
                INSERT INTO mobile.audit_log (
                    id, business_id, actor_id, action, order_id, payload
                ) VALUES (
                    :id, :business, :actor, 'execute_action_bundle', :order_id,
                    CAST(:payload AS jsonb)
                )
            """),
                {
                    "id": uuid4(),
                    "business": business_id,
                    "actor": actor_id,
                    "order_id": bundle["order_id"],
                    "payload": json.dumps(
                        {
                            "execution_run_id": str(run_id),
                            "bundle_id": str(bundle_id),
                            "approval_id": str(approval["id"]),
                            "bundle_hash": body.bundle_hash,
                            "sandbox_mode": True,
                            "status": "recorded",
                        }
                    ),
                },
            )
    except IntegrityError as exc:
        if exc.orig.diag.constraint_name != "execution_run_business_id_executed_by_command_key_key":
            raise
        replayed = _find_idempotent_execution(
            db, business_id, actor_id, command_key, request_digest
        )
        if replayed is not None:
            return replayed
        raise

    return _execution_run_view(row)


def get_execution_run(db: Connection, business_id: UUID, run_id: UUID) -> ExecutionRunView:
    row = (
        db.execute(
            text("""
            SELECT * FROM mobile.execution_run
            WHERE business_id = :business AND id = :run_id
        """),
            {"business": business_id, "run_id": run_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "EXECUTION_RUN_NOT_FOUND", "Execution run not found.")
    return _execution_run_view(row)
