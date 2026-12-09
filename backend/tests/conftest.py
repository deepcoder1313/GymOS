import os
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

# Ensure backend/ is importable regardless of pytest invocation working directory.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Configure isolated local Docker test database BEFORE importing app modules.
os.environ["DB_HOST"] = os.environ.get("TEST_DB_HOST", "127.0.0.1")
os.environ["DB_PORT"] = os.environ.get("TEST_DB_PORT", "55432")
os.environ["DB_USER"] = os.environ.get("TEST_DB_USER", "postgres")
os.environ["DB_PASSWORD"] = os.environ.get("TEST_DB_PASSWORD", "gymos_test_pw")
os.environ["DB_NAME"] = os.environ.get("TEST_DB_NAME", "gymos_test")
os.environ["SECRET_KEY"] = os.environ.get(
    "TEST_SECRET_KEY",
    "test-only-jwt-signing-key-never-use-in-production-0123456789abcdef",
)

# Safety guard: refuse to run automated tests against any Supabase or non-local host.
_host = os.environ["DB_HOST"].lower()
if "supabase" in _host or _host not in {"127.0.0.1", "localhost"}:
    raise RuntimeError(f"Refusing to run tests against non-local DB_HOST={_host!r}")

from app.db.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def apply_test_migrations():
    """Run all Alembic migrations cleanly against the local Docker test DB."""
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.upgrade(alembic_cfg, "head")
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_database():
    """Truncate all application tables between tests for deterministic isolation."""
    yield
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE "
                "audit_logs, notifications, expenses, attendance, "
                "payments, member_memberships, membership_plans, members, "
                "gym_users, users, gyms "
                "RESTART IDENTITY CASCADE"
            )
        )


@pytest.fixture
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
