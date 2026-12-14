"""Refresh-token sessions (Day 30): storage, rotation, reuse detection and revocation."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.audit import AuditLog
from app.models.identity import User
from app.models.sessions import RefreshToken
from app.services import refresh_tokens as sessions


def rows(db, **filters) -> list[RefreshToken]:
    db.expire_all()
    statement = select(RefreshToken).order_by(RefreshToken.created_at)
    for key, value in filters.items():
        statement = statement.where(getattr(RefreshToken, key) == value)
    return list(db.scalars(statement))


def start(db, user) -> str:
    token, _ = sessions.issue(db, user.id)
    db.commit()
    return token


def age_last_use(db, token: str, seconds: int) -> None:
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sessions.hash_token(token)))
    row.used_at = datetime.now(timezone.utc) - timedelta(seconds=seconds)
    db.commit()


# --------------------------------------------------------------------------- #
# Issuing
# --------------------------------------------------------------------------- #

def test_only_a_hash_of_the_token_is_stored(db, make_user):
    user = make_user()
    token = start(db, user)

    [row] = rows(db, user_id=user.id)
    assert row.token_hash == sessions.hash_token(token)
    assert token not in row.token_hash
    assert len(token) >= 43  # 256 bits, URL-safe


def test_session_length_follows_the_setting(db, make_user):
    user = make_user()
    start(db, user)

    [row] = rows(db, user_id=user.id)
    expected = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    assert abs((row.expires_at - expected).total_seconds()) < 60


def test_each_sign_in_starts_a_separate_session(db, make_user):
    user = make_user()
    first, second = start(db, user), start(db, user)

    assert first != second
    assert len({row.family_id for row in rows(db, user_id=user.id)}) == 2


def test_finished_sessions_are_removed_at_the_next_sign_in(db, make_user):
    user = make_user()
    start(db, user)
    [old] = rows(db, user_id=user.id)
    old.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()

    start(db, user)

    assert [row.id for row in rows(db, user_id=user.id)] != [old.id]
    assert len(rows(db, user_id=user.id)) == 1


# --------------------------------------------------------------------------- #
# Rotation
# --------------------------------------------------------------------------- #

def test_rotation_replaces_the_token_within_the_same_session(db, make_user):
    user = make_user()
    token = start(db, user)

    result = sessions.rotate(db, token)
    db.commit()

    assert result.user.id == user.id
    assert result.refresh_token and result.refresh_token != token
    old, new = rows(db, user_id=user.id)
    assert old.used_at is not None and old.revoked_at is None
    assert new.family_id == old.family_id
    assert new.expires_at == old.expires_at  # refreshing never extends the session
    assert result.expires_at == old.expires_at


@pytest.mark.parametrize("token", ["", "not-a-token", "x" * 300])
def test_unknown_tokens_are_refused(db, token):
    with pytest.raises(sessions.RefreshError) as error:
        sessions.rotate(db, token)
    assert error.value.status == 401


def test_expired_session_is_refused(db, make_user):
    user = make_user()
    token = start(db, user)
    [row] = rows(db, user_id=user.id)
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()

    with pytest.raises(sessions.RefreshError) as error:
        sessions.rotate(db, token)
    assert error.value.status == 401


def test_a_concurrent_refresh_within_the_grace_period_gets_no_new_token(db, make_user):
    user = make_user()
    token = start(db, user)
    sessions.rotate(db, token)
    db.commit()

    again = sessions.rotate(db, token)
    db.commit()

    assert again.user.id == user.id
    assert again.refresh_token is None
    assert all(row.revoked_at is None for row in rows(db, user_id=user.id))


def test_reuse_after_the_grace_period_revokes_the_session_and_is_audited(db, make_user):
    user = make_user()
    token = start(db, user)
    replacement = sessions.rotate(db, token).refresh_token
    db.commit()
    age_last_use(db, token, settings.REFRESH_TOKEN_REUSE_GRACE_SECONDS + 5)

    with pytest.raises(sessions.RefreshError) as error:
        sessions.rotate(db, token)
    db.commit()

    assert error.value.status == 401
    assert all(row.revoked_at is not None for row in rows(db, user_id=user.id))
    with pytest.raises(sessions.RefreshError):
        sessions.rotate(db, replacement)  # the thief's copy and the owner's are both dead
    [event] = db.scalars(select(AuditLog).where(AuditLog.action == "REFRESH_TOKEN_REUSED")).all()
    assert event.resource_id == user.id
    assert event.user_id == user.id
    assert token not in str(event.new_values)


def test_reuse_only_revokes_the_affected_session(db, make_user):
    user = make_user()
    stolen, other = start(db, user), start(db, user)
    sessions.rotate(db, stolen)
    db.commit()
    age_last_use(db, stolen, settings.REFRESH_TOKEN_REUSE_GRACE_SECONDS + 5)

    with pytest.raises(sessions.RefreshError):
        sessions.rotate(db, stolen)
    db.commit()

    assert sessions.rotate(db, other).refresh_token is not None


def test_inactive_user_is_refused_and_the_session_ended(db, make_user):
    user = make_user(is_active=False)
    token = start(db, user)

    with pytest.raises(sessions.RefreshError) as error:
        sessions.rotate(db, token)
    db.commit()

    assert error.value.status == 403
    assert all(row.revoked_at is not None for row in rows(db, user_id=user.id))


# --------------------------------------------------------------------------- #
# Revocation
# --------------------------------------------------------------------------- #

def test_revoke_ends_only_that_session(db, make_user):
    user = make_user()
    signed_out, other = start(db, user), start(db, user)

    assert sessions.revoke(db, signed_out) is True
    db.commit()

    with pytest.raises(sessions.RefreshError):
        sessions.rotate(db, signed_out)
    assert sessions.rotate(db, other).refresh_token is not None


def test_revoke_of_an_unknown_token_changes_nothing(db, make_user):
    user = make_user()
    start(db, user)

    assert sessions.revoke(db, "unknown") is False
    assert all(row.revoked_at is None for row in rows(db, user_id=user.id))


def test_revoke_user_ends_every_session(db, make_user):
    user, other = make_user(), make_user()
    tokens = [start(db, user), start(db, user)]
    keep = start(db, other)

    assert sessions.revoke_user(db, user.id) == 2
    db.commit()

    for token in tokens:
        with pytest.raises(sessions.RefreshError):
            sessions.rotate(db, token)
    assert sessions.rotate(db, keep).refresh_token is not None


def test_deleting_a_user_deletes_their_sessions(db, make_user):
    user = make_user()
    start(db, user)

    db.delete(db.get(User, user.id))
    db.commit()

    assert rows(db, user_id=user.id) == []
    assert db.get(User, uuid.UUID(str(user.id))) is None
