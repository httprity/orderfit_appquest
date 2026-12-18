import hmac
from uuid import UUID

from argon2 import exceptions
from sqlalchemy import Connection, Engine, text

from orderfit_mobile.contracts.recovery import ResetConfirmation, ResetRequest, VerificationRequest
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.account_mail import AccountMailSettings, enqueue_account_mail
from orderfit_mobile.services.identity import (
    PASSWORDS,
    _admit_windows,
    authenticate,
    lock_account_credentials,
    token_digest,
)


def _admit(
    engine: Engine,
    settings: AccountMailSettings,
    peer: str,
    purpose: str,
    target: str | None = None,
) -> None:
    scopes = [(settings.fingerprint(f"{purpose}:peer", peer), 60)]
    if target is not None:
        scopes.append((settings.fingerprint(f"{purpose}:target", target), 15))
    _admit_windows(engine, scopes, "AUTH_RATE_LIMIT", "Too many account recovery attempts.")


def request_password_reset(
    engine: Engine, settings: AccountMailSettings, body: ResetRequest, command: UUID, peer: str
) -> None:
    _admit(engine, settings, peer, "reset-request")
    with engine.begin() as db:
        enqueue_account_mail(
            db,
            settings,
            kind="reset",
            recipient=body.email.lower(),
            lang=body.lang,
            command=command,
        )


def request_verification(
    engine: Engine,
    settings: AccountMailSettings,
    body: VerificationRequest,
    command: UUID,
    session: bytes,
    peer: str,
) -> None:
    _admit(engine, settings, peer, "verify-request", session.hex())
    query = """
        SELECT u.id, u.email, u.password_hash, u.email_verified_at
        FROM mobile.session s JOIN mobile.app_user u ON u.id = s.user_id
        WHERE s.token_digest = :session AND s.expires_at > clock_timestamp()
          AND s.issued_at > clock_timestamp() - interval '5 minutes'
    """
    with engine.connect() as db:
        current = db.execute(text(query), {"session": session}).mappings().one_or_none()
    if current is None:
        raise ApiError(403, "REAUTHENTICATION_REQUIRED", "Sign in again to verify your email.")
    try:
        valid = PASSWORDS.verify(current["password_hash"], body.password.get_secret_value())
    except (exceptions.VerificationError, exceptions.InvalidHashError):
        valid = False
    if not valid:
        raise ApiError(401, "INVALID_CREDENTIALS", "Password is incorrect.")

    with engine.begin() as db:
        db.execute(
            text("SELECT id FROM mobile.app_user WHERE id = :id FOR NO KEY UPDATE"),
            {"id": current["id"]},
        )
        user = db.execute(text(query), {"session": session}).mappings().one_or_none()
        if user is None or user["password_hash"] != current["password_hash"]:
            raise ApiError(403, "REAUTHENTICATION_REQUIRED", "Sign in again to verify your email.")
        authenticate(db, session)
        if user["email_verified_at"] is None:
            enqueue_account_mail(
                db,
                settings,
                kind="verify",
                recipient=user["email"],
                lang=body.lang,
                command=command,
                user_id=user["id"],
            )


def _invalid_link(kind: str) -> ApiError:
    code = "RECOVERY_LINK_INVALID" if kind == "reset" else "VERIFICATION_LINK_INVALID"
    return ApiError(400, code, "The link is unavailable. Request a new link.")


def _lock_account(db: Connection, digest: bytes, kind: str):
    user_id = db.scalar(
        text("""
            SELECT user_id FROM mobile.account_mail WHERE token_digest = :digest AND kind = :kind
        """),
        {"digest": digest, "kind": kind},
    )
    if user_id is None:
        raise _invalid_link(kind)
    lock_account_credentials(db, user_id)
    account = (
        db.execute(
            text("""
        SELECT u.id, u.email, u.email_verified_at FROM mobile.account_mail m
        JOIN mobile.app_user u ON u.id = m.user_id
        WHERE m.token_digest = :digest AND m.kind = :kind AND m.recipient = u.email
        FOR NO KEY UPDATE OF u
    """),
            {"digest": digest, "kind": kind},
        )
        .mappings()
        .one_or_none()
    )
    if account is None or (kind == "reset" and account["email_verified_at"] is None):
        raise _invalid_link(kind)
    return account


