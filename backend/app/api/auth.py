
from fastapi import APIRouter, HTTPException, status

from app.schemas.user import UserRegister
from app.schemas.common import APIResponse
from app.core.security import hash_password

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Temporary in-memory user storage
users: dict[int, dict] = {}
next_user_id = 1


@router.post("/register", response_model=APIResponse, status_code=status.HTTP_201_CREATED)
def register_user(user: UserRegister):
    global next_user_id

    # Check whether the email is already registered
    if any(
        existing_user["email"] == user.email
        for existing_user in users.values()
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    # Hash the password before storing it
    hashed_password = hash_password(user.password)

    new_user = {
        "id": next_user_id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": str(user.email),
        "password_hash": hashed_password,
        "is_active": True,
    }

    users[next_user_id] = new_user
    next_user_id += 1

    # Never return the password or password hash
    response_data = {
        "id": new_user["id"],
        "first_name": new_user["first_name"],
        "last_name": new_user["last_name"],
        "email": new_user["email"],
        "is_active": new_user["is_active"],
    }

    return APIResponse(
        message="User registered successfully",
        data=response_data,
    )
