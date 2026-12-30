"""Explicit, non-autouse fixtures for separately authorized DB tests."""

import sys
from pathlib import Path

import pytest


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _require_profile(request, profile: str) -> None:
    from app.db.safety import require_database_test_profile

    if request.config.getoption("--db-profile") != profile:
        raise RuntimeError(f"This fixture requires --db-profile={profile}")
    require_database_test_profile(profile)


@pytest.fixture
def db_session(request):
    """Open one explicitly authorized tenant-role session; perform no cleanup."""
    _require_profile(request, "tenant")
    from app.db.database import SessionLocal
    from app.db.safety import verify_test_database_identity

    verify_test_database_identity("APP")
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def platform_db_session(request):
    _require_profile(request, "tenant")
    from app.db.database import PlatformSessionLocal
    from app.db.safety import verify_test_database_identity

    verify_test_database_identity("PLATFORM")
    session = PlatformSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(request):
    """Create a test client only under the separately authorized tenant profile."""
    _require_profile(request, "tenant")
    from fastapi.testclient import TestClient

    from app.db.safety import verify_test_database_identity
    from app.main import app

    verify_test_database_identity("APP")
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def apply_test_migrations(request):
    """Run Alembic only when an explicitly marked migration test requests it."""
    _require_profile(request, "migrations")
    from alembic import command
    from alembic.config import Config

    from app.db.migration_database import get_migration_engine

    engine = get_migration_engine()
    connection = None
    try:
        connection = engine.connect()
        alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
        # env.py verifies this exact connection, applies SET LOCAL ROLE, and
        # passes it through to Alembic. No separate preflight engine is opened.
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "head")
        yield
    finally:
        if connection is not None:
            connection.close()
        engine.dispose()
