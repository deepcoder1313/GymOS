from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.database import engine

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_migrations_preserve_legacy_records_and_normalize_gym_owner_role():
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))

    gym_id = str(uuid4())
    user_id = str(uuid4())
    gym_user_id = str(uuid4())
    expense_id = str(uuid4())

    try:
        # Step back to the pre-RBAC production revision (533f7c7167df).
        command.downgrade(alembic_cfg, "533f7c7167df")

        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO gyms (id, name, email, is_active, created_at) "
                    "VALUES (:id, 'Legacy Gym', 'legacy@gym.test', true, now())"
                ),
                {"id": gym_id},
            )
            conn.execute(
                text(
                    "INSERT INTO users (id, full_name, email, hashed_password, is_active, created_at) "
                    "VALUES (:id, 'Legacy Owner', 'legacy_owner@gym.test', 'hash', true, now())"
                ),
                {"id": user_id},
            )
            conn.execute(
                text(
                    "INSERT INTO gym_users (id, gym_id, user_id, role, created_at) "
                    "VALUES (:id, :gid, :uid, 'gym_owner', now())"
                ),
                {"id": gym_user_id, "gid": gym_id, "uid": user_id},
            )
            conn.execute(
                text(
                    "INSERT INTO expenses (id, gym_id, title, category, amount, expense_date, created_at) "
                    "VALUES (:id, :gid, 'Legacy Rent', 'Rent', 1000.00, now(), now())"
                ),
                {"id": expense_id, "gid": gym_id},
            )

        # Upgrade forward to head with legacy data in place.
        command.upgrade(alembic_cfg, "head")

        with engine.begin() as conn:
            row = conn.execute(
                text("SELECT role, is_active FROM gym_users WHERE id = :id"),
                {"id": gym_user_id},
            ).mappings().one()
            assert row["role"] == "owner"
            assert row["is_active"] is True

            u_row = conn.execute(
                text("SELECT is_super_admin FROM users WHERE id = :id"),
                {"id": user_id},
            ).mappings().one()
            assert u_row["is_super_admin"] is False

            e_row = conn.execute(
                text("SELECT status, is_deleted FROM expenses WHERE id = :id"),
                {"id": expense_id},
            ).mappings().one()
            assert e_row["status"] == "pending"
            assert e_row["is_deleted"] is False

            # CHECK constraint must reject invalid roles like 'super_admin' or 'gym_owner'.
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO gym_users (id, gym_id, user_id, role, created_at) "
                        "VALUES (:id, :gid, :uid, 'super_admin', now())"
                    ),
                    {"id": str(uuid4()), "gid": gym_id, "uid": str(uuid4())},
                )
    finally:
        command.upgrade(alembic_cfg, "head")
