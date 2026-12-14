
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import get_user_permission_names, get_user_role_names
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    parse_user_id,
    verify_password,
)
from app.db.session import get_db
from app.models.identity import User
from app.schemas.common import APIResponse
from app.schemas.user import LogoutRequest, RefreshRequest, UserLogin, UserRegister
from app.services import login_throttle, refresh_tokens
from app.services.audit import (
    ACTION_LOGIN,
    ACTION_LOGIN_FAILED,
    ACTION_LOGOUT,
    record_event,
    set_audit_context,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

_dummy_hash: str | None = None


def _utc(moment: datetime) -> str:
    """ISO 8601 in UTC, whatever time zone the database session uses."""
    return moment.astimezone(timezone.utc).isoformat()


def _verify_against_dummy(password: str) -> None:
    """Spend the same Argon2 work as a real check, so the response time does
    not reveal whether an email is registered."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("not-a-real-password-for-timing-only")
    verify_password(password, _dummy_hash)


def serialize_user(user: User) -> dict:
    return {
        "id": str(user.id),
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "is_active": user.is_active,
    }


@router.post(
    "/register",
    response_model=APIResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    user: UserRegister,
    request: Request,
    db: Session = Depends(get_db),
):
    # Recorded as a self-registration: there is no signed-in actor yet.
    set_audit_context(db, None, request)
    email = str(user.email)

    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    new_user = User(
        first_name=user.first_name,
        last_name=user.last_name,
        email=email,
        password_hash=hash_password(user.password),
        is_active=True,
    )
    db.add(new_user)

    try:
        db.commit()
    except IntegrityError:
        # Two simultaneous registrations with the same email: the unique
        # constraint rejects the second one.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    return APIResponse(
        message="User registered successfully",
        data=serialize_user(new_user),
    )


def _login_failed(db: Session, user_id, email: str, reason: str) -> None:
    """Record a rejected sign-in. The password is never recorded."""
    record_event(
        db,
        ACTION_LOGIN_FAILED,
        "users",
        resource_id=user_id,
        new_values={"email": email, "reason": reason},
    )
    db.commit()


@router.post("/login", response_model=APIResponse)
def login_user(user: UserLogin, request: Request, db: Session = Depends(get_db)):
    email = str(user.email)
    existing_user = db.scalar(select(User).where(User.email == email))
    set_audit_context(db, existing_user.id if existing_user else None, request)

    throttle = login_throttle.check(db, email, existing_user.id if existing_user else None)
    if throttle.locked:
        _login_failed(db, existing_user.id if existing_user else None, email, login_throttle.THROTTLED_REASON)
        minutes = -(-throttle.retry_after_seconds // 60)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed sign-in attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
            headers={"Retry-After": str(throttle.retry_after_seconds)},
        )

    if not existing_user:
        _verify_against_dummy(user.password)
        _login_failed(db, None, email, "unknown email")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not verify_password(
        user.password,
        existing_user.password_hash,
    ):
        _login_failed(db, existing_user.id, email, "wrong password")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not existing_user.is_active:
        _login_failed(db, existing_user.id, email, "inactive account")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    access_token = create_access_token(
        data={
            "sub": str(existing_user.id),
            "email": existing_user.email,
        }
    )

    refresh_token, refresh_expires_at = refresh_tokens.issue(db, existing_user.id, request)
    record_event(db, ACTION_LOGIN, "users", resource_id=existing_user.id)
    db.commit()

    return APIResponse(
        message="Login successful",
        data={
            "access_token": access_token,
            "token_type": "bearer",
            "user": serialize_user(existing_user),
            # Added Day 30: exchange at POST /auth/refresh for a new access token.
            "refresh_token": refresh_token,
            "refresh_expires_at": _utc(refresh_expires_at),
        },
    )


@router.post("/refresh", response_model=APIResponse)
def refresh_session(body: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    """Exchange a refresh token for a new access token and a new refresh token.

    The old refresh token stops working. `refresh_token` is null when the
    same token was just exchanged by a parallel request: keep the one that
    request returned. The session ends `refresh_expires_at` after sign-in.
    """
    try:
        result = refresh_tokens.rotate(db, body.refresh_token, request)
    except refresh_tokens.RefreshError as error:
        # Keep the revocation and the audit record of a reused token.
        db.commit()
        raise HTTPException(
            status_code=error.status,
            detail=error.detail,
            headers={"WWW-Authenticate": "Bearer"} if error.status == 401 else None,
        )
    db.commit()

    access_token = create_access_token(data={"sub": str(result.user.id), "email": result.user.email})
    return APIResponse(
        message="Session refreshed",
        data={
            "access_token": access_token,
            "token_type": "bearer",
            "refresh_token": result.refresh_token,
            "refresh_expires_at": _utc(result.expires_at),
        },
    )


@router.post("/logout", response_model=APIResponse)
def logout_user(
    body: LogoutRequest | None = None,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Record the end of a session.

    Access tokens are stateless and stay valid until they expire; the web
    client deletes its HttpOnly session cookie after calling this endpoint.
    This endpoint exists so that sign-outs appear in the audit trail.
    """
    user_id = parse_user_id(current_user["sub"])
    if body is not None and body.refresh_token:
        # Only the caller's own session can be ended this way.
        row = refresh_tokens.find(db, body.refresh_token)
        if row is not None and row.user_id == user_id:
            refresh_tokens.revoke_family(db, row.family_id)
    record_event(db, ACTION_LOGOUT, "users", resource_id=user_id)
    db.commit()
    return APIResponse(message="Logged out")


@router.get("/me")
def get_my_profile(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # get_current_user has already confirmed that the subject is an existing,
    # active user. The token claims (sub, email, exp) are returned unchanged;
    # profile, roles and permissions are added from the database so clients
    # can adapt their UI. The endpoints themselves still enforce access.
    user_id = parse_user_id(current_user["sub"])
    user = db.get(User, user_id)

    return {
        "success": True,
        "message": "Authenticated user retrieved successfully",
        "data": {
            **current_user,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "roles": sorted(get_user_role_names(db, user_id)),
            "permissions": sorted(get_user_permission_names(db, user_id)),
        },
    }
