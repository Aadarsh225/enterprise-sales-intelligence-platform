"""Tests for authentication: registration, login, password hashing, JWTs and /auth/me.

Users are stored in the PostgreSQL test database (see conftest.py), which is
emptied before every test. All credentials below are test-only values. Tokens
are signed with the secret the application loads from settings; the secret
itself is never printed or asserted on. The "wrong secret" used for forgery
tests is a test-only constant, unrelated to any real key.
"""
import base64
import json
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import settings
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_access_token,
    verify_password,
)
from app.main import app
from app.models import User


AUTH_URL = f"{settings.API_V1_PREFIX}/auth"
REGISTER_URL = f"{AUTH_URL}/register"
LOGIN_URL = f"{AUTH_URL}/login"
ME_URL = f"{AUTH_URL}/me"

TEST_PASSWORD = "Test-Only-Passw0rd!"
# At least 64 bytes so that PyJWT accepts it for HS512 without an InsecureKeyLengthWarning.
FORGED_SECRET = "test-only-forged-secret-that-is-not-the-real-key-0123456789-abcdefghijklmnop"

INVALID_TOKEN_DETAIL = "Invalid or expired authentication token"
BAD_CREDENTIALS_DETAIL = "Invalid email or password"

# conftest.py has already pointed the application at the test database.
client = TestClient(app)


# --------------------------------------------------------------------------- #
# Fixtures and helpers
# --------------------------------------------------------------------------- #

def user_count(db) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(User))


def stored_user(db, email: str = "test.user@example.com") -> User:
    db.expire_all()
    return db.scalar(select(User).where(User.email == email))


def credentials_for(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def registration_payload(**overrides) -> dict:
    payload = {
        "first_name": "Test",
        "last_name": "User",
        "email": "test.user@example.com",
        "password": TEST_PASSWORD,
    }
    payload.update(overrides)
    return payload


def register(**overrides) -> dict:
    response = client.post(REGISTER_URL, json=registration_payload(**overrides))
    assert response.status_code == 201, response.text
    return response.json()["data"]


def login(email: str = "test.user@example.com", password: str = TEST_PASSWORD):
    return client.post(LOGIN_URL, json={"email": email, "password": password})


def encode(payload: dict, secret: str | None = None, algorithm: str | None = None) -> str:
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY if secret is None else secret,
        algorithm=algorithm or settings.JWT_ALGORITHM,
    )


def future(minutes: int = 5) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


def past(minutes: int = 5) -> datetime:
    return datetime.now(timezone.utc) - timedelta(minutes=minutes)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def tamper_subject(token: str, new_sub: str) -> str:
    """Change the token's payload but keep the original signature."""
    header, payload, signature = token.split(".")
    decoded = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    decoded["sub"] = new_sub
    new_payload = _b64url(json.dumps(decoded, separators=(",", ":")).encode())
    return f"{header}.{new_payload}.{signature}"


# --------------------------------------------------------------------------- #
# 1. Registration
# --------------------------------------------------------------------------- #

def test_register_user_success(db):
    response = client.post(REGISTER_URL, json=registration_payload())

    assert response.status_code == 201
    body = response.json()
    user_id = body["data"].pop("id")
    assert body == {
        "success": True,
        "message": "User registered successfully",
        "data": {
            "first_name": "Test",
            "last_name": "User",
            "email": "test.user@example.com",
            "is_active": True,
        },
    }
    assert stored_user(db).id == uuid.UUID(user_id)


def test_register_response_never_exposes_password_or_hash():
    data = register()

    assert "password" not in data
    assert "password_hash" not in data
    assert TEST_PASSWORD not in json.dumps(data)


def test_register_stores_argon2_hash_not_plain_password(db):
    register()

    stored = stored_user(db)
    assert stored.password_hash != TEST_PASSWORD
    assert stored.password_hash.startswith("$argon2")
    assert verify_password(TEST_PASSWORD, stored.password_hash) is True


def test_register_assigns_distinct_uuid_ids():
    first = register(email="first@example.com")
    second = register(email="second@example.com")

    assert uuid.UUID(first["id"]) != uuid.UUID(second["id"])


def test_registered_user_has_no_roles(db):
    """Registration never grants a role; roles are assigned by an administrator."""
    registered = register()
    token = login().json()["data"]["access_token"]

    response = client.get(f"{settings.API_V1_PREFIX}/customers", headers=bearer(token))

    assert response.status_code == 403
    assert stored_user(db).roles == []
    assert uuid.UUID(registered["id"])


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(registration_payload(email="not-an-email"), id="invalid-email"),
        pytest.param(registration_payload(password="short1!"), id="password-too-short"),
        pytest.param(registration_payload(password="p" * 129), id="password-too-long"),
        pytest.param(registration_payload(first_name="A"), id="first_name-too-short"),
        pytest.param(registration_payload(last_name="B"), id="last_name-too-short"),
        pytest.param({"email": "a@example.com", "password": TEST_PASSWORD}, id="missing-names"),
        pytest.param({"first_name": "Test", "last_name": "User", "email": "a@example.com"}, id="missing-password"),
    ],
)
def test_register_with_invalid_input_returns_422(payload, db):
    response = client.post(REGISTER_URL, json=payload)

    assert response.status_code == 422
    assert user_count(db) == 0


