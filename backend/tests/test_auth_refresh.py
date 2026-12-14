"""Refresh-token endpoints (Day 30): login, POST /auth/refresh, logout and revocation."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import cli
from app.core.config import settings
from app.main import app
from app.models.audit import AuditLog
from app.models.sessions import RefreshToken
from app.services.refresh_tokens import hash_token
from tests.conftest import TEST_PASSWORD

API = settings.API_V1_PREFIX
client = TestClient(app)


def login(email: str) -> dict:
    response = client.post(f"{API}/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["data"]


def refresh(token: str):
    return client.post(f"{API}/auth/refresh", json={"refresh_token": token})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def outside_grace(db, token: str) -> None:
    db.expire_all()
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(token)))
    row.used_at = datetime.now(timezone.utc) - timedelta(seconds=settings.REFRESH_TOKEN_REUSE_GRACE_SECONDS + 5)
    db.commit()


def test_login_also_returns_a_refresh_token(make_user):
    user = make_user("SALES")

    data = login(user.email)

    # The existing fields are unchanged; the session fields are additions.
    assert {"access_token", "token_type", "user"} <= data.keys()
    assert data["token_type"] == "bearer"
    assert isinstance(data["refresh_token"], str) and len(data["refresh_token"]) >= 43
    expires = datetime.fromisoformat(data["refresh_expires_at"])
    assert timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS - 1) < expires - datetime.now(timezone.utc)


def test_refresh_returns_a_working_access_token_and_rotates(make_user):
    user = make_user("SALES")
    session = login(user.email)

    response = refresh(session["refresh_token"])

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert response.json()["message"] == "Session refreshed"
    assert data["token_type"] == "bearer"
    assert data["refresh_token"] and data["refresh_token"] != session["refresh_token"]
    assert data["refresh_expires_at"] == session["refresh_expires_at"]
    me = client.get(f"{API}/auth/me", headers=bearer(data["access_token"]))
    assert me.status_code == 200
    assert me.json()["data"]["email"] == user.email
    assert me.json()["data"]["roles"] == ["SALES"]


def test_parallel_refresh_gets_an_access_token_without_a_new_refresh_token(make_user):
    user = make_user()
    token = login(user.email)["refresh_token"]
    first = refresh(token)

    second = refresh(token)

    assert (first.status_code, second.status_code) == (200, 200)
    assert second.json()["data"]["refresh_token"] is None
    assert client.get(f"{API}/auth/me", headers=bearer(second.json()["data"]["access_token"])).status_code == 200
    assert refresh(first.json()["data"]["refresh_token"]).status_code == 200


def test_reused_refresh_token_ends_the_session_and_is_audited(db, make_user):
    user = make_user()
    token = login(user.email)["refresh_token"]
    replacement = refresh(token).json()["data"]["refresh_token"]
    outside_grace(db, token)

    reused = refresh(token)

    assert reused.status_code == 401
    assert reused.json()["detail"] == "Invalid or expired refresh token"
    assert refresh(replacement).status_code == 401
    db.expire_all()
    [event] = db.scalars(select(AuditLog).where(AuditLog.action == "REFRESH_TOKEN_REUSED")).all()
    assert event.resource_id == user.id


@pytest.mark.parametrize(
    "body, status",
    [({"refresh_token": "not-a-real-token"}, 401), ({}, 422), ({"refresh_token": ""}, 422), ({"refresh_token": "x" * 257}, 422)],
)
def test_bad_refresh_requests_are_refused(body, status):
    assert client.post(f"{API}/auth/refresh", json=body).status_code == status


def test_access_tokens_cannot_be_used_as_refresh_tokens(make_user):
    user = make_user()
    access = login(user.email)["access_token"]

    assert refresh(access).status_code == 401


def test_logout_with_the_refresh_token_ends_the_session(make_user):
    user = make_user()
    session = login(user.email)
    other = login(user.email)

    response = client.post(
        f"{API}/auth/logout", json={"refresh_token": session["refresh_token"]}, headers=bearer(session["access_token"])
    )

    assert response.status_code == 200
    assert refresh(session["refresh_token"]).status_code == 401
    assert refresh(other["refresh_token"]).status_code == 200  # other devices stay signed in


def test_logout_without_a_body_still_works(make_user):
    user = make_user()
    session = login(user.email)

    assert client.post(f"{API}/auth/logout", headers=bearer(session["access_token"])).status_code == 200
    assert refresh(session["refresh_token"]).status_code == 200


def test_logout_cannot_end_someone_elses_session(make_user):
    victim, attacker = make_user(), make_user()
    victim_session = login(victim.email)
    attacker_session = login(attacker.email)

    client.post(
        f"{API}/auth/logout",
        json={"refresh_token": victim_session["refresh_token"]},
        headers=bearer(attacker_session["access_token"]),
    )

    assert refresh(victim_session["refresh_token"]).status_code == 200


def test_deactivation_ends_every_session(make_user, admin):
    user = make_user("SALES")
    sessions = [login(user.email)["refresh_token"] for _ in range(2)]

    response = client.put(f"{API}/users/{user.id}/status", json={"is_active": False}, headers=admin.headers)
    assert response.status_code == 200

    for token in sessions:
        assert refresh(token).status_code == 401


def test_password_reset_ends_every_session(db, make_user):
    user = make_user()
    token = login(user.email)["refresh_token"]

    cli.set_password(db, user.email, "A-New-Passw0rd-Here!")

    assert refresh(token).status_code == 401


def test_the_token_is_never_written_to_the_audit_log(db, make_user):
    user = make_user()
    session = login(user.email)
    refreshed = refresh(session["refresh_token"]).json()["data"]
    client.post(f"{API}/auth/logout", json={"refresh_token": refreshed["refresh_token"]}, headers=bearer(refreshed["access_token"]))

    db.expire_all()
    recorded = str([(e.old_values, e.new_values) for e in db.scalars(select(AuditLog))])
    assert session["refresh_token"] not in recorded
    assert refreshed["refresh_token"] not in recorded
