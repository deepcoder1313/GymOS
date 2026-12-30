"""Legacy-record preservation across the pre-C3 GymOS migrations.

Real PostgreSQL integration test. It must only run against a separately
provisioned, approved, disposable migration database. It never upgrades to C3.
"""

from decimal import Decimal
from pathlib import Path
import re
import sys
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

BASELINE_REVISION = "533f7c7167df"
TARGET_REVISION = "b2c3d4e5f6a7"
SCHEMA_OWNER = "gymos_schema_owner"

pytestmark = pytest.mark.migration


def _require_migrations_profile(request) -> None:
    from app.db.safety import require_database_test_profile

    if request.config.getoption("--db-profile") != "migrations":
        raise RuntimeError("This test requires --db-profile=migrations")
    require_database_test_profile("migrations")


def _set_and_verify_schema_owner(connection) -> None:
    from app.db.migration_database import verify_migration_owner_identity

    connection.exec_driver_sql(f"SET LOCAL ROLE {SCHEMA_OWNER}")
    verify_migration_owner_identity(connection)


def _read_single_revision(connection) -> str:
    revisions = connection.execute(
        text("SELECT version_num FROM public.alembic_version")
    ).scalars().all()
    if len(revisions) != 1:
        raise RuntimeError("Expected exactly one Alembic revision row")
    return revisions[0]


def _verify_legacy_table_owners(connection) -> None:
    expected_tables = {
        "gyms", "users", "gym_users", "expenses", "alembic_version"
    }
    rows = connection.execute(
        text(
            """
            SELECT c.relname, pg_get_userbyid(c.relowner) AS owner_name
            FROM pg_catalog.pg_class AS c
            JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
              AND c.relkind IN ('r', 'p')
              AND c.relname = ANY(:table_names)
            """
        ),
        {"table_names": sorted(expected_tables)},
    ).mappings().all()

    actual = {row["relname"]: row["owner_name"] for row in rows}
    if set(actual) != expected_tables:
        raise RuntimeError("One or more required legacy tables are missing")
    if any(owner != SCHEMA_OWNER for owner in actual.values()):
        raise RuntimeError("Legacy table ownership does not match schema owner")


def _normalize_default_expression(expression: str) -> str:
    """Normalize harmless PostgreSQL formatting and string-type casts."""
    normalized = " ".join(expression.strip().lower().split())
    normalized = re.sub(
        r"::\s*(?:character varying|varchar|text)(?:\s*\(\s*\d+\s*\))?\b",
        "",
        normalized,
    )

    # pg_get_expr may wrap a simple expression in redundant outer parentheses.
    while normalized.startswith("(") and normalized.endswith(")"):
        depth = 0
        encloses_entire_expression = True
        for index, character in enumerate(normalized):
            if character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth == 0 and index != len(normalized) - 1:
                    encloses_entire_expression = False
                    break
        if not encloses_entire_expression or depth != 0:
            break
        normalized = normalized[1:-1].strip()

    return normalized


def _verify_default(connection, table_name: str, column_name: str, expected: str):
    expression = connection.execute(
        text(
            """
            SELECT pg_get_expr(d.adbin, d.adrelid)
            FROM pg_catalog.pg_attribute AS a
            JOIN pg_catalog.pg_class AS c ON c.oid = a.attrelid
            JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
            LEFT JOIN pg_catalog.pg_attrdef AS d
              ON d.adrelid = c.oid AND d.adnum = a.attnum
            WHERE n.nspname = 'public'
              AND c.relname = :table_name
              AND a.attname = :column_name
              AND NOT a.attisdropped
            """
        ),
        {"table_name": table_name, "column_name": column_name},
    ).scalar_one_or_none()

    if expression is None or _normalize_default_expression(expression) != expected.lower():
        raise AssertionError(
            f"Unexpected or missing default for {table_name}.{column_name}; "
            f"expected {expected!r}, received {expression!r}"
        )


@pytest.fixture
def legacy_migration_fixture(request):
    """Seed the exact historical baseline and upgrade only to pre-C3."""
    _require_migrations_profile(request)

    from app.db.migration_database import (
        get_migration_engine,
        verify_migration_identity,
    )
    from app.db.safety import verify_test_database_identity

    engine = get_migration_engine()
    connection = None
    try:
        connection = engine.connect()

        verify_test_database_identity("MIGRATION", connection=connection)
        verify_migration_identity(connection)
        if connection.in_transaction():
            connection.rollback()

        # Read-only preflight: exact baseline and object ownership.
        with connection.begin():
            _set_and_verify_schema_owner(connection)
            if _read_single_revision(connection) != BASELINE_REVISION:
                raise RuntimeError(
                    "Test requires the exact 533f7c7167df baseline"
                )
            _verify_legacy_table_owners(connection)

        gym_id, user_id = uuid4(), uuid4()
        association_id, expense_id = uuid4(), uuid4()

        # Commit the fixture records before Alembic opens its migration txn.
        with connection.begin():
            _set_and_verify_schema_owner(connection)
            connection.execute(
                text(
                    """
                    INSERT INTO public.gyms
                        (id, name, email, is_active, created_at)
                    VALUES (:id, 'Legacy Gym', :email, TRUE, now())
                    """
                ),
                {"id": gym_id, "email": f"legacy-{gym_id}@gym.test"},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO public.users
                        (id, full_name, email, hashed_password, is_active, created_at)
                    VALUES (:id, 'Legacy Owner', :email, 'integration-test-hash',
                            TRUE, now())
                    """
                ),
                {"id": user_id, "email": f"legacy-owner-{user_id}@gym.test"},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO public.gym_users
                        (id, gym_id, user_id, role, created_at)
                    VALUES (:id, :gym_id, :user_id, 'gym_owner', now())
                    """
                ),
                {
                    "id": association_id,
                    "gym_id": gym_id,
                    "user_id": user_id,
                },
            )
            connection.execute(
                text(
                    """
                    INSERT INTO public.expenses
                        (id, gym_id, title, category, amount, expense_date, created_at)
                    VALUES (:id, :gym_id, 'Legacy Rent', 'Rent', 1000.00, now(), now())
                    """
                ),
                {"id": expense_id, "gym_id": gym_id},
            )

        # env.py re-verifies the login and switches role within Alembic's txn.
        alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        alembic_cfg.set_main_option(
            "script_location", str(BACKEND_DIR / "migrations")
        )
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, TARGET_REVISION)

        yield {
            "connection": connection,
            "gym_id": gym_id,
            "user_id": user_id,
            "association_id": association_id,
            "expense_id": expense_id,
        }
    finally:
        if connection is not None:
            connection.close()
        engine.dispose()


