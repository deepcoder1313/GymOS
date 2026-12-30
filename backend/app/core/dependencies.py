from types import SimpleNamespace
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from app.core.config import settings
from app.db.database import (
    PlatformSessionLocal,
    SessionLocal,
    get_db,
    get_platform_db,
    set_platform_context,
    set_tenant_context,
)
from app.models import Gym, GymUser, User


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def _credentials_error():
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _decode_token(token: str) -> tuple[UUID, UUID | None, str]:
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        user_id = UUID(payload.get("sub", ""))
        raw_gym_id = payload.get("gym_id")
        gym_id = UUID(raw_gym_id) if raw_gym_id else None
        auth_scope = payload.get("auth_scope")

        # Legacy signed tokens with a gym_id remain gym scoped. Unscoped
        # legacy tokens never gain platform access by default.
        if auth_scope is None and gym_id is not None:
            auth_scope = "gym"
        if auth_scope not in {"gym", "platform"}:
            raise _credentials_error()
        if (auth_scope == "platform") != (gym_id is None):
            raise _credentials_error()
        return user_id, gym_id, auth_scope
    except (JWTError, ValueError, TypeError):
        raise _credentials_error()


def _load_gym_identity(user_id: UUID, gym_id: UUID, db: Session) -> dict:
    # Claims are signature-verified before use. The bootstrap transaction can
    # read only the requested tenant identity under the runtime role. End that
    # transaction before staging the database-verified role so no signed claim
    # changes after a connection has been acquired.
    set_tenant_context(db, gym_id, user_id=user_id)

    user = db.scalar(
        select(User)
        .options(
            load_only(
                User.id,
                User.full_name,
                User.email,
                User.is_active,
                User.is_super_admin,
                User.created_at,
            )
        )
        .where(User.id == user_id)
    )
    if not user or not user.is_active:
        raise _credentials_error()

    gym_user = db.query(GymUser).filter(
        GymUser.user_id == user.id,
        GymUser.gym_id == gym_id,
    ).first()
    if not gym_user:
        raise _credentials_error()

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

    # Preserve only the fields needed by request handlers before ending the
    # bootstrap transaction. The ORM objects expire on commit; immutable
    # snapshots also avoid an implicit refresh before the final role context
    # has been staged.
    verified_role = str(gym_user.role)
    verified_gym_id = gym_user.gym_id
    user_snapshot = SimpleNamespace(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        is_active=user.is_active,
        is_super_admin=user.is_super_admin,
        created_at=user.created_at,
    )
    gym_user_snapshot = SimpleNamespace(
        user_id=gym_user.user_id,
        gym_id=gym_user.gym_id,
        role=verified_role,
        is_active=gym_user.is_active,
    )
    db.commit()

    # No connection is acquired here. The first operation in the application
    # transaction applies this complete, database-verified signed context.
    set_tenant_context(db, verified_gym_id, user_id=user_id, user_role=verified_role)

    return {
        "user": user_snapshot,
        "gym_id": verified_gym_id,
        "auth_scope": "gym",
        "role": verified_role,
        "is_super_admin": False,
        "gym_user": gym_user_snapshot,
    }


def _load_platform_identity(user_id: UUID, db: Session) -> dict:
    # Platform database credentials are distinct from APP_DB credentials. The
    # C3 policy grants this role only the users/gym administration path.
    set_platform_context(db, user_id)
    user = db.scalar(
        select(User)
        .options(
            load_only(
                User.id,
                User.full_name,
                User.email,
                User.is_active,
                User.is_super_admin,
                User.created_at,
            )
        )
        .where(User.id == user_id)
    )
    if not user or not user.is_active or not user.is_super_admin:
        raise _credentials_error()
    return {
        "user": user,
        "gym_id": None,
        "auth_scope": "platform",
        "role": "super_admin",
        "is_super_admin": True,
        "gym_user": None,
    }


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    user_id, gym_id, auth_scope = _decode_token(token)
    if auth_scope != "gym" or gym_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Gym-scoped authentication is required",
        )
    return _load_gym_identity(user_id, gym_id, db)


def get_platform_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_platform_db),
):
    user_id, gym_id, auth_scope = _decode_token(token)
    if auth_scope != "platform" or gym_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform-scoped authentication is required",
        )
    return _load_platform_identity(user_id, db)


def get_authenticated_user(
    token: str = Depends(oauth2_scheme),
):
    user_id, gym_id, auth_scope = _decode_token(token)
    if auth_scope == "gym" and gym_id is not None:
        db = SessionLocal()
        try:
            return _load_gym_identity(user_id, gym_id, db)
        finally:
            db.close()
    if auth_scope == "platform" and gym_id is None:
        db = PlatformSessionLocal()
        try:
            return _load_platform_identity(user_id, db)
        finally:
            db.close()
    raise _credentials_error()


def get_current_gym_id(current_user: dict = Depends(get_current_user)):
    gym_id = current_user.get("gym_id")
    if gym_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Gym tenant context is required for this endpoint",
        )
    return gym_id
