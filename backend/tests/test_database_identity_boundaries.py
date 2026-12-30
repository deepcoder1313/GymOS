"""In-memory contracts for FastAPI database identity boundaries."""
import ast
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.db import database, migration_database, safety
from app.db.context_signing import (
    sign_auth_lookup,
    sign_platform_context,
    sign_platform_registration,
    sign_tenant_context,
)
from app.core import dependencies


class _FakeIdentityCursor:
    def __init__(self, row):
        self.row = row
        self.statement = None
        self.closed = False

    def execute(self, statement):
        self.statement = statement

    def fetchone(self):
        return self.row

    def close(self):
        self.closed = True


class _FakeIdentityConnection:
    def __init__(self, row):
        self.test_cursor = _FakeIdentityCursor(row)
        self.rollback_count = 0

    def cursor(self):
        return self.test_cursor

    def rollback(self):
        self.rollback_count += 1


def test_migration_factory_is_not_exported_from_fastapi_database_module():
    assert not hasattr(database, "get_migration_engine")
    assert callable(migration_database.get_migration_engine)


def test_fastapi_routes_do_not_import_the_migration_database_factory():
    routes_dir = Path(database.__file__).resolve().parents[1] / "api" / "routes"
    for route_path in routes_dir.glob("*.py"):
        tree = ast.parse(route_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert node.module != "app.db.migration_database"
                assert "get_migration_engine" not in {
                    alias.name for alias in node.names
                }
            elif isinstance(node, ast.Import):
                assert all(
                    alias.name != "app.db.migration_database"
                    for alias in node.names
                )


def test_get_db_binds_only_the_runtime_engine(monkeypatch):
    runtime = SimpleNamespace(_gymos_identity="APP")

    def forbidden_admin_engine():
        raise AssertionError("runtime dependency attempted to create an admin engine")

    monkeypatch.setattr(database, "get_runtime_engine", lambda: runtime)
    monkeypatch.setattr(database, "get_platform_engine", forbidden_admin_engine)
    monkeypatch.setattr(migration_database, "get_migration_engine", forbidden_admin_engine)

    monkeypatch.setattr(database, "_new_session", lambda _factory: Session(bind=runtime))
    generator = database.get_db()
    session = next(generator)
    try:
        assert session.get_bind() is runtime
    finally:
        generator.close()


def test_platform_dependency_binds_only_the_platform_engine(monkeypatch):
    platform = SimpleNamespace(_gymos_identity="PLATFORM")

    def forbidden_other_engine():
        raise AssertionError("platform dependency attempted another DB identity")

    monkeypatch.setattr(database, "get_platform_engine", lambda: platform)
    monkeypatch.setattr(database, "get_runtime_engine", forbidden_other_engine)
    monkeypatch.setattr(migration_database, "get_migration_engine", forbidden_other_engine)

    monkeypatch.setattr(database, "_new_session", lambda _factory: Session(bind=platform))
    generator = database.get_platform_db()
    session = next(generator)
    try:
        assert session.get_bind() is platform
    finally:
        generator.close()


def test_pytest_engine_settings_fail_closed_without_profile_authorization(monkeypatch):
    monkeypatch.setattr(safety, "is_pytest_process", lambda: True)
    monkeypatch.setattr(safety, "_database_test_authorized", False)
    for name in (
        "APP_DB_HOST",
        "APP_DB_PORT",
        "APP_DB_NAME",
        "APP_DB_USER",
        "APP_DB_PASSWORD",
        "DB_HOST",
        "DB_USER",
        "DATABASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(RuntimeError, match="disabled in pytest without an approved profile"):
        database._engine_settings("APP")


def test_unprovisioned_db_profiles_fail_before_docker_or_database_checks(monkeypatch):
    monkeypatch.setattr(safety, "is_pytest_process", lambda: True)
    monkeypatch.setattr(safety, "inspect_test_container", lambda **_kwargs: pytest.fail("Docker check ran"))

    for profile in ("migrations", "tenant"):
        with pytest.raises(RuntimeError, match="is not provisioned"):
            safety.authorize_database_test_profile(profile)
        assert not safety.is_database_test_authorized()


def test_authorized_test_process_cannot_switch_database_profiles(monkeypatch):
    monkeypatch.setattr(safety, "is_pytest_process", lambda: True)
    monkeypatch.setattr(
        safety,
        "PROVISIONED_DATABASE_TEST_PROFILES",
        frozenset({"tenant", "migrations"}),
    )
    monkeypatch.setattr(safety, "_configured", True)
    monkeypatch.setattr(safety, "_database_test_authorized", True)
    monkeypatch.setattr(safety, "_database_test_profile", "tenant")

    with pytest.raises(RuntimeError, match="cannot switch database profiles"):
        safety.authorize_database_test_profile("migrations")


def _authorize_fake_test_connect_target(monkeypatch, *, profile="tenant"):
    approved = {
        "APP": {
            "host": "127.0.0.1",
            "port": "54329",
            "database": "unit_tenant_database",
            "username": "gymos_runtime",
            "password": "synthetic-runtime-password",
        },
        "PLATFORM": {
            "host": "127.0.0.1",
            "port": "54329",
            "database": "unit_tenant_database",
            "username": "gymos_platform_runtime",
            "password": "synthetic-platform-password",
        },
        "MIGRATION": {
            "host": "127.0.0.1",
            "port": "54329",
            "database": "unit_migration_database",
            "username": "gymos_migrator",
            "password": "synthetic-migration-password",
        },
    }
    monkeypatch.setattr(safety, "is_pytest_process", lambda: True)
    monkeypatch.setattr(safety, "_database_test_authorized", True)
    monkeypatch.setattr(safety, "_database_test_profile", profile)
    monkeypatch.setattr(
        safety,
        "get_test_database_settings",
        lambda identity: dict(approved[identity]),
    )
    return approved


@pytest.mark.parametrize("identity", ["APP", "PLATFORM", "MIGRATION"])
def test_global_sqlalchemy_guard_accepts_only_an_approved_test_identity(
    monkeypatch, identity
):
    profile = "migrations" if identity == "MIGRATION" else "tenant"
    approved = _authorize_fake_test_connect_target(monkeypatch, profile=profile)[identity]
    safety.validate_test_sqlalchemy_connect_target(
        SimpleNamespace(name="postgresql"),
        [],
        {
            "host": approved["host"],
            "port": int(approved["port"]),
            "dbname": approved["database"],
            "user": approved["username"],
            "password": approved["password"],
        },
    )


@pytest.mark.parametrize(
    "override",
    [
        {"host": "remote.test.invalid"},
        {"port": 5432},
        {"dbname": "another_database"},
        {"user": "arbitrary_admin"},
        {"password": "different-synthetic-password"},
        {"hostaddr": "203.0.113.10"},
    ],
)
def test_global_sqlalchemy_guard_rejects_unapproved_or_redirected_targets(
    monkeypatch, override
):
    approved = _authorize_fake_test_connect_target(monkeypatch, profile="tenant")["APP"]
    cparams = {
        "host": approved["host"],
        "port": int(approved["port"]),
        "dbname": approved["database"],
        "user": approved["username"],
        "password": approved["password"],
    }
    cparams.update(override)

    with pytest.raises(RuntimeError, match="SQLAlchemy test connection") as exc_info:
        safety.validate_test_sqlalchemy_connect_target(
            SimpleNamespace(name="postgresql"), [], cparams
        )

    assert approved["password"] not in str(exc_info.value)


def test_global_sqlalchemy_guard_rejects_positional_and_non_postgresql_connects(
    monkeypatch,
):
    approved = _authorize_fake_test_connect_target(monkeypatch, profile="tenant")["APP"]
    cparams = {
        "host": approved["host"],
        "port": int(approved["port"]),
        "dbname": approved["database"],
        "user": approved["username"],
        "password": approved["password"],
    }

    with pytest.raises(RuntimeError, match="argument shape"):
        safety.validate_test_sqlalchemy_connect_target(
            SimpleNamespace(name="postgresql"), ["unreviewed-positional-argument"], cparams
        )
    with pytest.raises(RuntimeError, match="argument shape"):
        safety.validate_test_sqlalchemy_connect_target(
            SimpleNamespace(name="sqlite"), [], cparams
        )


def test_pytest_conftests_have_no_autouse_database_or_collection_setup():
    backend_dir = Path(database.__file__).resolve().parents[2]
    root_source = (backend_dir / "conftest.py").read_text(encoding="utf-8")
    nested_source = (backend_dir / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert 'default=False' in root_source
    assert 'if not config.getoption("--run-db-tests")' in root_source
    assert 'safety.authorize_database_test_profile(profile)' in root_source
    assert not any(
        operation in nested_source.upper()
        for operation in ("TRUNCATE TABLE", "DELETE FROM", "DROP TABLE")
    )

    for relative_path in ("conftest.py", "tests/conftest.py"):
        path = backend_dir / relative_path
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for statement in tree.body:
            assert not (
                isinstance(statement, ast.Expr)
                and isinstance(statement.value, ast.Call)
                and isinstance(statement.value.func, ast.Name)
                and statement.value.func.id
                in {"configure_test_environment", "verify_test_database_identity"}
            )
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for decorator in statement.decorator_list:
                    if not isinstance(decorator, ast.Call):
                        continue
                    if not isinstance(decorator.func, ast.Attribute):
                        continue
                    if decorator.func.attr != "fixture":
                        continue
                    assert not any(
                        keyword.arg == "autouse"
                        and isinstance(keyword.value, ast.Constant)
                        and keyword.value.value is True
                        for keyword in decorator.keywords
                    )


def test_production_connection_identity_is_verified_from_postgres_response():
    connection = _FakeIdentityConnection(
        ("gymos_unit", "gymos_runtime", "gymos_runtime")
    )

    safety.validate_postgres_connection_identity(
        connection,
        expected_database="gymos_unit",
        expected_user="gymos_runtime",
    )

    assert connection.test_cursor.statement == (
        "SELECT current_database(), current_user, session_user"
    )
    assert connection.test_cursor.closed is True
    assert connection.rollback_count == 1


def test_production_connection_identity_mismatch_fails_without_echoing_values():
    connection = _FakeIdentityConnection(
        ("unexpected_db", "unexpected_login", "unexpected_login")
    )

    with pytest.raises(RuntimeError, match="could not be verified") as exc_info:
        safety.validate_postgres_connection_identity(
            connection,
            expected_database="gymos_unit",
            expected_user="gymos_runtime",
        )

    assert "unexpected_db" not in str(exc_info.value)
    assert "unexpected_login" not in str(exc_info.value)
    assert connection.test_cursor.closed is True
    assert connection.rollback_count >= 1


def test_runtime_engine_requires_its_explicit_login_and_app_variables(monkeypatch):
    monkeypatch.setattr(safety, "is_pytest_process", lambda: False)
    database.get_runtime_engine.cache_clear()
    for name, value in {
        "APP_DB_HOST": "runtime-db.invalid",
        "APP_DB_PORT": "5432",
        "APP_DB_NAME": "gymos",
        "APP_DB_USER": "gymos_runtime",
        "APP_DB_PASSWORD": "placeholder",
        "PLATFORM_DB_USER": "different-platform-user",
        "MIGRATION_DB_USER": "different-migration-user",
        "DB_USER": "legacy-admin-user",
    }.items():
        monkeypatch.setenv(name, value)

    runtime = database.get_runtime_engine()
    try:
        assert runtime.url.host == "runtime-db.invalid"
        assert runtime.url.username == "gymos_runtime"
        assert runtime.url.database == "gymos"
    finally:
        runtime.dispose()
        database.get_runtime_engine.cache_clear()


def test_runtime_engine_rejects_incorrect_username(monkeypatch):
    monkeypatch.setattr(safety, "is_pytest_process", lambda: False)
    database.get_runtime_engine.cache_clear()
    for name, value in {
        "APP_DB_HOST": "runtime-db.invalid",
        "APP_DB_PORT": "5432",
        "APP_DB_NAME": "gymos",
        "APP_DB_USER": "gymos_dev",
        "APP_DB_PASSWORD": "placeholder",
    }.items():
        monkeypatch.setenv(name, value)

    try:
        with pytest.raises(RuntimeError, match="dedicated gymos_runtime login"):
            database.get_runtime_engine()
    finally:
        database.get_runtime_engine.cache_clear()


def test_platform_engine_rejects_incorrect_username(monkeypatch):
    monkeypatch.setattr(safety, "is_pytest_process", lambda: False)
    database.get_platform_engine.cache_clear()
    for name, value in {
        "PLATFORM_DB_HOST": "platform-db.invalid",
        "PLATFORM_DB_PORT": "5432",
        "PLATFORM_DB_NAME": "gymos",
        "PLATFORM_DB_USER": "gymos_dev",
        "PLATFORM_DB_PASSWORD": "placeholder",
    }.items():
        monkeypatch.setenv(name, value)

    try:
        with pytest.raises(RuntimeError, match="dedicated gymos_platform_runtime login"):
            database.get_platform_engine()
    finally:
        database.get_platform_engine.cache_clear()


def test_migration_engine_uses_only_explicit_migration_variables(monkeypatch):
    monkeypatch.setattr(safety, "is_pytest_process", lambda: False)
    migration_database.get_migration_engine.cache_clear()
    for name, value in {
        "MIGRATION_DB_HOST": "migration-db.invalid",
        "MIGRATION_DB_PORT": "5432",
        "MIGRATION_DB_NAME": "gymos",
        "MIGRATION_DB_USER": "gymos_migrator",
        "MIGRATION_DB_PASSWORD": "placeholder",
        "DB_HOST": "legacy-db.invalid",
        "DB_USER": "legacy-admin-user",
        "DB_PASSWORD": "placeholder",
    }.items():
        monkeypatch.setenv(name, value)

    migration = migration_database.get_migration_engine()
    try:
        assert migration.url.host == "migration-db.invalid"
        assert migration.url.username == "gymos_migrator"
        assert migration.url.database == "gymos"
    finally:
        migration.dispose()
        migration_database.get_migration_engine.cache_clear()


@pytest.mark.parametrize("wrong_user", ["arbitrary-superuser", "gymos_dev"])
def test_migration_engine_rejects_substituted_administrator(monkeypatch, wrong_user):
    monkeypatch.setattr(safety, "is_pytest_process", lambda: False)
    migration_database.get_migration_engine.cache_clear()
    for name, value in {
        "MIGRATION_DB_HOST": "migration-db.invalid",
        "MIGRATION_DB_PORT": "5432",
        "MIGRATION_DB_NAME": "gymos",
        "MIGRATION_DB_USER": wrong_user,
        "MIGRATION_DB_PASSWORD": "placeholder",
    }.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(RuntimeError, match="pinned gymos_migrator"):
        migration_database.get_migration_engine()


def _approved_migration_identity(*, session_user=None, current_user=None):
    return {
        "session_identity": session_user or "gymos_migrator",
        "effective_identity": current_user or "gymos_migrator",
        "migration_role": "gymos_migrator",
        "migration_can_login": True,
        "migration_is_superuser": False,
        "migration_bypass_rls": False,
        "migration_inherits": False,
        "migration_can_create_database": False,
        "migration_can_create_roles": False,
        "migration_can_replicate": False,
        "schema_owner_role": "gymos_schema_owner",
        "owner_can_login": False,
        "owner_is_superuser": False,
        "owner_bypass_rls": False,
        "owner_inherits": False,
        "owner_can_create_database": False,
        "owner_can_create_roles": False,
        "owner_can_replicate": False,
    }


def _approved_role_memberships():
    return {
        ("gymos_schema_owner", "gymos_migrator", False, True, False),
        ("gymos_app", "gymos_runtime", False, True, False),
        ("gymos_platform_admin", "gymos_platform_runtime", False, True, False),
    }


def test_migration_login_rejects_superuser_bypass_and_admin_attributes():
    valid = _approved_migration_identity()
    assert migration_database.validate_migration_identity(
        valid, _approved_role_memberships()
    ) is None

    for field in (
        "migration_is_superuser",
        "migration_bypass_rls",
        "migration_inherits",
        "migration_can_create_database",
        "migration_can_create_roles",
        "migration_can_replicate",
    ):
        invalid = {**valid, field: True}
        with pytest.raises(RuntimeError, match="nonprivileged"):
            migration_database.validate_migration_identity(
                invalid, _approved_role_memberships()
            )

    invalid = {**valid, "migration_role": "arbitrary_superuser"}
    with pytest.raises(RuntimeError, match="approved identities"):
        migration_database.validate_migration_identity(
            invalid, _approved_role_memberships()
        )


def test_migration_owner_must_be_nologin_and_nonprivileged():
    valid = _approved_migration_identity(
        session_user="gymos_migrator",
        current_user="gymos_schema_owner",
    )
    assert migration_database.validate_migration_owner_identity(
        valid, _approved_role_memberships()
    ) is None

    for field in (
        "owner_can_login",
        "owner_is_superuser",
        "owner_bypass_rls",
        "owner_inherits",
        "owner_can_create_database",
        "owner_can_create_roles",
        "owner_can_replicate",
    ):
        invalid = {**valid, field: True}
        with pytest.raises(RuntimeError, match="nonprivileged"):
            migration_database.validate_migration_owner_identity(
                invalid, _approved_role_memberships()
            )


def test_migration_identity_boundaries_distinguish_session_and_effective_user():
    approved_memberships = _approved_role_memberships()
    migration_database.validate_migration_identity(
        _approved_migration_identity(), approved_memberships
    )
    migration_database.validate_migration_owner_identity(
        _approved_migration_identity(
            session_user="gymos_migrator",
            current_user="gymos_schema_owner",
        ),
        approved_memberships,
    )

    with pytest.raises(RuntimeError, match="Before the migration role switch"):
        migration_database.validate_migration_identity(
            _approved_migration_identity(current_user="gymos_schema_owner"),
            approved_memberships,
        )
    with pytest.raises(RuntimeError, match="After the migration role switch"):
        migration_database.validate_migration_owner_identity(
            _approved_migration_identity(), approved_memberships
        )
    with pytest.raises(RuntimeError, match="After the migration role switch"):
        migration_database.validate_migration_owner_identity(
            _approved_migration_identity(
                session_user="another_login",
                current_user="gymos_schema_owner",
            ),
            approved_memberships,
        )


def test_migration_membership_validator_accepts_only_approved_set_edges():
    approved = _approved_role_memberships()
    assert migration_database.validate_role_memberships(approved) is None
    # Memberships unrelated to protected GymOS roles are outside this
    # validator's boundary and must not cause a false positive.
    assert migration_database.validate_role_memberships(
        approved | {("unrelated_group", "unrelated_user", True, True, False)}
    ) is None

    invalid_graphs = (
        approved | {("gymos_schema_owner", "unexpected_login", False, True, False)},
        approved | {("higher_role", "gymos_schema_owner", False, True, False)},
        approved
        | {
            ("intermediate_role", "gymos_migrator", False, True, False),
            ("gymos_schema_owner", "intermediate_role", False, True, False),
        },
        approved
        | {
            ("intermediate_role", "gymos_runtime", False, True, False),
            ("gymos_schema_owner", "intermediate_role", False, True, False),
        },
        approved | {("gymos_schema_owner", "gymos_app", False, True, False)},
        approved | {("gymos_schema_owner", "gymos_platform_admin", False, True, False)},
        approved | {("gymos_schema_owner", "gymos_runtime", False, True, False)},
        approved | {("gymos_schema_owner", "gymos_migrator", True, True, False)},
        approved | {("gymos_schema_owner", "gymos_migrator", False, False, False)},
        approved | {("gymos_schema_owner", "gymos_migrator", False, True, True)},
        approved - {("gymos_schema_owner", "gymos_migrator", False, True, False)},
        approved | {("gymos_schema_owner", "gymos_migrator", 0, True, False)},
        approved | {("gymos_schema_owner", "gymos_migrator", False, True)},
    )
    for memberships in invalid_graphs:
        with pytest.raises(RuntimeError, match="approved GymOS identity graph"):
            migration_database.validate_role_memberships(memberships)

    with pytest.raises(RuntimeError, match="Duplicate PostgreSQL role membership"):
        migration_database.validate_role_memberships(
            list(approved) + [next(iter(approved))]
        )


def test_migration_catalog_queries_check_both_membership_directions():
    assert "SESSION_USER AS session_identity" in str(
        migration_database._IDENTITY_SQL
    )
    assert "CURRENT_USER AS effective_identity" in str(
        migration_database._IDENTITY_SQL
    )
    assert "granted_role.oid = membership.roleid" in str(
        migration_database._MEMBERSHIPS_SQL
    )
    assert "member_role.oid = membership.member" in str(
        migration_database._MEMBERSHIPS_SQL
    )


def test_migration_verifier_binds_only_protected_role_names_in_catalog_query():
    identity = _approved_migration_identity()
    memberships = list(_approved_role_memberships())
    calls = []

    class _FakeResult:
        def __init__(self, *, identity_row=None, membership_rows=()):
            self.identity_row = identity_row
            self.membership_rows = membership_rows

        def mappings(self):
            return self

        def one_or_none(self):
            return self.identity_row

        def all(self):
            return self.membership_rows

    class _FakeConnection:
        def execute(self, statement, parameters=None):
            calls.append((statement, parameters))
            if statement is migration_database._IDENTITY_SQL:
                return _FakeResult(identity_row=identity)
            return _FakeResult(membership_rows=memberships)

    migration_database.verify_migration_identity(_FakeConnection())

    assert len(calls) == 2
    membership_statement, parameters = calls[1]
    assert membership_statement is migration_database._MEMBERSHIPS_SQL
    assert set(parameters.values()) == set(migration_database._PROTECTED_ROLE_NAMES)
    assert "granted_role.rolname IN (" in str(membership_statement)
    assert "OR member_role.rolname IN (" in str(membership_statement)


def test_runtime_membership_graph_cannot_include_schema_owner():
    invalid = _approved_role_memberships() | {
        ("gymos_schema_owner", "gymos_runtime", False, True, False)
    }
    with pytest.raises(RuntimeError, match="approved GymOS identity graph"):
        migration_database.validate_role_memberships(invalid)


@pytest.mark.parametrize("identity", ["APP", "PLATFORM", "MIGRATION"])
def test_legacy_db_user_never_substitutes_identity_settings(monkeypatch, identity):
    monkeypatch.setattr(safety, "is_pytest_process", lambda: False)
    prefix = f"{identity}_DB"
    for suffix in ("HOST", "PORT", "NAME", "USER", "PASSWORD"):
        name = f"{prefix}_{suffix}"
        monkeypatch.delenv(name, raising=False)

    # Generic legacy settings cannot substitute for any named connection.
    monkeypatch.setenv("DB_HOST", "legacy-db.invalid")
    monkeypatch.setenv("DB_USER", "gymos_dev")
    monkeypatch.setenv("DB_PASSWORD", "placeholder")

    with pytest.raises(RuntimeError, match=f"Explicit {identity} database settings"):
        database._engine_settings(identity)

    source = Path(database.__file__).read_text(encoding="utf-8")
    assert "dotenv_values" not in source
    assert "ENV_FILE" not in source


def test_runtime_engine_never_falls_back_to_migration_login(monkeypatch):
    monkeypatch.setattr(safety, "is_pytest_process", lambda: False)
    for suffix in ("HOST", "PORT", "NAME", "USER", "PASSWORD"):
        monkeypatch.delenv(f"APP_DB_{suffix}", raising=False)
    for name, value in {
        "MIGRATION_DB_HOST": "migration-db.invalid",
        "MIGRATION_DB_PORT": "5432",
        "MIGRATION_DB_NAME": "gymos",
        "MIGRATION_DB_USER": "gymos_migrator",
        "MIGRATION_DB_PASSWORD": "placeholder",
    }.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(RuntimeError, match="Explicit APP database settings"):
        database._engine_settings("APP")


def _install_synthetic_test_profile_targets(monkeypatch):
    """Install synthetic target labels used only by pure contract checks."""
    targets = {
        "tenant": {
            "host": safety.EXPECTED_TEST_DB_HOST,
            "port": safety.EXPECTED_TEST_DB_PORT,
            "database": "unit_tenant_database",
        },
        "migrations": {
            "host": safety.EXPECTED_TEST_DB_HOST,
            "port": safety.EXPECTED_TEST_DB_PORT,
            "database": "unit_migration_database",
        },
    }
    monkeypatch.setattr(safety, "APPROVED_TEST_DATABASE_TARGETS", targets)
    for profile, env_names in safety.TEST_PROFILE_TARGET_ENV.items():
        for key, variable in env_names.items():
            monkeypatch.setenv(variable, targets[profile][key])
    return targets


def test_test_database_profiles_have_distinct_exact_approved_targets(monkeypatch):
    targets = _install_synthetic_test_profile_targets(monkeypatch)
    safety.validate_test_profile_targets(targets, targets)
    assert safety.PROVISIONED_DATABASE_TEST_PROFILES == frozenset()


def test_database_profiles_remain_unprovisioned_and_unpinned():
    assert safety.PROVISIONED_DATABASE_TEST_PROFILES == frozenset()
    assert safety.APPROVED_TEST_DATABASE_TARGETS == {}


def test_test_database_profile_contract_rejects_unknown_or_missing_targets(monkeypatch):
    targets = _install_synthetic_test_profile_targets(monkeypatch)
    with pytest.raises(RuntimeError, match="both explicit"):
        safety.validate_test_profile_targets(
            {"tenant": targets["tenant"]}, targets
        )
    with pytest.raises(RuntimeError, match="both explicit"):
        safety.validate_test_profile_targets(
            {**targets, "unknown": targets["tenant"]}, targets
        )


def test_test_database_profile_contract_rejects_shared_or_unpinned_database():
    targets = {
        "tenant": {
            "host": safety.EXPECTED_TEST_DB_HOST,
            "port": safety.EXPECTED_TEST_DB_PORT,
            "database": "same_synthetic_database",
        },
        "migrations": {
            "host": safety.EXPECTED_TEST_DB_HOST,
            "port": safety.EXPECTED_TEST_DB_PORT,
            "database": "same_synthetic_database",
        },
    }
    with pytest.raises(RuntimeError, match="different databases"):
        safety.validate_test_profile_targets(targets, targets)

    unpinned = {**targets, "tenant": {**targets["tenant"], "database": "other_synthetic_db"}}
    with pytest.raises(RuntimeError, match="source-approved pin"):
        safety.validate_test_profile_targets(unpinned, targets)


def test_test_database_settings_fail_closed_when_profile_target_is_missing(monkeypatch):
    _install_synthetic_test_profile_targets(monkeypatch)
    monkeypatch.delenv("TEST_MIGRATION_DB_NAME")
    monkeypatch.setattr(safety, "_configured", True)
    monkeypatch.setattr(safety, "_database_test_authorized", True)
    monkeypatch.setattr(safety, "_database_test_profile", "tenant")
    monkeypatch.setenv("TEST_RUNTIME_DB_USER", "gymos_runtime")
    monkeypatch.setenv("TEST_RUNTIME_DB_PASSWORD", "synthetic-only")

    with pytest.raises(RuntimeError, match="target variables must be explicit"):
        safety.get_test_database_settings("APP")


@pytest.mark.parametrize(
    ("identity", "profile", "expected_user"),
    [
        ("APP", "tenant", "gymos_runtime"),
        ("PLATFORM", "tenant", "gymos_platform_runtime"),
        ("MIGRATION", "migrations", "gymos_migrator"),
    ],
)
def test_test_database_identity_maps_to_profile_target_and_only_its_role(
    monkeypatch, identity, profile, expected_user
):
    targets = _install_synthetic_test_profile_targets(monkeypatch)
    monkeypatch.setattr(safety, "_configured", True)
    monkeypatch.setattr(safety, "_database_test_authorized", True)
    monkeypatch.setattr(safety, "_database_test_profile", profile)
    for name, value in {
        "TEST_RUNTIME_DB_USER": "gymos_runtime",
        "TEST_RUNTIME_DB_PASSWORD": "placeholder",
        "TEST_PLATFORM_DB_USER": "gymos_platform_runtime",
        "TEST_PLATFORM_DB_PASSWORD": "placeholder",
        "TEST_MIGRATION_DB_USER": "gymos_migrator",
        "TEST_MIGRATION_DB_PASSWORD": "placeholder",
    }.items():
        monkeypatch.setenv(name, value)

    settings = safety.get_test_database_settings(identity)
    assert settings["username"] == expected_user
    assert settings["database"] == targets[profile]["database"]
    assert settings["host"] == safety.EXPECTED_TEST_DB_HOST
    assert settings["port"] == safety.EXPECTED_TEST_DB_PORT


@pytest.mark.parametrize(
    ("active_profile", "wrong_identity"),
    [("tenant", "MIGRATION"), ("migrations", "APP"), ("migrations", "PLATFORM")],
)
def test_test_database_profile_rejects_cross_profile_identity(
    monkeypatch, active_profile, wrong_identity
):
    _install_synthetic_test_profile_targets(monkeypatch)
    monkeypatch.setattr(safety, "_configured", True)
    monkeypatch.setattr(safety, "_database_test_authorized", True)
    monkeypatch.setattr(safety, "_database_test_profile", active_profile)
    with pytest.raises(RuntimeError, match="not permitted by the selected test profile"):
        safety.get_test_database_settings(wrong_identity)


def test_global_sqlalchemy_guard_rejects_migration_target_under_tenant_profile(monkeypatch):
    approved = _authorize_fake_test_connect_target(monkeypatch, profile="tenant")
    migration = approved["MIGRATION"]
    with pytest.raises(RuntimeError, match="not an approved local identity"):
        safety.validate_test_sqlalchemy_connect_target(
            SimpleNamespace(name="postgresql"),
            [],
            {
                "host": migration["host"],
                "port": int(migration["port"]),
                "dbname": migration["database"],
                "user": migration["username"],
                "password": migration["password"],
            },
        )


@pytest.mark.parametrize(
    ("ports", "expected"),
    [
        pytest.param(
            {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "54329"}]},
            True,
            id="approved-single-loopback-binding",
        ),
        pytest.param(
            {
                "5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "54329"}],
                "8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}],
            },
            False,
            id="additional-published-port",
        ),
        pytest.param(
            {
                "5432/tcp": [
                    {"HostIp": "127.0.0.1", "HostPort": "54329"},
                    {"HostIp": "127.0.0.1", "HostPort": "54330"},
                ]
            },
            False,
            id="multiple-postgresql-bindings",
        ),
        pytest.param(
            {"5432/tcp": [{"HostIp": "0.0.0.0", "HostPort": "54329"}]},
            False,
            id="non-loopback-binding",
        ),
        pytest.param({"5432/tcp": None}, False, id="missing-binding"),
        pytest.param(
            {"5432/tcp": [{"HostIp": "127.0.0.1"}]},
            False,
            id="malformed-missing-host-port",
        ),
        pytest.param(
            {"5432/tcp": {"HostIp": "127.0.0.1", "HostPort": "54329"}},
            False,
            id="malformed-non-list-bindings",
        ),
    ],
)
def test_port_map_requires_exactly_one_approved_published_binding(ports, expected):
    assert safety._has_exact_approved_port_binding(ports) is expected


def _approved_container_metadata():
    return {
        "id": "a" * 64,
        "name": "/gymos-dev-postgres",
        "image": "postgres:16",
        "running": True,
        "health": "healthy",
        "command_ok": True,
        "ports": {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "54329"}]},
        "networks": {"bridge": {"IPAddress": "172.17.0.3"}},
        "mounts": [
            {
                "Type": "volume",
                "Name": "gymos-dev-pgdata",
                "Destination": "/var/lib/postgresql/data",
                "RW": True,
            }
        ],
        "volume": ["gymos-dev-pgdata", "local", "local"],
    }