def test_legacy_records_survive_rbac_and_expense_migrations(
    legacy_migration_fixture,
):
    """Verify preservation, normalized roles, defaults, constraints and revision."""
    from app.db.migration_database import verify_migration_identity

    connection = legacy_migration_fixture["connection"]
    gym_id = legacy_migration_fixture["gym_id"]
    user_id = legacy_migration_fixture["user_id"]
    association_id = legacy_migration_fixture["association_id"]
    expense_id = legacy_migration_fixture["expense_id"]

    with connection.begin():
        verify_migration_identity(connection)
        _set_and_verify_schema_owner(connection)

        assert _read_single_revision(connection) == TARGET_REVISION
        _verify_legacy_table_owners(connection)

        gym = connection.execute(
            text(
                "SELECT id, name, email, is_active "
                "FROM public.gyms WHERE id = :id"
            ),
            {"id": gym_id},
        ).mappings().one()
        assert gym["id"] == gym_id
        assert gym["name"] == "Legacy Gym"
        assert gym["email"] == f"legacy-{gym_id}@gym.test"
        assert gym["is_active"] is True

        user = connection.execute(
            text(
                "SELECT id, full_name, email, is_active, is_super_admin "
                "FROM public.users WHERE id = :id"
            ),
            {"id": user_id},
        ).mappings().one()
        assert user["id"] == user_id
        assert user["full_name"] == "Legacy Owner"
        assert user["email"] == f"legacy-owner-{user_id}@gym.test"
        assert user["is_active"] is True
        assert user["is_super_admin"] is False

        association = connection.execute(
            text(
                "SELECT id, gym_id, user_id, role, is_active "
                "FROM public.gym_users WHERE id = :id"
            ),
            {"id": association_id},
        ).mappings().one()
        assert association["id"] == association_id
        assert association["gym_id"] == gym_id
        assert association["user_id"] == user_id
        assert association["role"] == "owner"
        assert association["is_active"] is True

        expense = connection.execute(
            text(
                """
                SELECT id, gym_id, title, category, amount, status, is_deleted
                FROM public.expenses WHERE id = :id
                """
            ),
            {"id": expense_id},
        ).mappings().one()
        assert expense["id"] == expense_id
        assert expense["gym_id"] == gym_id
        assert expense["title"] == "Legacy Rent"
        assert expense["category"] == "Rent"
        assert expense["amount"] == Decimal("1000.00")
        assert expense["status"] == "pending"
        assert expense["is_deleted"] is False

        _verify_default(connection, "gym_users", "is_active", "true")
        _verify_default(connection, "users", "is_super_admin", "false")
        _verify_default(connection, "expenses", "status", "'pending'")
        _verify_default(connection, "expenses", "is_deleted", "false")

    # Use a second valid user so the role CHECK, not an FK or unique
    # constraint, is what rejects the invalid association. Keep the probe
    # inside one outer transaction and roll it back so no probe row remains.
    invalid_user_id = uuid4()
    probe_transaction = connection.begin()
    try:
        _set_and_verify_schema_owner(connection)
        connection.execute(
            text(
                """
                INSERT INTO public.users
                    (id, full_name, email, hashed_password, is_active, created_at)
                VALUES
                    (:id, 'Constraint Probe', :email,
                     'integration-test-hash', TRUE, now())
                """
            ),
            {
                "id": invalid_user_id,
                "email": f"constraint-probe-{invalid_user_id}@gym.test",
            },
        )

        try:
            # The savepoint lets us inspect the PostgreSQL error while keeping
            # the outer transaction available for an explicit final rollback.
            with connection.begin_nested():
                _set_and_verify_schema_owner(connection)
                connection.execute(
                    text(
                        """
                        INSERT INTO public.gym_users
                            (id, gym_id, user_id, role, created_at)
                        VALUES (:id, :gym_id, :user_id, 'super_admin', now())
                        """
                    ),
                    {
                        "id": uuid4(),
                        "gym_id": gym_id,
                        "user_id": invalid_user_id,
                    },
                )
        except IntegrityError as exc:
            sqlstate = (
                getattr(exc.orig, "sqlstate", None)
                or getattr(exc.orig, "pgcode", None)
            )
            assert sqlstate == "23514", (
                "Expected PostgreSQL check_violation (23514) for invalid role; "
                f"received SQLSTATE {sqlstate!r}"
            )
        else:
            pytest.fail("The gym_users role constraint accepted super_admin")
    finally:
        if probe_transaction.is_active:
            probe_transaction.rollback()
