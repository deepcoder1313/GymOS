"""Create a receptionist account for an existing gym interactively."""

import argparse
import uuid
from getpass import getpass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import load_only

from app.core.security import hash_password
from app.db.database import (
    SessionLocal,
    set_tenant_context,
    set_creating_user_context,
)
from app.models import Gym, GymUser, User


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gym-id", required=True, type=UUID)
    parser.add_argument("--owner-user-id", required=True, type=UUID)
    parser.add_argument("--email", required=True)
    parser.add_argument("--full-name", required=True)
    args = parser.parse_args()

    password = getpass("New receptionist password (12-72 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        parser.error("Passwords do not match")
    if not 12 <= len(password) <= 72:
        parser.error("Password must be between 12 and 72 characters")

    db = SessionLocal()
    try:
        set_tenant_context(db, args.gym_id, args.owner_user_id)
        gym = db.get(Gym, args.gym_id)
        owner = db.scalar(
            select(GymUser).where(
                GymUser.gym_id == args.gym_id,
                GymUser.user_id == args.owner_user_id,
                GymUser.role == "owner",
                GymUser.is_active.is_(True),
            )
        )
        if gym is None or not gym.is_active or owner is None:
            parser.error("An active gym and active owner membership are required")
        gym_id = gym.id
        owner_role = str(owner.role)
        db.commit()
        set_tenant_context(
            db, gym_id, args.owner_user_id, user_role=owner_role
        )
        new_user_id = uuid.uuid4()
        set_creating_user_context(db, new_user_id)

        email = args.email.strip().lower()
        user = db.scalar(
            select(User)
            .options(load_only(User.id, User.full_name, User.email, User.is_active))
            .where(User.email == email)
        )
        if user is None:
            user = User(
                id=new_user_id,
                full_name=args.full_name.strip(),
                email=email,
                hashed_password=hash_password(password),
                is_super_admin=False,
            )
            db.add(user)
            db.flush()
        elif db.scalar(
            select(GymUser).where(
                GymUser.user_id == user.id,
                GymUser.gym_id == gym_id,
            )
        ) is not None:
            parser.error("This user already has a role in the selected gym")

        db.add(GymUser(gym_id=gym_id, user_id=user.id, role="receptionist"))
        db.commit()
        print("Receptionist account created.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
