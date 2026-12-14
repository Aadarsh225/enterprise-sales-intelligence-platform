"""User management for administrators (Day 29).

ADMIN only. Lists accounts with their roles, replaces a user's roles and
activates or deactivates an account. Every change is audited: role changes
as ROLE_ASSIGNED / ROLE_REVOKED events, status changes as an UPDATE of the
user. Passwords are never readable or settable here; a forgotten password is
reset from the server with ``python -m app.cli set-password``.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.api.listing import PageParams, list_or_page, matches, page_params, search_query
from app.core.permissions import require_role
from app.core.security import parse_user_id
from app.db.session import get_db
from app.models.identity import Role, User, UserRole
from app.schemas.common import APIResponse
from app.services import user_admin

router = APIRouter(prefix="/users", tags=["Users"])

admins = require_role("ADMIN")


class RolesUpdate(BaseModel):
    roles: list[str] = Field(max_length=10, description="The complete set of role names, e.g. [\"SALES\"]; [] removes all")


class StatusUpdate(BaseModel):
    is_active: bool


def serialize(db: Session, user: User) -> dict:
    return {
        "id": str(user.id),
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "is_active": user.is_active,
        "roles": user_admin.role_names(db, user.id),
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def _get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("/roles", response_model=APIResponse)
def list_roles(current_user: dict = Depends(admins), db: Session = Depends(get_db)):
    roles = user_admin.active_roles(db).values()
    return APIResponse(
        message="Roles retrieved successfully",
        data=[{"name": role.name, "description": role.description} for role in roles],
    )


@router.get("", response_model=APIResponse)
def list_users(
    search: str | None = Depends(search_query),
    role: str | None = Query(default=None, max_length=50, description="Only users holding this role; NONE for users without a role"),
    is_active: bool | None = None,
    page: PageParams = Depends(page_params),
    current_user: dict = Depends(admins),
    db: Session = Depends(get_db),
):
    statement = select(User).order_by(User.email)
    if search:
        statement = statement.where(matches(search, [User.email, User.first_name, User.last_name]))
    if is_active is not None:
        statement = statement.where(User.is_active.is_(is_active))
    if role:
        has_role = (
            select(UserRole.user_id)
            .join(Role, Role.id == UserRole.role_id)
            .where(UserRole.user_id == User.id, Role.is_active.is_(True))
        )
        if role.upper() == "NONE":
            statement = statement.where(~exists(has_role))
        else:
            statement = statement.where(exists(has_role.where(Role.name == role.upper())))
    return APIResponse(
        message="Users retrieved successfully",
        data=list_or_page(db, statement, page, lambda user: serialize(db, user)),
    )


@router.get("/{user_id}", response_model=APIResponse)
def get_user(user_id: uuid.UUID, current_user: dict = Depends(admins), db: Session = Depends(get_db)):
    return APIResponse(message="User retrieved successfully", data=serialize(db, _get_user(db, user_id)))


@router.put("/{user_id}/roles", response_model=APIResponse)
def update_roles(
    user_id: uuid.UUID,
    body: RolesUpdate,
    current_user: dict = Depends(admins),
    db: Session = Depends(get_db),
):
    user = _get_user(db, user_id)
    assigned, revoked = user_admin.set_roles(db, user, body.roles, parse_user_id(current_user["sub"]), via="api")
    db.commit()
    changed = bool(assigned or revoked)
    return APIResponse(
        message="Roles updated" if changed else "Roles unchanged",
        data={**serialize(db, user), "assigned": assigned, "revoked": revoked},
    )


@router.put("/{user_id}/status", response_model=APIResponse)
def update_status(
    user_id: uuid.UUID,
    body: StatusUpdate,
    current_user: dict = Depends(admins),
    db: Session = Depends(get_db),
):
    user = _get_user(db, user_id)
    changed = user_admin.set_active(db, user, body.is_active, parse_user_id(current_user["sub"]))
    db.commit()
    state = "activated" if user.is_active else "deactivated"
    return APIResponse(message=f"User {state}" if changed else f"User already {state}", data=serialize(db, user))
