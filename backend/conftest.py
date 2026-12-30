"""Safe default pytest policy for the GymOS backend."""

import sys
from pathlib import Path

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine


BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import safety  # noqa: E402


def pytest_addoption(parser):
    group = parser.getgroup("gymos database tests")
    group.addoption(
        "--run-db-tests",
        action="store_true",
        default=False,
        help="opt in to a separately provisioned GymOS database-test profile",
    )
    group.addoption(
        "--db-profile",
        choices=("migrations", "tenant"),
        default=None,
        help="select the isolated migration or tenant PostgreSQL test profile",
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "db: requires the isolated tenant DB profile")
    config.addinivalue_line(
        "markers", "migration: requires the isolated migration DB profile"
    )

    # A static scan only: this does not import test modules or execute DB/Docker
    # operations. It rejects direct driver and unguarded-engine construction.
    safety._validate_test_connection_sources()

    run_db_tests = config.getoption("--run-db-tests")
    profile = config.getoption("--db-profile")
    if not run_db_tests and profile is not None:
        raise pytest.UsageError("--db-profile requires --run-db-tests")
    if run_db_tests and profile is None:
        raise pytest.UsageError(
            "--run-db-tests requires --db-profile=migrations or --db-profile=tenant"
        )
    if run_db_tests:
        try:
            safety.authorize_database_test_profile(profile)
        except RuntimeError as exc:
            raise pytest.UsageError(str(exc)) from None


def pytest_collection_modifyitems(config, items):
    tenant_fixtures = {"db_session", "platform_db_session", "client"}
    migration_fixtures = {"apply_test_migrations"}
    if not config.getoption("--run-db-tests"):
        skip_db = pytest.mark.skip(
            reason="database integration tests require explicit --run-db-tests authorization"
        )
        for item in items:
            requests_db_fixture = bool(
                (tenant_fixtures | migration_fixtures).intersection(item.fixturenames)
            )
            if (
                item.get_closest_marker("db")
                or item.get_closest_marker("migration")
                or requests_db_fixture
            ):
                item.add_marker(skip_db)
        return

    profile = config.getoption("--db-profile")
    for item in items:
        if (
            (
                item.get_closest_marker("db")
                or tenant_fixtures.intersection(item.fixturenames)
            )
            and profile != "tenant"
        ):
            item.add_marker(pytest.mark.skip(reason="test requires --db-profile=tenant"))
        if (
            (
                item.get_closest_marker("migration")
                or migration_fixtures.intersection(item.fixturenames)
            )
            and profile != "migrations"
        ):
            item.add_marker(pytest.mark.skip(reason="test requires --db-profile=migrations"))


@event.listens_for(Engine, "do_connect")
def _guard_every_sqlalchemy_connection(dialect, connection_record, cargs, cparams):
    """Reject DBAPI connects before sockets, except private SQLite memory DBs."""
    if dialect.name == "sqlite":
        database_name = cparams.get("database")
        if database_name is None and cargs:
            database_name = cargs[0]
        if database_name == ":memory:":
            return
    safety.validate_test_sqlalchemy_connect_target(dialect, cargs, cparams)
