from contextlib import contextmanager
from hashlib import sha256
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DataError, IntegrityError

from orderfit_mobile.api.main import create_app
from orderfit_mobile.contracts.identity import SignUp
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services import identity


def _signup_payload(**overrides) -> dict:
    base = {
        "email": "Owner@Example.com",
        "password": "correct-horse-battery",
        "business_name": "Rahman Knitwear",
        "currency": "BDT",
    }
    return base | overrides


def _fake_engine_with_windows(peer_limit: int, global_limit: int):
    """In-memory fake SQLAlchemy Engine simulating mobile.signin_window admission."""
    windows: dict[bytes, int] = {}

    class FakeResult:
        def __init__(self, value=None):
            self._value = value

        def scalar_one_or_none(self):
            return self._value

        def scalar_one(self):
            return self._value

        def mappings(self):
            return []

    class FakeConn:
        def execute(self, stmt, params=None):
            sql = str(stmt)
            if "DELETE FROM mobile.signin_window" in sql:
                return FakeResult()
            if "INSERT INTO mobile.signin_window" in sql:
                scope = params["scope"]
                limit = params["limit"]
                current = windows.get(scope, 0)
                if current >= limit:
                    return FakeResult(None)
                windows[scope] = current + 1
                return FakeResult(windows[scope])
            if "INSERT INTO mobile.app_user" in sql:
                return FakeResult()
            if "INSERT INTO mobile.business" in sql:
                return FakeResult()
            if "INSERT INTO mobile.membership" in sql:
                return FakeResult()
            if "SELECT email FROM mobile.app_user" in sql:
                return FakeResult("owner@example.com")
            if "SELECT business_id, role FROM mobile.membership" in sql:
                return FakeResult()
            return FakeResult()

    class FakeEngine:
        @contextmanager
        def begin(self):
            yield FakeConn()

    return FakeEngine(), windows


def test_signup_contract_allows_omitting_unused_compatibility_fields():
    parsed = SignUp.model_validate(_signup_payload())
    assert parsed.full_name is None
    assert parsed.timezone == "Asia/Dhaka"

    compat = SignUp.model_validate(
        _signup_payload(full_name="Nadia Rahman", timezone="Asia/Dhaka")
    )
    assert compat.full_name == "Nadia Rahman"


@pytest.mark.parametrize(
    "bad_name",
    [
        "Rahman\x00Knitwear",
        "Rahman\x07Knitwear",
        "   ",
        "",
    ],
)
def test_signup_http_rejects_database_invalid_business_name_with_typed_422(bad_name):
    app = create_app()
    with TestClient(app) as client:
        app.state.engine = MagicMock()
        response = client.post(
            "/api/v1/auth/mobile/signup",
            json=_signup_payload(business_name=bad_name),
        )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_signup_admits_before_hashing_and_passes_peer(monkeypatch):
    call_order: list[str] = []

    def fake_admit(engine, peer):
        call_order.append(f"admit:{peer}")
        raise ApiError(429, "SIGNUP_LIMIT", "Too many sign-up attempts.", {"Retry-After": "300"})

    class FakePasswords:
        def hash(self, _secret):
            call_order.append("hash")
            return "hashed"

    monkeypatch.setattr(identity, "admit_sign_up", fake_admit)
    monkeypatch.setattr(identity, "PASSWORDS", FakePasswords())

    with pytest.raises(ApiError) as exc_info:
        identity.signup(MagicMock(), SignUp.model_validate(_signup_payload()), peer="203.0.113.10")

    assert exc_info.value.status == 429
    assert exc_info.value.detail.code == "SIGNUP_LIMIT"
    assert call_order == ["admit:203.0.113.10"]


def test_signup_skips_empty_cash_settings_and_saves_a_provided_one(monkeypatch):
    engine, _windows = _fake_engine_with_windows(peer_limit=5, global_limit=20)
    saved = []

    def capture(_db, _business_id, update, *, actor):
        saved.append((update, actor))

    class FakePasswords:
        def hash(self, _secret):
            return "hashed"

    monkeypatch.setattr(identity, "save_cash_settings", capture)
    monkeypatch.setattr(identity, "PASSWORDS", FakePasswords())

    created = identity.signup(
        engine,
        SignUp.model_validate(
            _signup_payload(cash_settings={"opening_cash": None, "reserve_policy": None})
        ),
    )
    assert created.email == "owner@example.com"
    assert saved == []

    cash_owner = identity.signup(
        engine,
        SignUp.model_validate(
            _signup_payload(
                email="cash@example.com",
                cash_settings={
                    "opening_cash": {
                        "amount_minor": "100",
                        "as_of_date": "2026-11-01",
                        "source": "owner",
                    },
                    "reserve_policy": None,
                },
            )
        ),
    )
    assert len(saved) == 1
    update, actor = saved[0]
    assert update.opening_cash.amount_minor == "100"
    assert update.reserve_policy is None
    assert update.expected_financial_revision == 1
    assert actor == cash_owner.user_id


