
import uuid

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_current_user, parse_user_id
from app.db.session import get_db
from app.models.identity import Permission, Role, RolePermission, UserRole


def get_user_role_names(db: Session, user_id: uuid.UUID) -> set[str]:
    """Names of the active roles assigned to a user, read from PostgreSQL."""
    statement = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id, Role.is_active.is_(True))
    )
    return set(db.scalars(statement))


def get_user_permission_names(db: Session, user_id: uuid.UUID) -> set[str]:
    """Names of the active permissions granted to a user through active roles."""
    statement = (
        select(Permission.name)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(
            UserRole.user_id == user_id,
            Role.is_active.is_(True),
            Permission.is_active.is_(True),
        )
    )
    return set(db.scalars(statement))


def check_user_role(db: Session, user_id: uuid.UUID, allowed_roles: list[str]) -> bool:
    return bool(get_user_role_names(db, user_id) & set(allowed_roles))


def require_role(*allowed_roles: str):
    def role_checker(
        current_user: dict = Depends(get_current_user),
        db: Session = Depends(get_db),
    ):
        try:
            user_id = parse_user_id(current_user["sub"])
        except (KeyError, TypeError, ValueError):
            # A validly signed token whose subject is not a user ID must be
            # rejected as an authentication failure, not crash with HTTP 500.
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if not check_user_role(db, user_id, list(allowed_roles)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource",
            )

        return current_user

    return role_checker
