
from fastapi import APIRouter, Depends, HTTPException, status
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
from app.schemas.user import UserLogin, UserRegister

router = APIRouter(prefix="/auth", tags=["Authentication"])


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
def register_user(user: UserRegister, db: Session = Depends(get_db)):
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


@router.post("/login", response_model=APIResponse)
def login_user(user: UserLogin, db: Session = Depends(get_db)):
    existing_user = db.scalar(select(User).where(User.email == str(user.email)))

    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not verify_password(
        user.password,
        existing_user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not existing_user.is_active:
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

    return APIResponse(
        message="Login successful",
        data={
            "access_token": access_token,
            "token_type": "bearer",
            "user": serialize_user(existing_user),
        },
    )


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