def test_docker_metadata_validator_accepts_only_approved_local_target():
    addresses = safety._validate_test_container_metadata(
        _approved_container_metadata(),
        expected_container_id="a" * 64,
        pgdata="/var/lib/postgresql/data",
    )

    assert addresses == {"172.17.0.3"}


@pytest.mark.parametrize(
    "change",
    [
        lambda metadata: metadata.update(image="postgres:15"),
        lambda metadata: metadata.update(health="no-healthcheck"),
        lambda metadata: metadata["mounts"].append(
            {
                "Type": "bind",
                "Name": "",
                "Destination": "/var/lib/postgresql/data/extra",
                "RW": True,
            }
        ),
        lambda metadata: metadata["volume"].__setitem__(1, "other"),
        lambda metadata: metadata["ports"].update(
            {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}
        ),
    ],
)
def test_docker_metadata_validator_fails_closed_on_target_drift(change):
    metadata = _approved_container_metadata()
    change(metadata)

    with pytest.raises(RuntimeError):
        safety._validate_test_container_metadata(
            metadata,
            expected_container_id="a" * 64,
            pgdata="/var/lib/postgresql/data",
        )


@pytest.mark.parametrize(
    ("endpoint", "expected"),
    [
        ("npipe:////./pipe/docker_engine", True),
        ("npipe:////./pipe/dockerDesktopLinuxEngine", True),
        ("tcp://example.invalid:2376", False),
        ("unix:///var/run/docker.sock", False),
        (None, False),
    ],
)
def test_docker_endpoint_validator_allows_only_reviewed_local_named_pipes(
    endpoint, expected
):
    assert safety._is_approved_docker_endpoint(endpoint) is expected


