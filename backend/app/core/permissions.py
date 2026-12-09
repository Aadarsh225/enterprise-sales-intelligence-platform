
from fastapi import Depends, HTTPException, status

from app.core.security import get_current_user


# Temporary role mapping.
# This will move to PostgreSQL when database integration is implemented.
USER_ROLES: dict[int, list[str]] = {
    1: ["ADMIN"],
}


def require_role(*allowed_roles: str):
    def role_checker(current_user: dict = Depends(get_current_user)):
        try:
            user_id = int(current_user["sub"])
        except (TypeError, ValueError):
            # A validly signed token whose subject is not a user ID must be
            # rejected as an authentication failure, not crash with HTTP 500.
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        user_roles = USER_ROLES.get(user_id, [])

        if not any(role in user_roles for role in allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource",
            )

        return current_user

    return role_checker

def check_user_role(user_id: int, allowed_roles: list[str]) -> bool:
    user_roles = USER_ROLES.get(user_id, [])
    return any(role in user_roles for role in allowed_roles)
