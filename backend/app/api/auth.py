
from fastapi import APIRouter, HTTPException, status

from app.schemas.user import UserRegister, UserLogin
from app.schemas.common import APIResponse
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
)
from fastapi import Depends
from app.core.security import get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Temporary in-memory user storage
users: dict[int, dict] = {}
next_user_id = 1


@router.post(
    "/register",
    response_model=APIResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(user: UserRegister):
    global next_user_id

    if any(
        existing_user["email"] == str(user.email)
        for existing_user in users.values()
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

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


@router.post("/login", response_model=APIResponse)
def login_user(user: UserLogin):
    existing_user = next(
        (
            u for u in users.values()
            if u["email"] == str(user.email)
        ),
        None,
    )

    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not verify_password(
        user.password,
        existing_user["password_hash"],
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not existing_user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    access_token = create_access_token(
        data={
            "sub": str(existing_user["id"]),
            "email": existing_user["email"],
        }
    )

    return APIResponse(
        message="Login successful",
        data={
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": existing_user["id"],
                "first_name": existing_user["first_name"],
                "last_name": existing_user["last_name"],
                "email": existing_user["email"],
                "is_active": existing_user["is_active"],
            },
        },
    )

@router.get("/me")
def get_my_profile(
    current_user: dict = Depends(get_current_user)
):
    return {
        "success": True,
        "message": "Authenticated user retrieved successfully",
        "data": current_user
    }