def _consume(
    db: Connection,
    digest: bytes,
    kind: str,
    command: UUID,
    confirmation: bytes,
):
    row = (
        db.execute(
            text("""
        SELECT id, lang, confirmed_key, confirmed_digest,
               consumed_at > clock_timestamp() - interval '24 hours' AS replayable
        FROM mobile.account_mail WHERE token_digest = :digest AND kind = :kind
    """),
            {"digest": digest, "kind": kind},
        )
        .mappings()
        .one()
    )
    if row["replayable"] and row["confirmed_key"] == command:
        if not hmac.compare_digest(row["confirmed_digest"], confirmation):
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This request key has already been used.")
        return None
    consumed = db.scalar(
        text("""
        UPDATE mobile.account_mail
        SET consumed_at = clock_timestamp(), confirmed_key = :command,
            confirmed_digest = :confirmation
        WHERE id = :id AND consumed_at IS NULL AND superseded_at IS NULL
            AND expires_at > clock_timestamp()
        RETURNING id
    """),
        {"command": command, "confirmation": confirmation, "id": row["id"]},
    )
    if consumed is None:
        raise _invalid_link(kind)
    return row


def _invalidate_links(
    db: Connection,
    settings: AccountMailSettings,
    account,
    kind: str,
) -> None:
    key = settings.fingerprint(f"recipient:{kind}", account["email"])
    db.execute(
        text("""
        UPDATE mobile.account_mail SET superseded_at = clock_timestamp()
        WHERE recipient_key = :key AND kind = :kind
          AND consumed_at IS NULL AND superseded_at IS NULL
    """),
        {"key": key, "kind": kind},
    )


def verify_email(
    engine: Engine,
    settings: AccountMailSettings,
    token: str,
    command: UUID,
    session: bytes,
    peer: str,
) -> None:
    digest = token_digest(token)
    _admit(engine, settings, peer, "verify-confirm", digest.hex())
    confirmation = settings.fingerprint("verify-confirm", digest.hex())
    with engine.begin() as db:
        account = _lock_account(db, digest, "verify")
        if authenticate(db, session) != account["id"]:
            raise _invalid_link("verify")
        if _consume(db, digest, "verify", command, confirmation) is None:
            return
        db.execute(
            text("""
            UPDATE mobile.app_user SET email_verified_at = clock_timestamp() WHERE id = :user
        """),
            {"user": account["id"]},
        )
        _invalidate_links(db, settings, account, "reset")


def reset_password(
    engine: Engine,
    settings: AccountMailSettings,
    body: ResetConfirmation,
    command: UUID,
    peer: str,
) -> None:
    digest = token_digest(body.token.get_secret_value())
    _admit(engine, settings, peer, "reset-confirm", digest.hex())
    password = body.password.get_secret_value()
    confirmation = settings.fingerprint("reset-confirm", f"{digest.hex()}:{password}")
    # Reject unknown values before allocating Argon2 memory or locking the account.
    with engine.connect() as db:
        eligible = db.scalar(
            text("""
            SELECT EXISTS(SELECT FROM mobile.account_mail WHERE token_digest = :digest
                AND kind = 'reset' AND (
                    (superseded_at IS NULL AND consumed_at IS NULL
                        AND expires_at > clock_timestamp())
                    OR (confirmed_key = :command
                        AND consumed_at > clock_timestamp() - interval '24 hours')
                ))
        """),
            {"digest": digest, "command": command},
        )
    if not eligible:
        raise _invalid_link("reset")
    password_hash = PASSWORDS.hash(password)

    with engine.begin() as db:
        account = _lock_account(db, digest, "reset")
        consumed = _consume(db, digest, "reset", command, confirmation)
        if consumed is None:
            return
        db.execute(
            text("UPDATE mobile.app_user SET password_hash = :hash WHERE id = :user"),
            {
                "hash": password_hash,
                "user": account["id"],
            },
        )
        db.execute(
            text("DELETE FROM mobile.session WHERE user_id = :user"), {"user": account["id"]}
        )
        _invalidate_links(db, settings, account, "reset")
        _invalidate_links(db, settings, account, "verify")
        enqueue_account_mail(
            db,
            settings,
            kind="password_changed",
            recipient=account["email"],
            lang=consumed["lang"],
            command=consumed["id"],
            user_id=account["id"],
        )