class _FakeRoleHookConnection:
    def __init__(self, identity):
        self.engine = SimpleNamespace(_gymos_identity=identity)
        self.statements = []
        self.signed_contexts = []

    def exec_driver_sql(self, statement):
        self.statements.append(statement)

    def execute(self, statement, _params=None):
        self.statements.append(str(statement))
        return SimpleNamespace(one=lambda: (321, "8001"))


@pytest.mark.parametrize(
    ("identity", "session_info", "message"),
    [
        ("APP", {}, "established gym context"),
        ("PLATFORM", {}, "established platform context"),
    ],
)
def test_unscoped_session_fails_before_any_application_sql(
    identity, session_info, message
):
    session = SimpleNamespace(info=session_info)
    connection = _FakeRoleHookConnection(identity)

    with pytest.raises(RuntimeError, match=message):
        database.apply_database_role(session, None, connection)

    assert connection.statements == []


def test_after_begin_rejects_unrecognized_engine_before_any_sql():
    session = SimpleNamespace(info={})
    connection = _FakeRoleHookConnection("MIGRATION")

    with pytest.raises(RuntimeError, match="approved GymOS engine"):
        database.apply_database_role(session, None, connection)

    assert connection.statements == []


@pytest.mark.parametrize(
    ("identity", "session_info", "message"),
    [
        (
            "APP",
            {"platform_user_id": str(uuid4())},
            "Platform context requires the platform database engine",
        ),
        (
            "PLATFORM",
            {"gym_id": str(uuid4())},
            "Gym context requires the runtime database engine",
        ),
    ],
)
def test_runtime_and_platform_sessions_cannot_exchange_contexts(
    identity, session_info, message
):
    session = SimpleNamespace(info=session_info)
    connection = _FakeRoleHookConnection(identity)

    with pytest.raises(RuntimeError, match=message):
        database.apply_database_role(session, None, connection)

    assert connection.statements == []


