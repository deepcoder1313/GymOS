from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import clear_tenant_context, get_db, set_tenant_context
from app.models import Gym, GymUser, User


oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login"
)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )

        user_id = UUID(payload.get("sub", ""))
        raw_gym_id = payload.get("gym_id")
        gym_id = UUID(raw_gym_id) if raw_gym_id else None

    except (JWTError, ValueError, TypeError):
        raise credentials_exception

    user = db.get(User, user_id)

    if not user or not user.is_active:
        raise credentials_exception

    if gym_id is None:
        if not user.is_super_admin:
            raise credentials_exception

        clear_tenant_context(db)
        return {
            "user": user,
            "gym_id": None,
            "role": "super_admin",
            "is_super_admin": True,
            "gym_user": None,
        }

    gym_user = db.query(GymUser).filter(
        GymUser.user_id == user.id,
        GymUser.gym_id == gym_id,
    ).first()

    if not gym_user:
        raise credentials_exception

    gym = db.get(Gym, gym_id)
    if not gym or not gym.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Gym account is inactive",
        )

    if not gym_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff membership is inactive",
        )

    set_tenant_context(db, gym_user.gym_id, user_id=user.id)
    return {
        "user": user,
        "gym_id": gym_user.gym_id,
        "role": gym_user.role,
        "is_super_admin": bool(user.is_super_admin),
        "gym_user": gym_user,
    }


def get_current_gym_id(
    current_user: dict = Depends(get_current_user),
):
    gym_id = current_user.get("gym_id")
    if gym_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Gym tenant context is required for this endpoint",
        )
    return gym_id
