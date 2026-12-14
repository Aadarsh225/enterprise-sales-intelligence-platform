"""Refresh tokens: long-lived sign-in sessions with rotation (Day 30).

A refresh token is a random 256-bit value given to the client once. The
database keeps only its SHA-256 hash, so a leaked database cannot be used to
sign in.

- Signing in starts a *family* that lasts REFRESH_TOKEN_EXPIRE_DAYS. Refreshing
  never extends it, so everyone signs in again at least that often.
- Every refresh exchanges the token for a new one in the same family and marks
  the old one used.
- A used token presented again within REFRESH_TOKEN_REUSE_GRACE_SECONDS is a
  race between two requests from the same browser. It gets a new access token
  but no new refresh token, since the client already holds the replacement.
- A used token presented later means the token was copied: the whole family is
  revoked and the event is audited.
- Sign-out revokes the family. Deactivation and a password reset revoke all of
  the user's families.
"""
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.identity import User
from app.models.sessions import RefreshToken
from app.services.audit import ACTION_REFRESH_TOKEN_REUSED, client_details, record_event, set_audit_context

# Longest token we accept; ours are 43 characters.
MAX_TOKEN_LENGTH = 256


class RefreshError(Exception):
    """The token can't be used. `status` is 401 (invalid) or 403 (inactive account)."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


INVALID = "Invalid or expired refresh token"


@dataclass
class Refreshed:
    user: User
    # None when a concurrent request already received the replacement.
    refresh_token: str | None
    expires_at: datetime


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_row(user_id: uuid.UUID, family_id: uuid.UUID, expires_at: datetime, request: Request | None) -> tuple[str, RefreshToken]:
    token = secrets.token_urlsafe(32)
    row = RefreshToken(
        user_id=user_id,
        family_id=family_id,
        token_hash=hash_token(token),
        expires_at=expires_at,
        **client_details(request),
    )
    return token, row


def issue(db: Session, user_id: uuid.UUID, request: Request | None = None) -> tuple[str, datetime]:
    """Start a new session for a user who has just signed in. The caller commits."""
    # Housekeeping: the user's finished sessions are no longer needed.
    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.expires_at <= _now()))
    expires_at = _now() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    token, row = _new_row(user_id, uuid.uuid4(), expires_at, request)
    db.add(row)
    return token, expires_at


def revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


def revoke_user(db: Session, user_id: uuid.UUID) -> int:
    """End every session of a user; returns how many tokens were revoked. The caller commits."""
    result = db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    return result.rowcount


def _find(db: Session, token: str, lock: bool = False) -> RefreshToken | None:
    if not token or len(token) > MAX_TOKEN_LENGTH:
        return None
    statement = select(RefreshToken).where(RefreshToken.token_hash == hash_token(token))
    if lock:
        # Two refreshes of the same token run one after the other, so the
        # second one sees that the first already used it.
        statement = statement.with_for_update()
    return db.scalar(statement)


def revoke(db: Session, token: str) -> bool:
    """Sign-out: end the session the token belongs to. Returns False for an unknown token."""
    row = _find(db, token)
    if row is None:
        return False
    revoke_family(db, row.family_id)
    return True


def rotate(db: Session, token: str, request: Request | None = None) -> Refreshed:
    """Exchange a refresh token for a new one. The caller commits, also after a RefreshError."""
    row = _find(db, token, lock=True)
    now = _now()
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        raise RefreshError(401, INVALID)

    user = db.get(User, row.user_id)
    if row.used_at is not None:
        if now - row.used_at <= timedelta(seconds=settings.REFRESH_TOKEN_REUSE_GRACE_SECONDS):
            if not user.is_active:
                raise RefreshError(403, "User account is inactive")
            return Refreshed(user=user, refresh_token=None, expires_at=row.expires_at)
        # A replaced token came back after the grace period: assume it was
        # copied and end the session for everyone holding it.
        revoke_family(db, row.family_id)
        set_audit_context(db, user.id, request)
        record_event(
            db,
            ACTION_REFRESH_TOKEN_REUSED,
            "users",
            resource_id=user.id,
            new_values={"session": str(row.family_id)},
        )
        raise RefreshError(401, INVALID)

    if not user.is_active:
        revoke_family(db, row.family_id)
        raise RefreshError(403, "User account is inactive")

    row.used_at = now
    new_token, new_row = _new_row(user.id, row.family_id, row.expires_at, request)
    db.add(new_row)
    return Refreshed(user=user, refresh_token=new_token, expires_at=row.expires_at)