@pytest.mark.parametrize(
    ("identity", "session_info", "role", "context_helper"),
    [
        (
            "APP",
            {"gym_id": "gym-a", "user_id": "user-a"},
            "gymos_app",
            "_apply_signed_tenant_context",
        ),
        (
            "PLATFORM",
            {
                "platform_auth": True,
                "platform_auth_identity_digest": "a" * 64,
            },
            "gymos_platform_admin",
            None,
        ),
        (
            "PLATFORM",
            {"platform_user_id": "platform-user"},
            "gymos_platform_admin",
            "_apply_signed_platform_context",
        ),
        (
            "PLATFORM",
            {
                "platform_registration": True,
                "registration_gym_id": "gym-new",
                "registration_user_id": "owner-new",
            },
            "gymos_platform_admin",
            "_apply_signed_platform_registration_context",
        ),
    ],
)
def test_after_begin_preserves_explicit_authentication_contexts(
    monkeypatch, identity, session_info, role, context_helper
):
    session = SimpleNamespace(info=session_info)
    connection = _FakeRoleHookConnection(identity)
    if context_helper:
        monkeypatch.setattr(
            database,
            context_helper,
            lambda _connection, context: connection.signed_contexts.append(
                (context_helper, context)
            ),
        )

    database.apply_database_role(session, None, connection)

    assert connection.statements == [f"SET LOCAL ROLE {role}"]
    if context_helper:
        assert connection.signed_contexts == [(context_helper, session_info)]
    else:
        assert connection.signed_contexts == []