def test_signup_route_enforces_per_source_and_global_limits_and_counts_failures(monkeypatch):
    engine, windows = _fake_engine_with_windows(peer_limit=2, global_limit=3)
    monkeypatch.setattr(identity, "SIGNUP_PEER_LIMIT", 2)
    monkeypatch.setattr(identity, "SIGNUP_GLOBAL_LIMIT", 3)

    # Simulate duplicate-email failure on first attempt, then valid attempts.
    class Orig:
        sqlstate = "23505"

        class diag:
            constraint_name = "app_user_email_key"

    fail_first = True

    @contextmanager
    def failing_then_ok_begin():
        nonlocal fail_first
        with engine.begin.__wrapped__(engine) if hasattr(engine.begin, "__wrapped__") else _noop():
            pass

    real_begin = engine.begin

    @contextmanager
    def controlled_begin():
        with real_begin() as conn:
            orig_execute = conn.execute

            def wrapped_execute(stmt, params=None):
                nonlocal fail_first
                if fail_first and "INSERT INTO mobile.app_user" in str(stmt):
                    fail_first = False
                    raise IntegrityError("dup", params, Orig())
                return orig_execute(stmt, params)

            conn.execute = wrapped_execute
            yield conn

    engine.begin = controlled_begin

    # 1st attempt from peer1 fails with generic 409 EMAIL_IN_USE, but still counts!
    with pytest.raises(ApiError) as dup_exc:
        identity.signup(engine, SignUp.model_validate(_signup_payload()), peer="198.51.100.1")
    assert dup_exc.value.status == 409
    assert dup_exc.value.detail.code == "EMAIL_IN_USE"
    assert dup_exc.value.detail.message == "An account with this email already exists."

    # 2nd attempt from peer1 hits per-source limit (2) -> succeeds if under limit, 3rd fails
    # Wait: 1st attempt used 1 of 2; 2nd attempt uses 2 of 2 -> succeeds
    identity.admit_sign_up(engine, "198.51.100.1")

    # 3rd attempt from peer1 hits per-source limit -> 429 SIGNUP_LIMIT
    with pytest.raises(ApiError) as peer_exc:
        identity.admit_sign_up(engine, "198.51.100.1")
    assert peer_exc.value.status == 429
    assert peer_exc.value.detail.code == "SIGNUP_LIMIT"
    assert peer_exc.value.headers == {"Retry-After": "300"}

    # Different peer succeeds for 3rd global slot
    identity.admit_sign_up(engine, "198.51.100.2")

    # 4th global attempt from yet another peer hits service-wide ceiling (3)
    with pytest.raises(ApiError) as global_exc:
        identity.admit_sign_up(engine, "198.51.100.3")
    assert global_exc.value.status == 429
    assert global_exc.value.detail.code == "SIGNUP_LIMIT"

    # Signin scope is separate from signup scope
    assert sha256(b"peer:198.51.100.1").digest() not in windows
    assert sha256(b"signup:peer:198.51.100.1").digest() in windows
    assert sha256(b"signup:global").digest() in windows


def test_signup_maps_db_data_error_to_typed_422(monkeypatch):
    class FakePasswords:
        def hash(self, _secret):
            return "hashed"

    monkeypatch.setattr(identity, "admit_sign_up", lambda _e, _p: None)
    monkeypatch.setattr(identity, "PASSWORDS", FakePasswords())

    class BadDbEngine:
        @contextmanager
        def begin(self):
            class Conn:
                def execute(self, stmt, params=None):
                    if "INSERT INTO mobile.business" in str(stmt):
                        raise DataError("invalid", params, Exception("invalid name"))
                    return MagicMock()

            yield Conn()

    with pytest.raises(ApiError) as exc_info:
        identity.signup(BadDbEngine(), SignUp.model_validate(_signup_payload()), peer="127.0.0.1")
    assert exc_info.value.status == 422
    assert exc_info.value.detail.code == "INVALID_INPUT"


@contextmanager
def _noop():
    yield
