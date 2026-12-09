
from uuid import uuid4

from app.core.dependencies import get_current_user
from app.core.security import create_access_token
from app.db.database import SessionLocal


db = SessionLocal()

try:
    gym_user = db.query(__import__(
        "app.models", fromlist=["GymUser"]
    ).GymUser).first()

    valid_token = create_access_token({
        "sub": str(gym_user.user_id),
        "gym_id": str(gym_user.gym_id),
        "role": "invalid_role",
    })

    result = get_current_user(
        token=valid_token,
        db=db,
    )

    print("Valid gym membership accepted:", result["gym_id"] == gym_user.gym_id)
    print("Role taken from database:", result["role"] == gym_user.role)

    invalid_token = create_access_token({
        "sub": str(gym_user.user_id),
        "gym_id": str(uuid4()),
        "role": gym_user.role,
    })

    try:
        get_current_user(
            token=invalid_token,
            db=db,
        )
        print("Invalid gym membership rejected: False")
    except Exception as exc:
        print("Invalid gym membership rejected:", getattr(exc, "status_code", None) == 401)

finally:
    db.close()