@pytest.mark.parametrize(
    "digest",
    [None, "not-a-digest", "A" * 64],
    ids=["missing", "malformed", "non-canonical-hex"],
)
def test_platform_auth_context_requires_valid_lookup_digest_before_sql(digest):
    session_info = {"platform_auth": True}
    if digest is not None:
        session_info["platform_auth_identity_digest"] = digest
    session = SimpleNamespace(info=session_info)
    connection = _FakeRoleHookConnection("PLATFORM")

    with pytest.raises(RuntimeError, match="lookup identity"):
        database.apply_database_role(session, None, connection)

    assert connection.statements == []


class _FakeBoundSession:
    def __init__(self, identity, info, *, in_transaction=True):
        self._gymos_identity = identity
        self.info = dict(info)
        self.active = in_transaction
        self.connection_obj = _FakeRoleHookConnection(identity)

    def get_bind(self):
        return SimpleNamespace(_gymos_identity=self._gymos_identity)

    def in_transaction(self):
        return self.active

    def connection(self):
        if database._TRANSACTION_CONTEXT_KEY not in self.info:
            database.apply_database_role(self, None, self.connection_obj)
            self.active = True
        return self.connection_obj

    def commit(self):
        self.active = False
        database.release_transaction_context_binding(
            self, SimpleNamespace(parent=None)
        )