# --------------------------------------------------------------------------- #
# 2. Duplicate registration
# --------------------------------------------------------------------------- #

def test_register_duplicate_email_returns_409(db):
    register()

    response = client.post(
        REGISTER_URL,
        json=registration_payload(first_name="Another", password="Different-Passw0rd!"),
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Email is already registered"
    assert user_count(db) == 1
    # The original account's password still works; it was not overwritten.
    assert login().status_code == 200


# --------------------------------------------------------------------------- #
# 3. Successful login
# --------------------------------------------------------------------------- #

def test_login_success_returns_bearer_token_and_user():
    registered = register()

    response = login()

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Login successful"
    data = body["data"]
    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str) and data["access_token"].count(".") == 2
    assert data["user"] == registered
    assert "password_hash" not in data["user"]


def test_login_token_contains_user_claims():
    registered = register()

    token = login().json()["data"]["access_token"]
    payload = verify_access_token(token)

    assert payload["sub"] == str(registered["id"])
    assert payload["email"] == registered["email"]


# --------------------------------------------------------------------------- #
# 4. Failed login
# --------------------------------------------------------------------------- #

def test_login_with_incorrect_password_returns_401():
    register()

    response = login(password="Wrong-Passw0rd!")

    assert response.status_code == 401
    assert response.json()["detail"] == BAD_CREDENTIALS_DETAIL
    assert "data" not in response.json()


def test_login_with_unknown_email_returns_same_401():
    register()

    response = login(email="nobody@example.com")

    # Same status and message as a wrong password, so accounts can't be enumerated.
    assert response.status_code == 401
    assert response.json()["detail"] == BAD_CREDENTIALS_DETAIL


def test_login_inactive_user_returns_403(db):
    register()
    stored_user(db).is_active = False
    db.commit()

    response = login()

    assert response.status_code == 403
    assert response.json()["detail"] == "User account is inactive"


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"email": "test.user@example.com"}, id="missing-password"),
        pytest.param({"password": TEST_PASSWORD}, id="missing-email"),
        pytest.param({"email": "bad-email", "password": TEST_PASSWORD}, id="invalid-email"),
        pytest.param({"email": "test.user@example.com", "password": "short"}, id="password-too-short"),
    ],
)
def test_login_with_invalid_input_returns_422(payload):
    response = client.post(LOGIN_URL, json=payload)

    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# 5. Password hashing and verification
# --------------------------------------------------------------------------- #

def test_hash_password_returns_argon2_hash():
    hashed = hash_password(TEST_PASSWORD)

    assert hashed != TEST_PASSWORD
    assert hashed.startswith("$argon2id$")


def test_hash_password_is_salted():
    assert hash_password(TEST_PASSWORD) != hash_password(TEST_PASSWORD)


def test_verify_password_accepts_correct_password():
    assert verify_password(TEST_PASSWORD, hash_password(TEST_PASSWORD)) is True


@pytest.mark.parametrize(
    "attempt",
    ["Wrong-Passw0rd!", TEST_PASSWORD.lower(), TEST_PASSWORD + " ", ""],
)
def test_verify_password_rejects_incorrect_password(attempt):
    assert verify_password(attempt, hash_password(TEST_PASSWORD)) is False


# --------------------------------------------------------------------------- #
# 6. JWT creation
# --------------------------------------------------------------------------- #

def test_create_access_token_includes_claims_and_expiry():
    before = datetime.now(timezone.utc)

    token = create_access_token({"sub": "42", "email": "jwt@example.com"})

    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    assert payload["sub"] == "42"
    assert payload["email"] == "jwt@example.com"

    expires_at = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    expected = before + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    assert abs((expires_at - expected).total_seconds()) < 5


def test_create_access_token_uses_configured_algorithm():
    token = create_access_token({"sub": "1"})

    assert jwt.get_unverified_header(token)["alg"] == settings.JWT_ALGORITHM


def test_create_access_token_does_not_mutate_input():
    data = {"sub": "1"}

    create_access_token(data)

    assert data == {"sub": "1"}


# --------------------------------------------------------------------------- #
# 7. JWT verification
# --------------------------------------------------------------------------- #

def test_verify_access_token_returns_payload():
    token = create_access_token({"sub": "7", "email": "verify@example.com"})

    payload = verify_access_token(token)

    assert payload["sub"] == "7"
    assert payload["email"] == "verify@example.com"
    assert "exp" in payload


# --------------------------------------------------------------------------- #
# 8. Invalid JWT rejection
# --------------------------------------------------------------------------- #

