import asyncio
import hmac
import json
import logging
from base64 import urlsafe_b64encode
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID, uuid4

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import SQLAlchemyError

from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.identity import token_digest

logger = logging.getLogger(__name__)


class AccountMailSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ORDERFIT_MOBILE_ACCOUNT_MAIL_", env_ignore_empty=True, hide_input_in_errors=True
    )
    enabled: bool = False
    origin: str = ""
    sender: str = ""
    resend_api_key: SecretStr | None = None
    token_key: SecretStr | None = None

    @model_validator(mode="after")
    def validate_delivery(self) -> "AccountMailSettings":
        if not self.enabled:
            return self
        origin = urlsplit(self.origin)
        loopback = origin.hostname in {"127.0.0.1", "localhost", "::1"}
        if (
            not origin.hostname
            or origin.username is not None
            or origin.password is not None
            or origin.path not in {"", "/"}
            or origin.query
            or origin.fragment
            or (origin.scheme != "https" and not (loopback and origin.scheme == "http"))
            or any(ord(char) < 33 for char in self.origin)
        ):
            raise ValueError("Account mail needs a trusted HTTPS application origin")
        if not self.sender or "@" not in self.sender or "\r" in self.sender or "\n" in self.sender:
            raise ValueError("Account mail needs a configured sender")
        if self.resend_api_key is None or not self.resend_api_key.get_secret_value().strip():
            raise ValueError("Account mail needs a Resend API key")
        if self.token_key is None or len(self.token_key.get_secret_value().encode()) < 32:
            raise ValueError("Account mail needs a stable secret of at least 32 random bytes")
        self.origin = self.origin.rstrip("/")
        return self

    def fingerprint(self, purpose: str, value: str) -> bytes:
        if not self.enabled or self.token_key is None:
            raise ApiError(503, "ACCOUNT_EMAIL_UNAVAILABLE", "Account email is unavailable.")
        return hmac.digest(
            self.token_key.get_secret_value().encode(), f"{purpose}:{value}".encode(), "sha256"
        )


@dataclass(frozen=True)
class AccountEmail:
    id: UUID
    recipient: str
    subject: str
    content: str


class MailFailure(Exception):
    def __init__(self, *, retryable: bool):
        self.retryable = retryable


MailSender = Callable[[AccountEmail], None]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def resend_sender(settings: AccountMailSettings) -> MailSender:
    def send(email: AccountEmail) -> None:
        assert settings.resend_api_key is not None
        request = Request(
            "https://api.resend.com/emails",
            data=json.dumps(
                {
                    "from": settings.sender,
                    "to": [email.recipient],
                    "subject": email.subject,
                    "text": email.content,
                }
            ).encode(),
            headers={
                "Authorization": f"Bearer {settings.resend_api_key.get_secret_value()}",
                "Content-Type": "application/json",
                "Idempotency-Key": f"account-mail/{email.id}",
                "User-Agent": "OrderFit account mail",
            },
            method="POST",
        )
        try:
            with build_opener(_NoRedirect()).open(request, timeout=10) as response:
                if not 200 <= response.status < 300:
                    raise MailFailure(retryable=False)
        except HTTPError as exc:
            raise MailFailure(retryable=exc.code in {408, 425, 429} or exc.code >= 500) from None
        except (URLError, TimeoutError, OSError):
            raise MailFailure(retryable=True) from None

    return send


def _link_token(settings: AccountMailSettings, job_id: UUID, kind: str) -> str:
    return urlsafe_b64encode(settings.fingerprint(f"link:{kind}", str(job_id))).decode().rstrip("=")


def enqueue_account_mail(
    db: Connection,
    settings: AccountMailSettings,
    *,
    kind: str,
    recipient: str,
    lang: str,
    command: UUID,
    user_id: UUID | None = None,
) -> None:
    key = settings.fingerprint(f"recipient:{kind}", recipient)
    if kind != "password_changed":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:scope)"),
            {
                "scope": int.from_bytes(key[:8], signed=True),
            },
        )
        limited = db.scalar(
            text("""
            SELECT count(*) >= 3 OR coalesce(
                max(created_at) > clock_timestamp() - interval '1 minute', false
            )
            FROM mobile.account_mail
            WHERE kind = :kind AND recipient_key = :key
              AND created_at > clock_timestamp() - interval '15 minutes'
        """),
            {"kind": kind, "key": key},
        )
        if limited:
            return
    db.execute(
        text("""
        INSERT INTO mobile.account_mail (
            id, kind, recipient, recipient_key, lang, command_key, user_id, expires_at
        )
        VALUES (:id, :kind, :recipient, :key, :lang, :command, :user,
                clock_timestamp() + make_interval(mins => :minutes))
        ON CONFLICT (kind, recipient_key, command_key) DO NOTHING
    """),
        {
            "id": uuid4(),
            "kind": kind,
            "recipient": recipient,
            "key": key,
            "lang": lang,
            "command": command,
            "user": user_id,
            "minutes": 30 if kind == "reset" else 1440,
        },
    )