def _pin_fake_session(session):
    session.info[database._TRANSACTION_CONTEXT_KEY] = database._transaction_context(
        session._gymos_identity, session.info
    )


@pytest.mark.parametrize(
    ("identity", "initial", "change"),
    [
        (
            "APP",
            {"gym_id": "gym-a", "user_id": "user-a", "user_role": "owner"},
            lambda db: database.set_tenant_context(
                db, "gym-b", "user-a", user_role="owner"
            ),
        ),
        (
            "APP",
            {"gym_id": "gym-a", "user_id": "user-a", "user_role": "owner"},
            lambda db: database.set_tenant_context(
                db, "gym-a", "user-a", user_role="manager"
            ),
        ),
        (
            "APP",
            {"gym_id": "gym-a", "user_id": "user-a", "user_role": "owner"},
            lambda db: database.set_tenant_context(
                db, "gym-a", "user-b", user_role="owner"
            ),
        ),
        (
            "APP",
            {"gym_id": "gym-a", "user_id": "user-a", "user_role": "owner"},
            lambda db: database.set_platform_context(db, "platform-user"),
        ),
        (
            "PLATFORM",
            {"platform_user_id": "platform-user"},
            lambda db: database.set_tenant_context(
                db, "gym-a", "user-a", user_role="owner"
            ),
        ),
        (
            "PLATFORM",
            {"platform_user_id": "platform-user-a"},
            lambda db: database.set_platform_context(db, "platform-user-b"),
        ),
        (
            "PLATFORM",
            {
                "platform_registration": True,
                "registration_gym_id": "gym-a",
                "registration_user_id": "owner-a",
            },
            lambda db: database.set_platform_registration_context(
                db, gym_id="gym-b", user_id="owner-a"
            ),
        ),
    ],
)
def test_bound_transaction_rejects_context_switch_before_state_or_sql(
    identity, initial, change
):
    session = _FakeBoundSession(identity, initial)
    _pin_fake_session(session)
    original_info = dict(session.info)

    with pytest.raises(RuntimeError):
        change(session)

    assert session.info == original_info
    assert session.connection_obj.statements == []


def test_bound_transaction_rejects_creator_context_change_without_sql():
    session = _FakeBoundSession(
        "APP",
        {
            "gym_id": "gym-a",
            "user_id": "owner-a",
            "user_role": "owner",
            "creating_user_id": "",
        },
    )
    _pin_fake_session(session)
    original_info = dict(session.info)

    with pytest.raises(RuntimeError, match="immutable"):
        database.set_creating_user_context(session, "new-user")

    assert session.info == original_info
    assert session.connection_obj.statements == []


def test_creator_context_rejects_wrong_engine_before_metadata_or_sql_changes():
    session = _FakeBoundSession("PLATFORM", {"gym_id": "gym-a"})
    original_info = dict(session.info)

    with pytest.raises(RuntimeError, match="APP database context"):
        database.set_creating_user_context(session, "new-user")

    assert session.info == original_info
    assert session.connection_obj.statements == []


