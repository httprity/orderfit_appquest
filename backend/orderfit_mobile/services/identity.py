from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

from argon2 import PasswordHasher, Type, exceptions
from sqlalchemy import Connection, Engine, text

from orderfit_mobile.contracts.identity import MembershipView, MobileSession, SessionView, SignIn
from orderfit_mobile.errors import ApiError

PASSWORDS = PasswordHasher(
    type=Type.ID, memory_cost=65536, time_cost=3, parallelism=4, hash_len=32, salt_len=16
)
DUMMY_HASH = PASSWORDS.hash("timing-padding-for-a-missing-account")


def admit_sign_in(engine: Engine, email: str, peer: str) -> None:
    # Commit admission before password verification so failed attempts count as well.
    scopes = [(sha256(f"email:{email}".encode()).digest(), 10)]
    scopes.append((sha256(f"peer:{peer}".encode()).digest(), 60))
    with engine.begin() as db:
        db.execute(
            text("""
            DELETE FROM mobile.signin_window WHERE starts_at < now() - interval '20 minutes'
        """)
        )
        for scope, limit in scopes:
            admitted = db.execute(
                text("""
                INSERT INTO mobile.signin_window (scope, starts_at, attempts)
                VALUES (:scope, date_bin('5 minutes', now(), '2000-01-01'::timestamptz), 1)
                ON CONFLICT (scope, starts_at) DO UPDATE
                    SET attempts = signin_window.attempts + 1
                    WHERE signin_window.attempts < :limit
                RETURNING attempts
            """),
                {"scope": scope, "limit": limit},
            ).scalar_one_or_none()
            if admitted is None:
                raise ApiError(
                    429, "SIGNIN_LIMIT", "Too many sign-in attempts.", {"Retry-After": "300"}
                )


def signin(engine: Engine, body: SignIn, peer: str) -> MobileSession:
    email = body.email.lower()
    admit_sign_in(engine, email, peer)
    with engine.connect() as db:
        user = (
            db.execute(
                text("""
            SELECT id, password_hash FROM mobile.app_user WHERE email = :email
        """),
                {"email": email},
            )
            .mappings()
            .one_or_none()
        )
    encoded = DUMMY_HASH if user is None else user["password_hash"]
    try:
        verified = PASSWORDS.verify(encoded, body.password.get_secret_value())
    except (exceptions.VerificationError, exceptions.InvalidHashError):
        verified = False
    if user is None or not verified:
        raise ApiError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.")

    token = token_urlsafe(32)
    with engine.begin() as db:
        created = db.execute(
            text("""
            INSERT INTO mobile.session (token_digest, user_id, expires_at, last_seen_at)
            SELECT :digest, id, now() + interval '8 hours', now()
            FROM mobile.app_user WHERE id = :user AND password_hash = :verified_hash
            RETURNING user_id
        """),
            {
                "digest": token_digest(token),
                "user": user["id"],
                "verified_hash": encoded,
            },
        ).scalar_one_or_none()
        if created is None:
            raise ApiError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.")
        set_scope(db, "user_id", created)
        return MobileSession(token=token, session=session_view(db, created))


def token_digest(token: str) -> bytes:
    return sha256(token.encode("utf-8")).digest()


def set_scope(db: Connection, field: str, value: UUID) -> None:
    db.execute(
        text("SELECT set_config(:setting, :value, true)"),
        {
            "setting": f"mobile.{field}",
            "value": str(value),
        },
    )


def authenticate(db: Connection, digest: bytes) -> UUID:
    user = db.execute(
        text("""
        UPDATE mobile.session SET last_seen_at = clock_timestamp()
        WHERE token_digest = :digest AND expires_at > clock_timestamp()
            AND last_seen_at > clock_timestamp() - interval '30 minutes'
        RETURNING user_id
    """),
        {"digest": digest},
    ).scalar_one_or_none()
    if user is None:
        raise ApiError(
            401, "SESSION_INVALID", "Sign in to continue.", {"WWW-Authenticate": "Bearer"}
        )
    set_scope(db, "user_id", user)
    return user


def session_view(db: Connection, user_id: UUID) -> SessionView:
    email = db.execute(
        text("SELECT email FROM mobile.app_user WHERE id = :user"), {"user": user_id}
    ).scalar_one()
    memberships = db.execute(
        text("""
        SELECT business_id, role FROM mobile.membership WHERE user_id = :user ORDER BY business_id
    """),
        {"user": user_id},
    ).mappings()
    return SessionView(
        user_id=user_id,
        email=email,
        memberships=[MembershipView.model_validate(row) for row in memberships],
    )