def _message(settings: AccountMailSettings, row, token: str) -> AccountEmail:
    kind = row["kind"]
    if kind == "reset":
        subject = "Reset your OrderFit password"
        content = "Use this link within 30 minutes to choose a new password."
        if row["lang"] == "bn":
            subject = "OrderFit পাসওয়ার্ড রিসেট করুন"
            content = "নতুন পাসওয়ার্ড দিতে ৩০ মিনিটের মধ্যে এই লিংকটি খুলুন।"
        content += f"\n\n{settings.origin}/auth/reset-password#token={token}"
    elif kind == "verify":
        subject = "Verify your OrderFit email"
        content = "Sign in to OrderFit and confirm this link within 24 hours."
        if row["lang"] == "bn":
            subject = "OrderFit ইমেইল যাচাই করুন"
            content = "OrderFit-এ সাইন ইন করে ২৪ ঘণ্টার মধ্যে এই লিংকটি নিশ্চিত করুন।"
        content += f"\n\n{settings.origin}/auth/verify-email#token={token}"
    else:
        subject = "Your OrderFit password changed"
        content = "Your password was changed and previous sessions were signed out."
        if row["lang"] == "bn":
            subject = "আপনার OrderFit পাসওয়ার্ড বদলেছে"
            content = "আপনার পাসওয়ার্ড বদলানো হয়েছে এবং আগের সেশনগুলো বন্ধ করা হয়েছে।"
    return AccountEmail(row["id"], row["recipient"], subject, content)


def _prepare_token(engine: Engine, job, lease: UUID, digest: bytes) -> bool:
    with engine.begin() as db:
        user = (
            db.execute(
                text("""
            SELECT id, email_verified_at FROM mobile.app_user
            WHERE email = :recipient FOR NO KEY UPDATE
        """),
                dict(job),
            )
            .mappings()
            .one_or_none()
        )
        if user is None or (job["kind"] == "reset" and user["email_verified_at"] is None):
            return False
        if job["kind"] == "verify" and (
            user["id"] != job["user_id"] or user["email_verified_at"] is not None
        ):
            return False
        wrote = db.scalar(
            text("""
            UPDATE mobile.account_mail AS mail SET token_digest = :digest, user_id = :user
            WHERE mail.id = :id AND mail.lease = :lease AND mail.expires_at > clock_timestamp()
              AND mail.superseded_at IS NULL AND mail.consumed_at IS NULL
              AND (mail.token_digest IS NULL OR mail.token_digest = :digest)
              AND NOT EXISTS (
                SELECT FROM mobile.account_mail newer
                WHERE newer.user_id = :user AND newer.kind = mail.kind
                    AND (newer.created_at, newer.id) > (mail.created_at, mail.id)
                    AND newer.token_digest IS NOT NULL
              )
            RETURNING mail.id
        """),
            {"digest": digest, "user": user["id"], "id": job["id"], "lease": lease},
        )
        if wrote is None:
            return False
        db.execute(
            text("""
            UPDATE mobile.account_mail SET superseded_at = clock_timestamp()
            WHERE user_id = :user AND kind = :kind AND id != :id AND
              (created_at, id) < (:created_at, :id)
              AND superseded_at IS NULL AND consumed_at IS NULL
        """),
            {"user": user["id"], "kind": job["kind"], **dict(job)},
        )
        return True


def dispatch_account_mail(
    engine: Engine,
    settings: AccountMailSettings,
    send: MailSender,
) -> bool:
    lease = uuid4()
    with engine.begin() as db:
        job = (
            db.execute(
                text("""
            WITH candidate AS (
                SELECT id FROM mobile.account_mail
                WHERE status IN ('queued', 'sending')
                  AND attempts < 5 AND expires_at > clock_timestamp()
                  AND next_attempt_at <= clock_timestamp() AND superseded_at IS NULL
                ORDER BY next_attempt_at, id LIMIT 1 FOR UPDATE SKIP LOCKED
            )
            UPDATE mobile.account_mail mail
            SET status = 'sending', lease = :lease, attempts = attempts + 1,
                next_attempt_at = clock_timestamp() + interval '1 minute'
            FROM candidate WHERE mail.id = candidate.id
            RETURNING mail.id, kind, recipient, lang, user_id, attempts, created_at
        """),
                {"lease": lease},
            )
            .mappings()
            .one_or_none()
        )
    if job is None:
        return False

    state = "skipped"
    token = _link_token(settings, job["id"], job["kind"])
    if job["kind"] == "password_changed" or _prepare_token(engine, job, lease, token_digest(token)):
        try:
            send(_message(settings, job, token))
            state = "sent"
        except MailFailure as exc:
            state = "queued" if exc.retryable and job["attempts"] < 5 else "failed"
            logger.warning("Account mail delivery deferred or failed kind=%s", job["kind"])
    with engine.begin() as db:
        db.execute(
            text("""
            UPDATE mobile.account_mail
            SET status = :state, lease = NULL,
                next_attempt_at = clock_timestamp() + make_interval(secs => :delay)
            WHERE id = :id AND lease = :lease
        """),
            {
                "state": state,
                "delay": 15 * (2 ** (job["attempts"] - 1)),
                "id": job["id"],
                "lease": lease,
            },
        )
    return True


@asynccontextmanager
async def account_mail_worker(engine: Engine, settings: AccountMailSettings, send: MailSender):
    stop = asyncio.Event()

    def tick(cleanup: bool) -> None:
        if cleanup:
            with engine.begin() as db:
                db.execute(
                    text("""
                    DELETE FROM mobile.account_mail
                    WHERE created_at < clock_timestamp() - interval '48 hours'
                """)
                )
        for _ in range(5):
            if not dispatch_account_mail(engine, settings, send):
                break

    async def work() -> None:
        iteration = 0
        while not stop.is_set():
            try:
                await asyncio.to_thread(tick, iteration % 60 == 0)
            except SQLAlchemyError:
                logger.warning("Account mail storage unavailable")
            iteration += 1
            try:
                await asyncio.wait_for(stop.wait(), timeout=5)
            except TimeoutError:
                pass

    task = asyncio.create_task(work())
    try:
        yield
    finally:
        stop.set()
        await task
