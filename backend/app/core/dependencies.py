
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db, set_tenant_context
from app.models import User, GymUser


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
        gym_id = UUID(payload.get("gym_id", ""))

    except (JWTError, ValueError, TypeError):
        raise credentials_exception

    user = db.get(User, user_id)

    if not user or not user.is_active:
        raise credentials_exception

    gym_user = db.query(GymUser).filter(
        GymUser.user_id == user.id,
        GymUser.gym_id == gym_id,
    ).first()

    if not gym_user:
        raise credentials_exception
    set_tenant_context(db, gym_user.gym_id)
    return {
        "user": user,
        "gym_id": gym_user.gym_id,
        "role": gym_user.role,
    }

def get_current_gym_id(
    current_user: dict = Depends(get_current_user),
):
    return current_user["gym_id"]