def _invalid_tokens() -> list:
    valid = create_access_token({"sub": "1"})
    return [
        pytest.param("not-a-jwt", id="garbage"),
        pytest.param("", id="empty"),
        pytest.param(encode({"sub": "1", "exp": future()}, secret=FORGED_SECRET), id="wrong-secret"),
        pytest.param(tamper_subject(valid, "2"), id="tampered-payload"),
        pytest.param(valid[:-3] + ("AAA" if not valid.endswith("AAA") else "BBB"), id="tampered-signature"),
        pytest.param(jwt.encode({"sub": "1", "exp": future()}, None, algorithm="none"), id="alg-none"),
        pytest.param(
            encode({"sub": "1", "exp": future()}, secret=FORGED_SECRET, algorithm="HS512"),
            id="different-algorithm",
        ),
    ]


@pytest.mark.parametrize("token", _invalid_tokens())
def test_verify_access_token_rejects_invalid_tokens(token):
    with pytest.raises(ValueError, match="^Invalid token$"):
        verify_access_token(token)


@pytest.mark.parametrize("token", [t for t in _invalid_tokens() if t.values[0]])
def test_me_rejects_invalid_tokens(token):
    response = client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401
    assert response.json()["detail"] == INVALID_TOKEN_DETAIL
    assert response.headers["www-authenticate"] == "Bearer"


# --------------------------------------------------------------------------- #
# 9. Expired JWT rejection
# --------------------------------------------------------------------------- #

def test_verify_access_token_rejects_expired_token():
    expired = encode({"sub": "1", "exp": past()})

    with pytest.raises(ValueError, match="^Token has expired$"):
        verify_access_token(expired)


def test_me_rejects_expired_token():
    expired = encode({"sub": "1", "email": "old@example.com", "exp": past()})

    response = client.get(ME_URL, headers=bearer(expired))

    assert response.status_code == 401
    assert response.json()["detail"] == INVALID_TOKEN_DETAIL


# --------------------------------------------------------------------------- #
# 10. Missing token subject
# --------------------------------------------------------------------------- #

def test_get_current_user_rejects_token_without_subject(db):
    token = encode({"email": "nosub@example.com", "exp": future()})
    # The signature and expiry are valid, so only the missing "sub" can cause the rejection.
    assert "sub" not in verify_access_token(token)

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials_for(token), db)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == INVALID_TOKEN_DETAIL


def test_me_rejects_token_without_subject():
    token = create_access_token({"email": "nosub@example.com"})

    response = client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401
    assert response.json()["detail"] == INVALID_TOKEN_DETAIL


def test_me_rejects_token_with_null_subject():
    token = encode({"sub": None, "exp": future()}, algorithm=settings.JWT_ALGORITHM)

    response = client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401


# --------------------------------------------------------------------------- #
# 11. /auth/me with a valid token
# --------------------------------------------------------------------------- #

def test_get_current_user_returns_payload_for_valid_token(make_user, db):
    user = make_user(email="valid@example.com")
    token = create_access_token({"sub": str(user.id), "email": user.email})

    payload = get_current_user(credentials_for(token), db)

    assert payload["sub"] == str(user.id)
    assert payload["email"] == "valid@example.com"


@pytest.mark.parametrize("subject", ["5", "not-a-uuid", "", "1.5"], ids=["integer-string", "text", "empty", "decimal"])
def test_get_current_user_rejects_subject_that_is_not_a_uuid(db, subject):
    token = create_access_token({"sub": subject})

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials_for(token), db)

    assert exc_info.value.status_code == 401


def test_get_current_user_rejects_token_for_unknown_user(db):
    token = create_access_token({"sub": str(uuid.uuid4())})

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials_for(token), db)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == INVALID_TOKEN_DETAIL


def test_me_rejects_token_of_deleted_user(make_user, db):
    user = make_user()
    db.delete(db.get(User, user.id))
    db.commit()

    response = client.get(ME_URL, headers=user.headers)

    assert response.status_code == 401
    assert response.json()["detail"] == INVALID_TOKEN_DETAIL


def test_me_rejects_token_of_deactivated_user(make_user, db):
    user = make_user()
    assert client.get(ME_URL, headers=user.headers).status_code == 200

    db.get(User, user.id).is_active = False
    db.commit()

    response = client.get(ME_URL, headers=user.headers)

    assert response.status_code == 403
    assert response.json()["detail"] == "User account is inactive"


def test_me_with_valid_token_from_login():
    registered = register()
    token = login().json()["data"]["access_token"]

    response = client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Authenticated user retrieved successfully"
    assert body["data"]["sub"] == str(registered["id"])
    assert body["data"]["email"] == registered["email"]
    assert "exp" in body["data"]


def test_me_without_token_returns_401():
    response = client.get(ME_URL)

    assert response.status_code == 401


def test_me_with_non_bearer_scheme_returns_401():
    response = client.get(ME_URL, headers={"Authorization": "Basic dGVzdDp0ZXN0"})

    assert response.status_code == 401
