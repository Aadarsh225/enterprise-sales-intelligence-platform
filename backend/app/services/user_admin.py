"""User administration (Day 29): role assignments and account status.

Shared by the admin API (app/api/users.py) and the command line
(app/cli.py), so both apply the same rules and write the same audit events.

Safety rules:

* an administrator cannot remove their own ADMIN role or deactivate their own
  account through the API (they would lock themselves out mid-session);
* the last active administrator can never lose the ADMIN role or be
  deactivated, so the system always keeps someone who can manage it.
"""
import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.identity import Role, User, UserRole
from app.services import refresh_tokens
from app.services.audit import ACTION_ROLE_ASSIGNED, ACTION_ROLE_REVOKED, record_event

ADMIN_ROLE = "ADMIN"


def role_names(db: Session, user_id: uuid.UUID) -> list[str]:
    """All roles assigned to the user (active roles only), sorted."""
    statement = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id, Role.is_active.is_(True))
        .order_by(Role.name)
    )
    return list(db.scalars(statement))


def active_roles(db: Session) -> dict[str, Role]:
    return {role.name: role for role in db.scalars(select(Role).where(Role.is_active.is_(True)).order_by(Role.name))}


def other_active_admins(db: Session, user_id: uuid.UUID) -> int:
    """Active users, other than this one, holding the active ADMIN role."""
    return db.scalar(
        select(func.count(func.distinct(User.id)))
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.name == ADMIN_ROLE, Role.is_active.is_(True), User.is_active.is_(True), User.id != user_id)
    ) or 0


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def set_roles(db: Session, user: User, wanted: list[str], actor_id: uuid.UUID | None, via: str) -> tuple[list[str], list[str]]:
    """Make the user's roles exactly ``wanted``; returns (assigned, revoked).

    Unknown role names raise 422. Each change is audited. The caller commits.
    """
    roles = active_roles(db)
    wanted_set = {name.strip().upper() for name in wanted}
    unknown = sorted(wanted_set - roles.keys())
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown role(s): {', '.join(unknown)}. Available roles: {', '.join(roles)}",
        )
    current = set(role_names(db, user.id))
    assigned = sorted(wanted_set - current)
    revoked = sorted(current - wanted_set)

    if ADMIN_ROLE in revoked:
        if actor_id is not None and actor_id == user.id:
            raise _conflict("You cannot remove your own ADMIN role")
        if user.is_active and other_active_admins(db, user.id) == 0:
            raise _conflict("The last active administrator must keep the ADMIN role")

    for name in assigned:
        db.add(UserRole(user_id=user.id, role_id=roles[name].id))
        record_event(db, ACTION_ROLE_ASSIGNED, "users", resource_id=user.id, new_values={"email": user.email, "role": name, "via": via})
    if revoked:
        db.execute(
            delete(UserRole).where(
                UserRole.user_id == user.id,
                UserRole.role_id.in_([roles[name].id for name in revoked]),
            )
        )
        for name in revoked:
            record_event(db, ACTION_ROLE_REVOKED, "users", resource_id=user.id, new_values={"email": user.email, "role": name, "via": via})
    return assigned, revoked


def set_active(db: Session, user: User, is_active: bool, actor_id: uuid.UUID | None) -> bool:
    """Activate or deactivate an account; returns True when it changed.

    The change itself is audited as an UPDATE of the user (after_flush hook).
    The caller commits.
    """
    if user.is_active == is_active:
        return False
    if not is_active:
        if actor_id is not None and actor_id == user.id:
            raise _conflict("You cannot deactivate your own account")
        if ADMIN_ROLE in role_names(db, user.id) and other_active_admins(db, user.id) == 0:
            raise _conflict("The last active administrator cannot be deactivated")
    user.is_active = is_active
    if not is_active:
        # A deactivated user must not be able to refresh their way back in.
        refresh_tokens.revoke_user(db, user.id)
    return True
