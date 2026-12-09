"""Create a receptionist account for an existing gym interactively."""

import argparse
from getpass import getpass
from uuid import UUID

from sqlalchemy import select

from app.core.security import hash_password
from app.db.database import SessionLocal
from app.models import Gym, GymUser, User


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gym-id", required=True, type=UUID)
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
        gym = db.get(Gym, args.gym_id)
        if gym is None:
            parser.error("Gym not found")

        email = args.email.strip().lower()
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                full_name=args.full_name.strip(),
                email=email,
                hashed_password=hash_password(password),
            )
            db.add(user)
            db.flush()
        elif db.scalar(
            select(GymUser).where(
                GymUser.user_id == user.id,
                GymUser.gym_id == gym.id,
            )
        ) is not None:
            parser.error("This user already has a role in the selected gym")

        db.add(GymUser(gym_id=gym.id, user_id=user.id, role="receptionist"))
        db.commit()
        print("Receptionist account created.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
