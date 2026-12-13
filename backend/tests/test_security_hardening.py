"""Day 27: security headers, sign-in throttling, timing and production settings."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.api import auth as auth_api
from app.core.config import Settings, settings
from app.main import app
from app.models.audit import AuditLog
from app.services import login_throttle
from tests.conftest import TEST_PASSWORD

API = "/api/v1"
WRONG = "Wrong-Passw0rd!"

client = TestClient(app)


def login(email: str, password: str):
    return client.post(f"{API}/auth/login", json={"email": email, "password": password})


def fail(email: str, times: int) -> None:
    for _ in range(times):
        assert login(email, WRONG).status_code == 401


@pytest.fixture
def limit(monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILURES", 3)
    monkeypatch.setattr(settings, "LOGIN_LOCKOUT_MINUTES", 15)
    return 3


# --------------------------------------------------------------------------- #
# Security headers
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("path", [f"{API}/health", f"{API}/customers", "/", "/docs", "/no-such-page"])
def test_security_headers_on_every_response(path):
    headers = client.get(path).headers

    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
    assert "camera=()" in headers["permissions-policy"]


def test_api_responses_are_not_cached(admin_headers):
    assert client.get(f"{API}/customers", headers=admin_headers).headers["cache-control"] == "no-store"
    assert client.get(f"{API}/health").headers["cache-control"] == "no-store"
    assert "cache-control" not in client.get("/").headers


# --------------------------------------------------------------------------- #
# Sign-in throttling
# --------------------------------------------------------------------------- #

def test_repeated_failures_lock_the_email(make_user, limit):
    user = make_user("ADMIN")
    fail(user.email, limit)

    response = login(user.email, TEST_PASSWORD)  # even the right password

    assert response.status_code == 429
    assert response.json()["detail"] == "Too many failed sign-in attempts. Try again in 15 minutes."
    assert 1 <= int(response.headers["retry-after"]) <= 15 * 60 + 1
    assert "access_token" not in response.text


def test_fewer_failures_than_the_limit_still_sign_in(make_user, limit):
    user = make_user("ADMIN")
    fail(user.email, limit - 1)

    assert login(user.email, TEST_PASSWORD).status_code == 200


def test_a_successful_sign_in_resets_the_count(make_user, limit):
    user = make_user("ADMIN")
    fail(user.email, limit - 1)
    assert login(user.email, TEST_PASSWORD).status_code == 200
    fail(user.email, limit - 1)

    assert login(user.email, TEST_PASSWORD).status_code == 200


def test_the_lock_is_per_email_and_case_insensitive(make_user, limit):
    locked, other = make_user("ADMIN"), make_user("ADMIN")
    fail(locked.email, limit)

    assert login(locked.email.upper(), TEST_PASSWORD).status_code == 429
    assert login(other.email, TEST_PASSWORD).status_code == 200


def test_unknown_emails_are_throttled_too(limit):
    email = "nobody.throttle@example.com"
    fail(email, limit)

    assert login(email, WRONG).status_code == 429


def test_refused_attempts_are_audited_but_not_counted(db, make_user, limit):
    user = make_user("ADMIN")
    fail(user.email, limit)
    for _ in range(4):
        assert login(user.email, WRONG).status_code == 429

    reasons = db.scalars(
        select(AuditLog.new_values["reason"].astext).where(AuditLog.action == "LOGIN_FAILED", AuditLog.resource_id == user.id)
    ).all()
    assert reasons.count(login_throttle.THROTTLED_REASON) == 4
    assert reasons.count("wrong password") == limit
    # The lock ends one window after the counted failures, however many
    # refused attempts followed them.
    later = datetime.now(timezone.utc) + timedelta(minutes=15, seconds=5)
    assert login_throttle.check(db, user.email, user.id, now=later).locked is False


def test_lock_expires_after_the_window(db, make_user, limit):
    user = make_user("ADMIN")
    fail(user.email, limit)

    assert login_throttle.check(db, user.email, user.id).locked is True
    assert login_throttle.check(db, user.email, user.id, now=datetime.now(timezone.utc) + timedelta(minutes=16)).locked is False


def test_throttling_can_be_disabled(make_user, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILURES", 0)
    user = make_user("ADMIN")
    fail(user.email, 8)

    assert login(user.email, TEST_PASSWORD).status_code == 200


def test_default_limit_is_five_failures_in_fifteen_minutes():
    assert Settings.model_fields["LOGIN_MAX_FAILURES"].default == 5
    assert Settings.model_fields["LOGIN_LOCKOUT_MINUTES"].default == 15


# --------------------------------------------------------------------------- #
# Constant-time sign-in for unknown emails
# --------------------------------------------------------------------------- #

def test_unknown_email_still_runs_a_password_check(monkeypatch):
    calls = []
    real = auth_api.verify_password

    def spy(password, hashed):
        calls.append(hashed)
        return real(password, hashed)

    monkeypatch.setattr(auth_api, "verify_password", spy)

    response = login("unknown.timing@example.com", WRONG)

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"
    assert len(calls) == 1 and calls[0].startswith("$argon2")


# --------------------------------------------------------------------------- #
# Production settings
# --------------------------------------------------------------------------- #

GOOD_SECRET = "x" * 48


def build(**values):
    return Settings(_env_file=None, **values)


@pytest.mark.parametrize("secret", ["short", "replace_with_a_secure_secret_that_is_long_enough_123"])
def test_production_refuses_a_weak_jwt_secret(secret):
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        build(APP_ENV="production", JWT_SECRET_KEY=secret)


def test_production_refuses_debug():
    with pytest.raises(ValidationError, match="DEBUG"):
        build(APP_ENV="production", JWT_SECRET_KEY=GOOD_SECRET, DEBUG=True)


def test_production_accepts_safe_settings():
    assert build(APP_ENV="Production", JWT_SECRET_KEY=GOOD_SECRET).APP_ENV == "Production"


def test_development_allows_a_short_secret():
    assert build(APP_ENV="development", JWT_SECRET_KEY="short", DEBUG=True).DEBUG is True
