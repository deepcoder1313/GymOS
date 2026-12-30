from datetime import timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_authenticated_user
from app.core.security import create_access_token, hash_password, verify_password
from app.db.context_signing import (
    canonicalize_auth_lookup_identity,
    sign_auth_lookup,
)
from app.db.database import (
    assert_platform_auth_lookup_identity,
    get_platform_db,
    set_platform_auth_context,
    set_platform_registration_context,
)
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
    db: Session = Depends(get_platform_db),
):
    gym_id, user_id = uuid4(), uuid4()
    set_platform_registration_context(db, gym_id=gym_id, user_id=user_id)
    email = data.email.lower()
    gym = Gym(
        id=gym_id,
        name=data.gym_name,
        email=email,
    )

    try:
        db.add(gym)
        db.flush()

        user = User(
            id=user_id,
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
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Email is already registered",
        ) from exc

    access_token = create_access_token(
        {
            "sub": str(user.id),
            "gym_id": str(gym.id),
            "auth_scope": "gym",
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
    db: Session = Depends(get_platform_db),
):
    email = canonicalize_auth_lookup_identity(form_data.username)
    backend_pid, transaction_id = set_platform_auth_context(db, email)
    assert_platform_auth_lookup_identity(db, email)
    nonce, signature = sign_auth_lookup(
        email,
        backend_pid=backend_pid,
        transaction_id=transaction_id,
    )
    account = db.execute(
        text(
            "SELECT user_id, hashed_password, is_active, "
            "is_super_admin, gym_id, gym_role, gym_user_active, gym_active "
            "FROM gymos_private.lookup_login_account("
            ":email, :nonce, :backend_pid, :transaction_id, :signature)"
        ),
        {
            "email": email,
            "nonce": nonce,
            "backend_pid": backend_pid,
            "transaction_id": transaction_id,
            "signature": signature,
        },
    ).mappings().one_or_none()

    if not account or not verify_password(form_data.password, account["hashed_password"]):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
        )

    if not account["is_active"]:
        raise HTTPException(
            status_code=403,
            detail="Account is inactive",
        )

    if not account["gym_id"]:
        if account["is_super_admin"]:
            access_token = create_access_token(
                {
                    "sub": str(account["user_id"]),
                    "auth_scope": "platform",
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

    if not account["gym_user_active"]:
        raise HTTPException(
            status_code=403,
            detail="Staff membership is inactive",
        )

    if not account["gym_active"]:
        raise HTTPException(
            status_code=403,
            detail="Gym account is inactive",
        )

    access_token = create_access_token(
        {
            "sub": str(account["user_id"]),
            "gym_id": str(account["gym_id"]),
            "auth_scope": "gym",
            "role": account["gym_role"],
        },
        expires_delta=timedelta(minutes=30),
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
    )


@router.get("/me")
def get_me(
    current_user: dict = Depends(get_authenticated_user),
):
    user = current_user["user"]

    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "gym_id": str(current_user["gym_id"]) if current_user["gym_id"] else None,
        "auth_scope": current_user["auth_scope"],
        "role": current_user["role"],
        "is_super_admin": current_user["is_super_admin"],
    }