def test_transaction_binding_is_released_only_after_outer_transaction_end(
    monkeypatch,
):
    session = _FakeBoundSession(
        "APP",
        {"gym_id": "gym-a", "user_id": "user-a", "user_role": "owner"},
        in_transaction=False,
    )
    _pin_fake_session(session)
    database.release_transaction_context_binding(
        session, SimpleNamespace(parent=object())
    )
    assert database._TRANSACTION_CONTEXT_KEY in session.info

    database.release_transaction_context_binding(
        session, SimpleNamespace(parent=None)
    )
    assert database._TRANSACTION_CONTEXT_KEY not in session.info
    assert session.info["gym_id"] == "gym-a"

    database.set_tenant_context(
        session, "gym-b", "user-b", user_role="manager"
    )
    assert session.info["gym_id"] == "gym-b"
    assert session.connection_obj.statements == []

    monkeypatch.setattr(
        database,
        "_apply_signed_tenant_context",
        lambda connection, context: connection.signed_contexts.append(dict(context)),
    )
    database.apply_database_role(session, None, session.connection_obj)
    assert session.connection_obj.statements == ["SET LOCAL ROLE gymos_app"]
    assert session.info[database._TRANSACTION_CONTEXT_KEY] == (
        "APP",
        "gym",
        "gym-b",
        "user-b",
        "manager",
        "",
    )


def test_context_cleanup_refuses_active_transaction_and_clears_after_end():
    session = _FakeBoundSession(
        "APP",
        {"gym_id": "gym-a", "user_id": "user-a", "user_role": "owner"},
    )
    _pin_fake_session(session)
    original_info = dict(session.info)

    with pytest.raises(RuntimeError, match="transaction is active"):
        database.clear_tenant_context(session)
    assert session.info == original_info

    database.release_transaction_context_binding(
        session, SimpleNamespace(parent=None)
    )
    session.active = False
    database.clear_tenant_context(session)
    assert not any(key in session.info for key in database._CONTEXT_KEYS)


def test_platform_auth_accepts_same_canonical_lookup_identity_in_bound_transaction():
    digest = database.auth_lookup_identity_digest("owner@example.invalid")
    session = _FakeBoundSession(
        "PLATFORM",
        {
            "platform_auth": True,
            "platform_auth_identity_digest": digest,
        },
    )
    _pin_fake_session(session)
    original_info = dict(session.info)

    transaction_identity = database.set_platform_auth_context(
        session, " OWNER@example.invalid "
    )
    database.assert_platform_auth_lookup_identity(session, "owner@example.invalid")

    assert transaction_identity == (321, "8001")
    assert session.info == original_info
    assert session.info["platform_auth_identity_digest"] == digest
    assert "owner@example.invalid" not in session.info.values()
    assert session.connection_obj.statements == [
        "SELECT pg_backend_pid(), pg_current_xact_id()::text"
    ]


def test_platform_auth_rejects_different_lookup_identity_before_metadata_or_sql():
    digest = database.auth_lookup_identity_digest("owner-a@example.invalid")
    session = _FakeBoundSession(
        "PLATFORM",
        {
            "platform_auth": True,
            "platform_auth_identity_digest": digest,
        },
    )
    _pin_fake_session(session)
    original_info = dict(session.info)

    with pytest.raises(RuntimeError, match="immutable"):
        database.set_platform_auth_context(session, "owner-b@example.invalid")
    with pytest.raises(RuntimeError, match="identity"):
        database.assert_platform_auth_lookup_identity(
            session, "owner-b@example.invalid"
        )

    assert session.info == original_info
    assert session.connection_obj.statements == []


@pytest.mark.parametrize("lookup_identity", [None, "", "  \t  ", 123])
def test_platform_auth_rejects_missing_or_invalid_lookup_identity_without_changes(
    lookup_identity,
):
    session = _FakeBoundSession("PLATFORM", {}, in_transaction=False)
    original_info = dict(session.info)

    with pytest.raises(ValueError, match="non-empty string"):
        database.set_platform_auth_context(session, lookup_identity)

    assert session.info == original_info
    assert session.connection_obj.statements == []


def test_platform_auth_accepts_new_lookup_identity_after_commit_and_binding_release():
    previous_digest = database.auth_lookup_identity_digest("owner-a@example.invalid")
    session = _FakeBoundSession(
        "PLATFORM",
        {
            "platform_auth": True,
            "platform_auth_identity_digest": previous_digest,
        },
    )
    _pin_fake_session(session)
    session.commit()

    transaction_identity = database.set_platform_auth_context(
        session, "owner-b@example.invalid"
    )
    next_digest = database.auth_lookup_identity_digest("owner-b@example.invalid")

    assert transaction_identity == (321, "8001")
    assert session.info["platform_auth_identity_digest"] == next_digest
    assert session.info[database._TRANSACTION_CONTEXT_KEY] == (
        "PLATFORM",
        "auth",
        next_digest,
    )
    assert session.connection_obj.statements == [
        "SET LOCAL ROLE gymos_platform_admin",
        "SELECT pg_backend_pid(), pg_current_xact_id()::text",
    ]


class _FakeGymSession:
    def __init__(self, user, gym_user, gym):
        self.info = {}
        self._gymos_identity = "APP"
        self.engine = SimpleNamespace(_gymos_identity="APP")
        self.user = user
        self.gym_user = gym_user
        self.gym = gym
        self.operations = []
        self.signed_contexts = []
        self._transaction_bound = False

    def get_bind(self):
        return SimpleNamespace(_gymos_identity=self._gymos_identity)

    def _begin_if_needed(self):
        if not self._transaction_bound:
            database.apply_database_role(self, None, self)
            self._transaction_bound = True

    def execute(self, statement, _params=None):
        self.operations.append(str(statement))
        if "pg_backend_pid()" in str(statement):
            return SimpleNamespace(one=lambda: (321, "8001"))

    def in_transaction(self):
        return True

    def connection(self):
        return self

    def exec_driver_sql(self, statement):
        self.operations.append(statement)

    def scalar(self, statement):
        self._begin_if_needed()
        self.operations.append(f"USER SELECT {statement}")
        return self.user

    def query(self, _model):
        session = self

        class Query:
            def filter(self, *_args):
                return self

            def first(self):
                session._begin_if_needed()
                session.operations.append("GYM_USER SELECT")
                return session.gym_user

        return Query()

    def get(self, _model, _key):
        self._begin_if_needed()
        self.operations.append("GYM SELECT")
        return self.gym

    def commit(self):
        self.operations.append("COMMIT")
        database.release_transaction_context_binding(
            self, SimpleNamespace(parent=None)
        )
        self._transaction_bound = False


