"""Brute-force protection for sign-in (Day 27).

Failed sign-ins are already written to the audit log (action LOGIN_FAILED,
with the email but never the password). An email with
``LOGIN_MAX_FAILURES`` recorded failures within the last
``LOGIN_LOCKOUT_MINUTES`` is refused with 429 until the oldest of those
failures leaves the window. Attempts refused this way are audited with the
reason ``too many attempts`` but are not counted, so an attacker cannot keep
an account locked longer than one window after they stop.

Because the count comes from the database, the limit holds across API
workers and restarts. A successful sign-in clears the count: only failures
after the user's latest successful sign-in are considered.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.audit import AuditLog
from app.services.audit import ACTION_LOGIN, ACTION_LOGIN_FAILED

THROTTLED_REASON = "too many attempts"


@dataclass(frozen=True)
class ThrottleState:
    locked: bool
    retry_after_seconds: int = 0


def _email_key():
    return func.lower(AuditLog.new_values["email"].astext)


def check(db: Session, email: str, user_id=None, now: datetime | None = None) -> ThrottleState:
    limit = settings.LOGIN_MAX_FAILURES
    if limit <= 0:
        return ThrottleState(locked=False)
    now = now or datetime.now(timezone.utc)
    window = timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
    since = now - window

    if user_id is not None:
        last_success = db.scalar(
            select(func.max(AuditLog.created_at)).where(
                AuditLog.action == ACTION_LOGIN,
                AuditLog.resource_type == "users",
                AuditLog.resource_id == user_id,
                AuditLog.created_at > since,
            )
        )
        if last_success is not None:
            since = last_success

    failures = list(
        db.scalars(
            select(AuditLog.created_at)
            .where(
                AuditLog.action == ACTION_LOGIN_FAILED,
                AuditLog.created_at > since,
                _email_key() == email.lower(),
                AuditLog.new_values["reason"].astext != THROTTLED_REASON,
            )
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
    )
    if len(failures) < limit:
        return ThrottleState(locked=False)
    # Locked until the oldest of the last `limit` failures leaves the window.
    unlock_at = failures[-1] + window
    retry = max(int((unlock_at - now).total_seconds()) + 1, 1)
    return ThrottleState(locked=True, retry_after_seconds=retry)
