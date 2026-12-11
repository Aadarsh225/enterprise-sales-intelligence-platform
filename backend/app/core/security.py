
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.identity import User
from app.services.audit import set_audit_context


# Initialize Argon2 password hashing
password_hash = PasswordHash.recommended()

# Initialize HTTP Bearer authentication
bearer_scheme = HTTPBearer()


def hash_password(password: str) -> str:
    """Hash a plain-text password using Argon2."""
    return password_hash.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:
    """Verify a plain-text password against its stored hash."""
    return password_hash.verify(
        plain_password,
        hashed_password
    )


def create_access_token(data: dict) -> str:
    """Generate a signed JWT access token."""
    to_encode = data.copy()

    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    to_encode.update({"exp": expire})

    encoded_jwt = jwt.encode(
        to_encode,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )

    return encoded_jwt


def verify_access_token(token: str) -> dict:
    """Verify and decode a JWT access token."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        return payload

    except jwt.ExpiredSignatureError:
        raise ValueError("Token has expired")

    except jwt.InvalidTokenError:
        raise ValueError("Invalid token")


def _credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def parse_user_id(subject) -> uuid.UUID:
    """Convert a token subject into a user ID, or raise ValueError."""
    if not isinstance(subject, str):
        raise ValueError("Token subject must be a string")
    return uuid.UUID(subject)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    request: Request = None,
) -> dict:
    """Verify the JWT and confirm that it belongs to an existing, active user.

    Returns the token payload. A token is rejected (401) if it is invalid or
    expired, has no subject, has a subject that is not a user UUID, or refers
    to a user that no longer exists. A deactivated user gets 403.
    """
    token = credentials.credentials

    try:
        payload = verify_access_token(token)

        if payload.get("sub") is None:
            raise ValueError("Token payload missing subject")

        user_id = parse_user_id(payload["sub"])

    except ValueError:
        raise _credentials_exception()

    user = db.get(User, user_id)
    if user is None:
        raise _credentials_exception()

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    # Changes made during this request are recorded in the audit log as
    # this user's, with the caller's IP address and user agent.
    set_audit_context(db, user_id, request)

    return payload