def test_gym_token_sets_app_role_before_any_identity_select(monkeypatch):
    user_id, gym_id = uuid4(), uuid4()
    user = SimpleNamespace(
        id=user_id,
        full_name="Test User",
        email="person@example.invalid",
        is_active=True,
        is_super_admin=False,
        created_at=datetime.now(timezone.utc),
    )
    gym_user = SimpleNamespace(
        user_id=user_id, gym_id=gym_id, role="owner", is_active=True
    )
    gym = SimpleNamespace(id=gym_id, is_active=True)
    db = _FakeGymSession(user, gym_user, gym)
    context_staging_events = []
    set_context = database.set_tenant_context

    def record_context_staging(db_arg, *args, **kwargs):
        context_staging_events.append(
            (kwargs.get("user_role"), tuple(db_arg.operations))
        )
        return set_context(db_arg, *args, **kwargs)

    monkeypatch.setattr(dependencies, "set_tenant_context", record_context_staging)
    monkeypatch.setattr(
        database,
        "_apply_signed_tenant_context",
        lambda connection, context: connection.signed_contexts.append(dict(context)),
    )
    monkeypatch.setattr(
        dependencies.jwt,
        "decode",
        lambda *_args, **_kwargs: {
            "sub": str(user_id), "gym_id": str(gym_id), "auth_scope": "gym"
        },
    )

    result = dependencies.get_current_user(token="signed-gym-token", db=db)

    assert result["auth_scope"] == "gym"
    assert db.operations[0] == "SET LOCAL ROLE gymos_app"
    user_select = next(item for item in db.operations if item.startswith("USER SELECT"))
    assert db.operations.index("SET LOCAL ROLE gymos_app") < db.operations.index(user_select)
    assert db.operations.index("GYM SELECT") < db.operations.index("COMMIT")
    assert len(context_staging_events) == 2
    assert context_staging_events[0] == (None, ())
    assert context_staging_events[1][0] == "owner"
    assert context_staging_events[1][1][-1] == "COMMIT"
    assert result["role"] == "owner"
    assert db.info["user_role"] == "owner"
    assert database._TRANSACTION_CONTEXT_KEY not in db.info
    assert "hashed_password" not in user_select


def test_tenant_context_signature_binds_every_claim_and_domain():
    gym_a, gym_b = uuid4(), uuid4()
    user_a, user_b = uuid4(), uuid4()
    creator = uuid4()
    nonce = "n" * 24
    nonce_a, signature_a = sign_tenant_context(
        gym_a, user_a, "owner", creator, 111, "7001", nonce=nonce
    )
    nonce_b, signature_b = sign_tenant_context(
        gym_b, user_a, "owner", creator, 111, "7001", nonce=nonce
    )
    assert nonce_a == nonce_b == nonce
    assert signature_a != signature_b
    assert signature_a != sign_tenant_context(
        gym_a, user_b, "owner", creator, 111, "7001", nonce=nonce
    )[1]
    assert signature_a != sign_tenant_context(
        gym_a, user_a, "manager", creator, 111, "7001", nonce=nonce
    )[1]
    assert signature_a != sign_tenant_context(
        gym_a, user_a, "owner", None, 111, "7001", nonce=nonce
    )[1]

    auth_nonce, auth_signature = sign_auth_lookup(
        " OWNER@example.invalid ",
        backend_pid=111,
        transaction_id="7001",
        nonce=nonce,
    )
    assert auth_nonce == nonce
    assert auth_signature == sign_auth_lookup(
        "owner@example.invalid",
        backend_pid=111,
        transaction_id="7001",
        nonce=nonce,
    )[1]
    assert auth_signature != sign_auth_lookup(
        "other@example.invalid",
        backend_pid=111,
        transaction_id="7001",
        nonce=nonce,
    )[1]
    assert database.auth_lookup_identity_digest(
        " OWNER@example.invalid "
    ) == database.auth_lookup_identity_digest("owner@example.invalid")
    assert database.auth_lookup_identity_digest(
        "owner@example.invalid"
    ) != database.auth_lookup_identity_digest("other@example.invalid")


def test_platform_context_signature_binds_user_and_transaction():
    user_a, user_b = uuid4(), uuid4()
    nonce = "n" * 24
    nonce_a, signature_a = sign_platform_context(
        user_a, 111, "7001", nonce=nonce
    )

    assert nonce_a == nonce
    assert signature_a != sign_platform_context(
        user_b, 111, "7001", nonce=nonce
    )[1]
    assert signature_a != sign_platform_context(
        user_a, 112, "7001", nonce=nonce
    )[1]
    assert signature_a != sign_platform_context(
        user_a, 111, "7002", nonce=nonce
    )[1]


def test_platform_registration_signature_binds_gym_user_and_transaction():
    gym_a, gym_b = uuid4(), uuid4()
    user_a, user_b = uuid4(), uuid4()
    nonce = "n" * 24
    _, signature = sign_platform_registration(
        gym_a, user_a, 111, "7001", nonce=nonce
    )

    assert signature != sign_platform_registration(
        gym_b, user_a, 111, "7001", nonce=nonce
    )[1]
    assert signature != sign_platform_registration(
        gym_a, user_b, 111, "7001", nonce=nonce
    )[1]
    assert signature != sign_platform_registration(
        gym_a, user_a, 112, "7001", nonce=nonce
    )[1]
    assert signature != sign_platform_registration(
        gym_a, user_a, 111, "7002", nonce=nonce
    )[1]


def test_runtime_session_refuses_platform_context_before_any_sql():
    db = _FakeGymSession(None, None, None)

    with pytest.raises(RuntimeError, match="PLATFORM database context"):
        database.set_platform_context(db, uuid4())

    assert db.operations == []
    assert db.info == {}


def test_platform_role_hook_rejects_runtime_engine_before_set_role():
    session = SimpleNamespace(info={"platform_user_id": str(uuid4())})
    connection = SimpleNamespace(
        engine=SimpleNamespace(_gymos_identity="APP"),
        statements=[],
    )
    connection.exec_driver_sql = lambda statement: connection.statements.append(statement)

    def execute(statement, _params=None):
        connection.statements.append(str(statement))

    connection.execute = execute
    with pytest.raises(RuntimeError, match="Platform context requires"):
        database.apply_database_role(session, None, connection)

    assert connection.statements == []


def test_platform_token_is_rejected_before_using_runtime_database(monkeypatch):
    db = _FakeGymSession(None, None, None)
    monkeypatch.setattr(
        dependencies.jwt,
        "decode",
        lambda *_args, **_kwargs: {
            "sub": str(uuid4()), "auth_scope": "platform"
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        dependencies.get_current_user(token="signed-platform-token", db=db)

    assert getattr(exc_info.value, "status_code", None) == 403
    assert db.operations == []


def test_gym_token_is_rejected_before_platform_database_query(monkeypatch):
    db = _FakeGymSession(None, None, None)
    monkeypatch.setattr(
        dependencies.jwt,
        "decode",
        lambda *_args, **_kwargs: {
            "sub": str(uuid4()), "gym_id": str(uuid4()), "auth_scope": "gym"
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        dependencies.get_platform_current_user(
            token="signed-gym-token", db=db
        )

    assert getattr(exc_info.value, "status_code", None) == 403
    assert db.operations == []
