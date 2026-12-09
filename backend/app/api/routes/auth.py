from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.db.database import get_db
from app.models import Gym, GymUser, User
from app.schemas.auth import RegisterRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
):
    email = data.email.lower()

    existing_user = db.scalar(
        select(User).where(User.email == email)
    )

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email is already registered",
        )

    existing_gym = db.scalar(
        select(Gym).where(Gym.email == email)
    )

    if existing_gym:
        raise HTTPException(
            status_code=409,
            detail="Gym email is already registered",
        )

    gym = Gym(
        name=data.gym_name,
        email=email,
    )

    db.add(gym)
    db.flush()

    user = User(
        full_name=data.full_name,
        email=email,
        hashed_password=hash_password(data.password),
        is_super_admin=False,
    )

    db.add(user)
    db.flush()

    gym_user = GymUser(
        gym_id=gym.id,
        user_id=user.id,
        role="owner",
        is_active=True,
    )

    db.add(gym_user)
    db.commit()

    access_token = create_access_token(
        {
            "sub": str(user.id),
            "gym_id": str(gym.id),
            "role": "owner",
        }
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
    )


@router.post("/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    email = form_data.username.lower()

    user = db.scalar(
        select(User).where(User.email == email)
    )

    if not user or not verify_password(
        form_data.password,
        user.hashed_password,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="Account is inactive",
        )

    gym_user = db.scalar(
        select(GymUser)
        .where(GymUser.user_id == user.id)
        .order_by(GymUser.created_at.asc())
    )

    if not gym_user:
        if user.is_super_admin:
            access_token = create_access_token(
                {
                    "sub": str(user.id),
                    "role": "super_admin",
                    "is_super_admin": True,
                },
                expires_delta=timedelta(minutes=30),
            )
            return TokenResponse(
                access_token=access_token,
                token_type="bearer",
            )

        raise HTTPException(
            status_code=403,
            detail="No gym membership found",
        )

    if not gym_user.is_active:
        raise HTTPException(
            status_code=403,
            detail="Staff membership is inactive",
        )

    gym = db.get(Gym, gym_user.gym_id)
    if not gym or not gym.is_active:
        raise HTTPException(
            status_code=403,
            detail="Gym account is inactive",
        )

    access_token = create_access_token(
        {
            "sub": str(user.id),
            "gym_id": str(gym_user.gym_id),
            "role": gym_user.role,
        },
        expires_delta=timedelta(minutes=30),
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
    )


@router.get("/me")
def get_me(
    current_user: dict = Depends(get_current_user),
):
    user = current_user["user"]

    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "gym_id": str(current_user["gym_id"]) if current_user["gym_id"] else None,
        "role": current_user["role"],
        "is_super_admin": current_user["is_super_admin"],
    }
