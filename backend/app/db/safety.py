"""Fail-closed database checks used by GymOS automated tests."""

from __future__ import annotations

import ast
import ipaddress
import json
import os
import posixpath
import re
import secrets
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any


EXPECTED_TEST_DB_HOST = "127.0.0.1"
EXPECTED_TEST_DB_PORT = "54329"
TEST_PROFILE_TARGET_ENV = {
    "tenant": {
        "host": "TEST_TENANT_DB_HOST",
        "port": "TEST_TENANT_DB_PORT",
        "database": "TEST_TENANT_DB_NAME",
    },
    "migrations": {
        "host": "TEST_MIGRATION_DB_HOST",
        "port": "TEST_MIGRATION_DB_PORT",
        "database": "TEST_MIGRATION_DB_NAME",
    },
}
TEST_PROFILE_IDENTITIES = {
    "tenant": ("APP", "PLATFORM"),
    "migrations": ("MIGRATION",),
}
TEST_IDENTITY_PROFILE = {
    identity: profile
    for profile, identities in TEST_PROFILE_IDENTITIES.items()
    for identity in identities
}
TEST_MIGRATION_USER_ENV = "TEST_MIGRATION_DB_USER"
TEST_MIGRATION_PASSWORD_ENV = "TEST_MIGRATION_DB_PASSWORD"
TEST_CONTAINER_ID_ENV = "TEST_DB_CONTAINER_ID"
TEST_RUNTIME_USER_ENV = "TEST_RUNTIME_DB_USER"
TEST_RUNTIME_PASSWORD_ENV = "TEST_RUNTIME_DB_PASSWORD"
TEST_PLATFORM_USER_ENV = "TEST_PLATFORM_DB_USER"
TEST_PLATFORM_PASSWORD_ENV = "TEST_PLATFORM_DB_PASSWORD"
TEST_CONTEXT_SIGNING_KEY_ENV = "TEST_DATABASE_CONTEXT_SIGNING_KEY"
EXPECTED_CONTAINER = "gymos-dev-postgres"
EXPECTED_CONTAINER_IMAGE = "postgres:16"
EXPECTED_CONTAINER_PORT = "5432/tcp"
EXPECTED_HOST_BINDING = {"HostIp": "127.0.0.1", "HostPort": "54329"}
EXPECTED_POSTGRES_PORT = 5432
EXPECTED_VOLUME = "gymos-dev-pgdata"
APPROVED_DOCKER_ENDPOINTS = {
    "npipe:////./pipe/docker_engine",
    "npipe:////./pipe/dockerDesktopLinuxEngine",
}
DOCKER_OVERRIDE_NAMES = (
    "DOCKER_HOST",
    "DOCKER_CONTEXT",
    "DOCKER_TLS_VERIFY",
    "DOCKER_CERT_PATH",
    "DOCKER_CONFIG",
)
DATABASE_IDENTITY_SQL = (
    "SELECT current_database(), current_user, inet_server_addr(), "
    "inet_server_port(), version();"
)

_configured = False
_database_test_authorized = False
_database_test_profile: str | None = None
_container_ip_addresses: set[str] | None = None
_test_signing_key: str | None = None
_test_database_context_signing_key: str | None = None
_unit_test_signing_values: tuple[str, str] | None = None

# No database-test profile is currently approved and provisioned. A profile
# must be added only with an exact, separately reviewed target definition.
PROVISIONED_DATABASE_TEST_PROFILES: frozenset[str] = frozenset()
# Target names are deliberately absent until separately reviewed. Host and
# port remain pinned to the historical loopback Docker contract above; those
# constants are not evidence that the container or target is currently live.
APPROVED_TEST_DATABASE_TARGETS: Mapping[str, Mapping[str, str]] = MappingProxyType(
    {}
)


def is_pytest_process() -> bool:
    return "pytest" in sys.modules


def is_test_mode() -> bool:
    return _configured or is_pytest_process()


def is_database_test_authorized(profile: str | None = None) -> bool:
    if not _database_test_authorized:
        return False
    return profile is None or profile == _database_test_profile


def assert_database_test_connection_allowed() -> None:
    """Block every SQLAlchemy DBAPI connect in pytest unless opted in."""
    if is_pytest_process() and not is_database_test_authorized():
        _fail(
            "database connections are disabled in pytest without an approved "
            "--run-db-tests profile"
        )


def validate_test_sqlalchemy_connect_target(dialect, cargs, cparams) -> None:
    """Allow pytest SQLAlchemy connects only to an explicitly configured test identity.

    This is the global Engine.do_connect boundary. Exact argument matching is
    intentional: unreviewed driver options could redirect libpq to another
    host or database. A new driver option requires review before profiles are
    provisioned.
    """
    assert_database_test_connection_allowed()
    expected_parameter_names = {"host", "port", "dbname", "user", "password"}
    if (
        getattr(dialect, "name", None) != "postgresql"
        or cargs
        or not isinstance(cparams, dict)
        or set(cparams) != expected_parameter_names
    ):
        _fail("SQLAlchemy test connection arguments do not match the approved target shape")

    profile = _database_test_profile
    identities = TEST_PROFILE_IDENTITIES.get(profile)
    if identities is None:
        _fail("unknown database-test profile selected for a connection")

    for identity in identities:
        expected = get_test_database_settings(identity)
        if (
            cparams.get("host") == expected["host"]
            and str(cparams.get("port")) == expected["port"]
            and cparams.get("dbname") == expected["database"]
            and cparams.get("user") == expected["username"]
            and cparams.get("password") == expected["password"]
        ):
            return

    _fail("SQLAlchemy test connection target is not an approved local identity")


def authorize_database_test_profile(profile: str) -> None:
    """Authorize only a source-configured disposable database profile."""
    global _database_test_authorized, _database_test_profile
    if not is_pytest_process():
        _fail("database-test profiles can be authorized only by pytest")
    if (
        (_configured or _database_test_authorized)
        and profile != _database_test_profile
    ):
        _fail("a pytest process cannot switch database profiles after authorization")
    if profile not in PROVISIONED_DATABASE_TEST_PROFILES:
        _fail(
            f"database-test profile '{profile}' is not provisioned; "
            "no database or Docker checks were performed"
        )
    _database_test_authorized = True
    _database_test_profile = profile
    try:
        configure_test_environment()
    except Exception:
        _database_test_authorized = False
        _database_test_profile = None
        raise


def require_database_test_profile(profile: str) -> None:
    if not is_database_test_authorized(profile):
        _fail(f"fixture requires the explicitly authorized '{profile}' database profile")


def get_in_memory_test_signing_values() -> tuple[str, str]:
    """Return process-local auth keys for unit-test imports without dotenv/DB setup."""
    global _unit_test_signing_values
    if not is_pytest_process():
        _fail("in-memory test signing values are available only in pytest")
    if _unit_test_signing_values is None:
        _unit_test_signing_values = (secrets.token_urlsafe(48), secrets.token_urlsafe(48))
    return _unit_test_signing_values


def _fail(message: str) -> None:
    raise RuntimeError(f"GymOS test database safety check failed: {message}") from None


def configure_test_environment() -> bool:
    """Require explicit test settings without exporting them to child processes."""
    global _configured, _test_signing_key, _test_database_context_signing_key

    if _configured:
        return True
    if not is_pytest_process() or not is_database_test_authorized():
        _fail("database-test configuration requires an approved pytest profile")

    profile = _database_test_profile
    if profile not in TEST_PROFILE_TARGET_ENV:
        _fail("unknown database-test profile selected")

    target_variables = tuple(
        variable
        for target_env in TEST_PROFILE_TARGET_ENV.values()
        for variable in target_env.values()
    )
    profile_credentials = (
        (
            TEST_MIGRATION_USER_ENV,
            TEST_MIGRATION_PASSWORD_ENV,
        )
        if profile == "migrations"
        else (
            TEST_RUNTIME_USER_ENV,
            TEST_RUNTIME_PASSWORD_ENV,
            TEST_PLATFORM_USER_ENV,
            TEST_PLATFORM_PASSWORD_ENV,
        )
    )
    required = (
        *target_variables,
        TEST_CONTAINER_ID_ENV,
        TEST_CONTEXT_SIGNING_KEY_ENV,
        *profile_credentials,
    )
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        _fail(
            "explicit profile-specific TEST_* variables are required; missing: "
            + ", ".join(missing)
        )
    if len(os.environ[TEST_CONTEXT_SIGNING_KEY_ENV].encode("utf-8")) < 32:
        _fail("TEST_DATABASE_CONTEXT_SIGNING_KEY must contain at least 32 bytes")

    targets = _configured_test_profile_targets()

    if not re.fullmatch(r"[0-9a-fA-F]{64}", os.environ[TEST_CONTAINER_ID_ENV]):
        _fail("TEST_DB_CONTAINER_ID must be the full pinned Docker container ID")

    expected_users = {
        "APP": (TEST_RUNTIME_USER_ENV, "gymos_runtime"),
        "PLATFORM": (TEST_PLATFORM_USER_ENV, "gymos_platform_runtime"),
        "MIGRATION": (TEST_MIGRATION_USER_ENV, "gymos_migrator"),
    }
    for identity, (user_env, required_user) in expected_users.items():
        if (
            identity in TEST_PROFILE_IDENTITIES[profile]
            and os.environ.get(user_env) != required_user
        ):
            _fail("test database users must match the dedicated local database roles")

        # Any ordinary application selector that is present must agree with
        # its own profile target. It is never used as a fallback in pytest.
        target = targets[TEST_IDENTITY_PROFILE[identity]]
        for suffix, key in (
            ("HOST", "host"),
            ("PORT", "port"),
            ("NAME", "database"),
        ):
            variable = f"{identity}_DB_{suffix}"
            current = os.environ.get(variable)
            if current is not None and current != target[key]:
                _fail(f"existing {variable} conflicts with its explicit test profile")

        if identity in TEST_PROFILE_IDENTITIES[profile]:
            user_value = os.environ.get(f"{identity}_DB_USER")
            password_value = os.environ.get(f"{identity}_DB_PASSWORD")
            if user_value is not None and user_value != os.environ[user_env]:
                _fail(
                    f"existing {identity}_DB_USER conflicts with its explicit test identity"
                )
            password_env = {
                "APP": TEST_RUNTIME_PASSWORD_ENV,
                "PLATFORM": TEST_PLATFORM_PASSWORD_ENV,
                "MIGRATION": TEST_MIGRATION_PASSWORD_ENV,
            }[identity]
            if password_value is not None and password_value != os.environ[password_env]:
                _fail(
                    f"existing {identity}_DB_PASSWORD conflicts with its explicit test identity"
                )

    for alternate_url in ("DATABASE_URL", "SQLALCHEMY_DATABASE_URL"):
        if os.environ.get(alternate_url):
            _fail(f"remove unsupported {alternate_url} during test execution")

    for alternate_url in (
        "SQLALCHEMY_DATABASE_URI",
        "SUPABASE_DB_URL",
        "POSTGRES_URL",
        "POSTGRESQL_URL",
        "DB_URL",
        "DATABASE_URI",
    ):
        if os.environ.get(alternate_url):
            _fail(f"remove unsupported {alternate_url} during test execution")

    libpq_environment = (
        "PGHOST",
        "PGHOSTADDR",
        "PGPORT",
        "PGDATABASE",
        "PGUSER",
        "PGPASSWORD",
        "PGPASSFILE",
        "PGSERVICE",
        "PGSERVICEFILE",
        "PGOPTIONS",
    )
    if any(os.environ.get(name) for name in libpq_environment):
        _fail("remove libpq connection overrides during test execution")

    _validate_test_connection_sources()
    inspect_test_container()
    _test_signing_key = secrets.token_urlsafe(48)
    _test_database_context_signing_key = os.environ[TEST_CONTEXT_SIGNING_KEY_ENV]
    _configured = True
    return True


def validate_test_profile_targets(
    targets: Any, approved_targets: Any
) -> None:
    """Require two distinct, exact source-approved profile targets.

    Values are checked internally and are never included in failure messages.
    The target map is intentionally empty until both databases are reviewed.
    """
    profiles = frozenset(TEST_PROFILE_TARGET_ENV)
    if not isinstance(targets, Mapping) or frozenset(targets) != profiles:
        _fail("both explicit migration and tenant database targets are required")
    if not isinstance(approved_targets, Mapping) or frozenset(approved_targets) != profiles:
        _fail("migration and tenant database targets have not both been source-approved")

    normalized: dict[str, dict[str, str]] = {}

    for profile in profiles:
        target = targets.get(profile)
        approved = approved_targets.get(profile)

        if (
            not isinstance(target, Mapping)
            or set(target) != {"host", "port", "database"}
            or not all(
                isinstance(target.get(key), str) and target.get(key)
                for key in target
            )
        ):
            _fail("a profile database target is missing or malformed")

        if (
            not isinstance(approved, Mapping)
            or set(approved) != {"host", "port", "database"}
            or not all(
                isinstance(approved.get(key), str) and approved.get(key)
                for key in approved
            )
        ):
            _fail("a profile database target has no exact source-approved pin")

        normalized[profile] = dict(target)

        if (
            target["host"] != EXPECTED_TEST_DB_HOST
            or target["port"] != EXPECTED_TEST_DB_PORT
        ):
            _fail("test profiles must use the pinned local Docker endpoint")

        if dict(target) != dict(approved):
            _fail("a profile database target differs from its source-approved pin")

    if (
        normalized["tenant"]["database"]
        == normalized["migrations"]["database"]
    ):
        _fail("tenant and migration profiles must use different databases")

def _configured_test_profile_targets() -> dict[str, dict[str, str]]:
    targets: dict[str, dict[str, str]] = {}
    for profile, variable_names in TEST_PROFILE_TARGET_ENV.items():
        values = {key: os.environ.get(name) for key, name in variable_names.items()}
        if any(not isinstance(value, str) or not value for value in values.values()):
            _fail("profile-specific database target variables must be explicit")
        targets[profile] = values  # type: ignore[assignment]
    validate_test_profile_targets(targets, APPROVED_TEST_DATABASE_TARGETS)
    return targets


def get_test_database_settings(identity: str = "MIGRATION") -> dict[str, str]:
    if not _configured or not is_database_test_authorized():
        _fail("test database settings were requested without an approved profile")
    normalized = identity.upper()
    required_profile = TEST_IDENTITY_PROFILE.get(normalized)
    if required_profile is None:
        _fail("unknown database identity requested during tests")
    if required_profile != _database_test_profile:
        _fail("database identity is not permitted by the selected test profile")
    targets = _configured_test_profile_targets()
    role_envs = {
        "APP": (TEST_RUNTIME_USER_ENV, TEST_RUNTIME_PASSWORD_ENV),
        "PLATFORM": (TEST_PLATFORM_USER_ENV, TEST_PLATFORM_PASSWORD_ENV),
        "MIGRATION": (TEST_MIGRATION_USER_ENV, TEST_MIGRATION_PASSWORD_ENV),
    }
    user_env, password_env = role_envs[normalized]
    if not os.environ.get(user_env) or not os.environ.get(password_env):
        _fail("explicit credentials for the selected test identity are required")
    expected_user = {
        "APP": "gymos_runtime",
        "PLATFORM": "gymos_platform_runtime",
        "MIGRATION": "gymos_migrator",
    }[normalized]
    if os.environ[user_env] != expected_user:
        _fail("test database user does not match the pinned identity")
    return {
        **targets[required_profile],
        "username": os.environ[user_env],
        "password": os.environ[password_env],
    }


def get_test_signing_key() -> str:
    if not _configured or not is_database_test_authorized() or _test_signing_key is None:
        _fail("test signing key was requested before test configuration")
    return _test_signing_key


def get_test_database_context_signing_key() -> str:
    if (
        not _configured
        or not is_database_test_authorized()
        or _test_database_context_signing_key is None
    ):
        _fail("test database context signing key was requested before test configuration")
    return _test_database_context_signing_key


def _validate_test_connection_sources() -> None:
    """Statically reject independent DB clients/engines and process launchers in tests.

    This AST check is intentionally conservative, but it cannot prove the absence
    of arbitrary dynamically constructed imports or indirect Python execution.
    """
    backend_dir = Path(__file__).resolve().parents[2]
    excluded_directories = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
    }
    test_files: set[Path] = set()
    for root, directories, filenames in os.walk(backend_dir, followlinks=False):
        directories[:] = sorted(
            name for name in directories if name not in excluded_directories
        )
        for filename in filenames:
            if (
                filename == "conftest.py"
                or (filename.startswith("test_") and filename.endswith(".py"))
                or filename.endswith("_test.py")
            ):
                test_files.add(Path(root) / filename)

    forbidden_drivers = {
        "psycopg",
        "psycopg2",
        "psycopg_pool",
        "asyncpg",
        "pg8000",
        "supabase",
        "docker",
        "subprocess",
    }
    engine_factories = {
        "create_engine",
        "create_async_engine",
        "engine_from_config",
    }
    process_functions = {
        "system",
        "popen",
        "Popen",
        "run",
        "call",
        "check_call",
        "check_output",
    }

    for path in sorted(test_files):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except Exception:
            _fail("a backend test module could not be statically inspected")

        module_aliases: dict[str, str] = {}
        callable_aliases: dict[str, tuple[str, str]] = {}
        literal_strings: dict[str, str] = {}
        dynamic_import_names = {"__import__"}
        dynamic_getattr_names = {"getattr"}

        # First collect import bindings. This is deliberately conservative:
        # aliases are treated as module-wide names, not flow-sensitive symbols.
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_module = alias.name.split(".", 1)[0]
                    if root_module in forbidden_drivers:
                        _fail(
                            "test modules may not import database or process-control clients"
                        )
                    local_name = alias.asname or alias.name.split(".", 1)[0]
                    module_aliases[local_name] = alias.name
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                root_module = module.split(".", 1)[0]
                if root_module in forbidden_drivers:
                    _fail(
                        "test modules may not import database or process-control clients"
                    )
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    local_name = alias.asname or alias.name
                    if (
                        root_module == "sqlalchemy"
                        and alias.name in engine_factories
                    ):
                        _fail(
                            "test modules must use the guarded application database engine"
                        )
                    if root_module in {"os", "subprocess"} and alias.name in process_functions:
                        callable_aliases[local_name] = (root_module, alias.name)
                    elif root_module == "importlib" and alias.name == "import_module":
                        callable_aliases[local_name] = (root_module, alias.name)
                    elif root_module == "builtins" and alias.name == "__import__":
                        dynamic_import_names.add(local_name)
                    elif root_module == "builtins" and alias.name == "getattr":
                        dynamic_getattr_names.add(local_name)

        # Track simple aliases such as factory = sa.create_engine,
        # factory2 = factory, and constant module names used by dynamic imports.
        for _ in range(3):
            changed = False
            for node in ast.walk(tree):
                if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                    continue
                value = node.value
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if not isinstance(target, ast.Name):
                        continue
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        if literal_strings.get(target.id) != value.value:
                            literal_strings[target.id] = value.value
                            changed = True
                    elif isinstance(value, ast.Name):
                        if value.id in callable_aliases:
                            if callable_aliases.get(target.id) != callable_aliases[value.id]:
                                callable_aliases[target.id] = callable_aliases[value.id]
                                changed = True
                        if value.id in module_aliases:
                            if module_aliases.get(target.id) != module_aliases[value.id]:
                                module_aliases[target.id] = module_aliases[value.id]
                                changed = True
                    elif isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name):
                        owner_module = module_aliases.get(value.value.id, "")
                        root_module = owner_module.split(".", 1)[0]
                        if root_module == "sqlalchemy" and value.attr in engine_factories:
                            marker = ("sqlalchemy", value.attr)
                            if callable_aliases.get(target.id) != marker:
                                callable_aliases[target.id] = marker
                                changed = True
                        elif root_module in {"os", "subprocess"} and value.attr in process_functions:
                            marker = (root_module, value.attr)
                            if callable_aliases.get(target.id) != marker:
                                callable_aliases[target.id] = marker
                                changed = True
            if not changed:
                break

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            function = node.func
            function_name = (
                function.id
                if isinstance(function, ast.Name)
                else function.attr
                if isinstance(function, ast.Attribute)
                else ""
            )

            if isinstance(function, ast.Name):
                if function.id in callable_aliases:
                    source_module, source_name = callable_aliases[function.id]
                    if source_module == "sqlalchemy" and source_name in engine_factories:
                        _fail(
                            "test modules must use the guarded application database engine"
                        )
                    if source_module in {"os", "subprocess"} and source_name in process_functions:
                        _fail("test modules may not launch external processes")

            if isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name):
                owner_name = function.value.id
                owner_module = module_aliases.get(owner_name, "")
                root_module = owner_module.split(".", 1)[0]
                if root_module == "sqlalchemy" and function.attr in engine_factories:
                    _fail(
                        "test modules must use the guarded application database engine"
                    )
                if root_module in {"os", "subprocess"} and function.attr in process_functions:
                    _fail("test modules may not launch external processes")
                if root_module == "builtins" and function.attr == "__import__" and node.args:
                    module_arg = node.args[0]
                    if isinstance(module_arg, ast.Constant) and isinstance(module_arg.value, str):
                        if module_arg.value.split(".", 1)[0] in forbidden_drivers:
                            _fail(
                                "test modules may not import database drivers dynamically"
                            )
                if root_module == "importlib" and function.attr == "import_module" and node.args:
                    module_arg = node.args[0]
                    imported_name = (
                        module_arg.value
                        if isinstance(module_arg, ast.Constant) and isinstance(module_arg.value, str)
                        else literal_strings.get(module_arg.id)
                        if isinstance(module_arg, ast.Name)
                        else None
                    )
                    if imported_name and imported_name.split(".", 1)[0] in forbidden_drivers:
                        _fail(
                            "test modules may not import database drivers dynamically"
                        )

            if isinstance(function, ast.Name):
                if function.id in dynamic_import_names and node.args:
                    module_arg = node.args[0]
                    imported_name = (
                        module_arg.value
                        if isinstance(module_arg, ast.Constant) and isinstance(module_arg.value, str)
                        else literal_strings.get(module_arg.id)
                        if isinstance(module_arg, ast.Name)
                        else None
                    )
                    if imported_name and imported_name.split(".", 1)[0] in forbidden_drivers:
                        _fail(
                            "test modules may not import database drivers dynamically"
                        )
                if (
                    function.id in callable_aliases
                    and callable_aliases[function.id] == ("importlib", "import_module")
                    and node.args
                ):
                    module_arg = node.args[0]
                    imported_name = (
                        module_arg.value
                        if isinstance(module_arg, ast.Constant) and isinstance(module_arg.value, str)
                        else literal_strings.get(module_arg.id)
                        if isinstance(module_arg, ast.Name)
                        else None
                    )
                    if imported_name and imported_name.split(".", 1)[0] in forbidden_drivers:
                        _fail(
                            "test modules may not import database drivers dynamically"
                        )

            # Resolve literal getattr(sa, "create_engine")() and simple aliases.
            if (
                isinstance(function, ast.Name)
                and function.id in dynamic_getattr_names
                and len(node.args) >= 2
            ):
                target, attribute = node.args[0], node.args[1]
                if isinstance(target, ast.Name) and isinstance(attribute, ast.Constant):
                    owner_module = module_aliases.get(target.id, "")
                    root_module = owner_module.split(".", 1)[0]
                    if root_module == "sqlalchemy" and attribute.value in engine_factories:
                        _fail(
                            "test modules must use the guarded application database engine"
                        )
                    if root_module in {"os", "subprocess"} and attribute.value in process_functions:
                        _fail("test modules may not launch external processes")

            # Also recognize builtins.getattr(...) when builtins is aliased.
            if (
                isinstance(function, ast.Attribute)
                and function.attr == "getattr"
                and isinstance(function.value, ast.Name)
                and module_aliases.get(function.value.id, "").split(".", 1)[0] == "builtins"
                and len(node.args) >= 2
            ):
                target, attribute = node.args[0], node.args[1]
                if isinstance(target, ast.Name) and isinstance(attribute, ast.Constant):
                    owner_module = module_aliases.get(target.id, "")
                    root_module = owner_module.split(".", 1)[0]
                    if root_module == "sqlalchemy" and attribute.value in engine_factories:
                        _fail(
                            "test modules must use the guarded application database engine"
                        )
                    if root_module in {"os", "subprocess"} and attribute.value in process_functions:
                        _fail("test modules may not launch external processes")


def inspect_test_container(*, refresh: bool = False) -> set[str]:
    """Verify the approved Docker endpoint and local PostgreSQL metadata."""
    global _container_ip_addresses
    if _container_ip_addresses is not None and not refresh:
        return set(_container_ip_addresses)

    present_overrides = [name for name in DOCKER_OVERRIDE_NAMES if name in os.environ]
    if present_overrides:
        _fail(
            "Docker endpoint override variables are present: "
            + ", ".join(present_overrides)
        )

    docker_exe = shutil.which("docker.exe") or shutil.which("docker")
    if not docker_exe:
        _fail("the Docker CLI could not be resolved")
    try:
        context_result = subprocess.run(
            [docker_exe, "context", "show"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        docker_context = context_result.stdout.strip()
        if context_result.returncode != 0 or not docker_context:
            _fail("the active Docker context could not be verified")
        endpoint_result = subprocess.run(
            [
                docker_exe,
                "context",
                "inspect",
                docker_context,
                "--format",
                "{{.Endpoints.docker.Host}}",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        endpoint = endpoint_result.stdout.strip()
    except Exception:
        _fail("the active Docker endpoint could not be verified")
    if endpoint_result.returncode != 0 or not _is_approved_docker_endpoint(endpoint):
        _fail("the active Docker endpoint is not an approved local Windows named pipe")

    template = (
        "{{.Id}}|{{.Name}}|{{.Config.Image}}|{{.State.Running}}|"
        "{{if .State.Health}}{{.State.Health.Status}}{{else}}no-healthcheck{{end}}|"
        "{{and (or (eq .Path \"docker-entrypoint.sh\") "
        "(eq .Path \"/usr/local/bin/docker-entrypoint.sh\")) "
        "(eq (len .Args) 1) (eq (index .Args 0) \"postgres\")}}|"
        "{{json .NetworkSettings.Ports}}|{{json .NetworkSettings.Networks}}|{{json .Mounts}}"
    )
    try:
        result = subprocess.run(
            [
                docker_exe,
                "--context",
                docker_context,
                "inspect",
                "--type",
                "container",
                f"--format={template}",
                EXPECTED_CONTAINER,
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if result.returncode != 0:
            _fail("the required local PostgreSQL Docker container could not be verified")
        parts = result.stdout.strip().split("|", 8)
        if len(parts) != 9:
            _fail("the required local PostgreSQL Docker metadata has an invalid shape")
        container_id, name, image, running, health, command_ok = parts[:6]
        ports = json.loads(parts[6])
        networks = json.loads(parts[7])
        mounts = json.loads(parts[8])
    except Exception:
        _fail("the required local PostgreSQL Docker container could not be verified")

    pgdata_template = (
        "{{range .Config.Env}}{{if eq (printf \"%.7s\" .) \"PGDATA=\"}}"
        "{{println .}}{{end}}{{end}}"
    )
    try:
        pgdata_result = subprocess.run(
            [
                docker_exe,
                "--context",
                docker_context,
                "inspect",
                "--type",
                "container",
                f"--format={pgdata_template}",
                EXPECTED_CONTAINER,
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        pgdata_entries = [
            line for line in pgdata_result.stdout.splitlines() if line.startswith("PGDATA=")
        ]
        if pgdata_result.returncode != 0 or len(pgdata_entries) != 1:
            _fail("the actual PostgreSQL PGDATA could not be verified safely")
        pgdata = pgdata_entries[0][len("PGDATA=") :]
    except Exception:
        _fail("the actual PostgreSQL PGDATA could not be verified safely")

    try:
        volume_result = subprocess.run(
            [
                docker_exe,
                "--context",
                docker_context,
                "volume",
                "inspect",
                "--format",
                "{{.Name}}|{{.Driver}}|{{.Scope}}",
                EXPECTED_VOLUME,
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        volume_metadata = volume_result.stdout.strip().split("|", 2)
        if volume_result.returncode != 0 or len(volume_metadata) != 3:
            _fail("the expected local PostgreSQL volume could not be verified")
    except Exception:
        _fail("the expected local PostgreSQL volume could not be verified")

    metadata = {
        "id": container_id,
        "name": name,
        "image": image,
        "running": running.lower() == "true",
        "health": health,
        "command_ok": command_ok.lower() == "true",
        "ports": ports,
        "networks": networks,
        "mounts": mounts,
        "volume": volume_metadata,
    }
    addresses = _validate_test_container_metadata(
        metadata,
        expected_container_id=os.environ[TEST_CONTAINER_ID_ENV],
        pgdata=pgdata,
    )

    _container_ip_addresses = addresses
    return set(addresses)


def _is_approved_docker_endpoint(endpoint: Any) -> bool:
    return isinstance(endpoint, str) and endpoint in APPROVED_DOCKER_ENDPOINTS


def _validate_test_container_metadata(
    metadata: Any, *, expected_container_id: str, pgdata: str
) -> set[str]:
    """Pure validation of the pinned container, runtime, port, and volume."""
    if not isinstance(metadata, dict):
        _fail("Docker container metadata has an invalid shape")
    if (
        not isinstance(metadata.get("id"), str)
        or metadata["id"].lower() != expected_container_id.lower()
        or not isinstance(metadata.get("name"), str)
        or metadata.get("name") != f"/{EXPECTED_CONTAINER}"
        or metadata.get("image") != EXPECTED_CONTAINER_IMAGE
        or metadata.get("running") is not True
        or metadata.get("health") != "healthy"
        or metadata.get("command_ok") is not True
    ):
        _fail("container identity, image, health, or PostgreSQL command is not approved")
    if not _has_exact_approved_port_binding(metadata.get("ports")):
        _fail("the Docker port binding is not the approved loopback-only mapping")

    addresses: set[str] = set()
    address_count = 0
    networks = metadata.get("networks")
    if not isinstance(networks, dict):
        _fail("the PostgreSQL container network metadata is invalid")
    for network in networks.values():
        if not isinstance(network, dict):
            _fail("the PostgreSQL container network metadata is invalid")
        address = network.get("IPAddress")
        if address:
            address_count += 1
            try:
                addresses.add(str(ipaddress.ip_address(address)))
            except (TypeError, ValueError):
                _fail("the PostgreSQL container has an invalid network address")
    if address_count != 1 or len(addresses) != 1:
        _fail("the PostgreSQL container must have exactly one verifiable network address")

    if not isinstance(pgdata, str) or not pgdata.startswith("/"):
        _fail("the actual PostgreSQL PGDATA is not an absolute container path")
    normalized_data = posixpath.normpath(pgdata)
    mounts = metadata.get("mounts")
    if not isinstance(mounts, list):
        _fail("the PostgreSQL container mount metadata is invalid")
    overlapping = []
    for mount in mounts:
        if not isinstance(mount, dict) or not isinstance(mount.get("Destination"), str):
            _fail("the PostgreSQL container mount metadata is malformed")
        destination = posixpath.normpath(mount["Destination"])
        if _paths_overlap(normalized_data, destination):
            overlapping.append(mount)
    if (
        len(overlapping) != 1
        or overlapping[0].get("Type") != "volume"
        or overlapping[0].get("Name") != EXPECTED_VOLUME
        or overlapping[0].get("Destination") != pgdata
        or overlapping[0].get("RW") is not True
    ):
        _fail("PGDATA is not backed by exactly the expected writable named volume")
    if metadata.get("volume") != [EXPECTED_VOLUME, "local", "local"]:
        _fail("the PostgreSQL data volume is not the expected local named volume")
    return addresses


def _paths_overlap(left: str, right: str) -> bool:
    return (
        left == right
        or left.startswith(right.rstrip("/") + "/")
        or right.startswith(left.rstrip("/") + "/")
    )


def _has_exact_approved_port_binding(ports: Any) -> bool:
    """Accept exactly one well-formed published binding across the port map."""
    if not isinstance(ports, dict):
        return False

    published: list[tuple[str, str, str]] = []
    for container_port, bindings in ports.items():
        # Docker represents an exposed but unpublished port as null. It is not
        # a published binding and therefore does not count toward the limit.
        if bindings is None or bindings == []:
            continue
        if not isinstance(bindings, list):
            return False

        for binding in bindings:
            if not isinstance(binding, dict):
                return False
            if set(binding) != {"HostIp", "HostPort"}:
                return False
            host_ip = binding["HostIp"]
            host_port = binding["HostPort"]
            if not isinstance(host_ip, str) or not isinstance(host_port, str):
                return False
            published.append((container_port, host_ip, host_port))

    return published == [
        (
            EXPECTED_CONTAINER_PORT,
            EXPECTED_HOST_BINDING["HostIp"],
            EXPECTED_HOST_BINDING["HostPort"],
        )
    ]


def validate_dbapi_connection(
    dbapi_connection: Any,
    _connection_record: Any = None,
    *,
    expected_user: str | None = None,
    expected_database: str | None = None,
) -> None:
    """Check the actual server identity before SQLAlchemy uses a test connection."""
    if not is_test_mode():
        return

    cursor = None
    try:
        container_addresses = inspect_test_container(refresh=True)
        cursor = dbapi_connection.cursor()
        cursor.execute(DATABASE_IDENTITY_SQL)
        database, user, server_address, server_port, version = cursor.fetchone()
        server_ip = str(server_address) if server_address is not None else ""
        major_version = re.match(r"^PostgreSQL\s+(\d+)", version or "")

        if (
            not expected_database
            or database != expected_database
            or not expected_user
            or user != expected_user
            or server_ip not in container_addresses
            or server_port != EXPECTED_POSTGRES_PORT
            or major_version is None
            or major_version.group(1) != "16"
        ):
            _fail("connected PostgreSQL identity does not match the approved local test database")
    except Exception:
        try:
            dbapi_connection.rollback()
        except Exception:
            pass
        _fail("connected PostgreSQL identity could not be verified")
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        try:
            dbapi_connection.rollback()
        except Exception:
            pass


def validate_postgres_connection_identity(
    dbapi_connection: Any,
    *,
    expected_database: str,
    expected_user: str,
) -> None:
    """Verify the actual PostgreSQL login and database on a new connection.

    The identity query is read-only and its transaction is rolled back before
    SQLAlchemy lends the connection to application code. Error text never
    includes configured credentials or server-returned values.
    """
    cursor = None
    try:
        cursor = dbapi_connection.cursor()
        cursor.execute(
            "SELECT current_database(), current_user, session_user"
        )
        identity = cursor.fetchone()
        if identity is None or tuple(identity) != (
            expected_database,
            expected_user,
            expected_user,
        ):
            raise RuntimeError("PostgreSQL identity does not match the configured engine")
        dbapi_connection.rollback()
    except Exception:
        try:
            dbapi_connection.rollback()
        except Exception:
            pass
        raise RuntimeError(
            "Connected PostgreSQL identity could not be verified"
        ) from None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass


def verify_test_database_identity(identity: str = "MIGRATION", *, connection=None) -> None:
    """Verify one selected profile identity on its already-open connection.

    Alembic supplies its own connection so target verification and migration
    identity verification cannot race through separate engines/connections.
    Callers that omit ``connection`` retain the explicit fixture preflight.
    """
    assert_database_test_connection_allowed()
    if not _configured:
        _fail("database identity verification requires an approved test profile")

    normalized = identity.upper()
    settings = get_test_database_settings(normalized)
    # Recheck the pinned Docker ID and published port before every explicit
    # identity check, including checks immediately preceding destructive work.
    container_addresses = inspect_test_container(refresh=True)

    if connection is not None:
        engine_identity = getattr(
            getattr(connection, "engine", None), "_gymos_identity", None
        )
        if engine_identity != normalized:
            _fail("test database identity check received the wrong SQLAlchemy engine")
        try:
            row = connection.exec_driver_sql(DATABASE_IDENTITY_SQL).one()
            _validate_test_database_identity_row(
                row,
                expected_database=settings["database"],
                expected_user=settings["username"],
                container_addresses=container_addresses,
            )
        except Exception:
            _fail("connected PostgreSQL identity could not be verified")
        return

    from app.db.database import get_platform_engine, get_runtime_engine
    from app.db.migration_database import get_migration_engine

    engine_factories = {
        "APP": get_runtime_engine,
        "PLATFORM": get_platform_engine,
        "MIGRATION": get_migration_engine,
    }
    if normalized not in engine_factories:
        _fail("unknown database identity requested for test verification")
    engine = engine_factories[normalized]()

    raw_connection = None
    try:
        raw_connection = engine.raw_connection()
        # Also check here when a pooled connection is reused (the connect event
        # validates every newly created DBAPI connection).
        validate_dbapi_connection(
            raw_connection,
            expected_user=settings["username"],
            expected_database=settings["database"],
        )
    finally:
        if raw_connection is not None:
            raw_connection.close()


def _validate_test_database_identity_row(
    row: Any,
    *,
    expected_database: str,
    expected_user: str,
    container_addresses: set[str],
) -> None:
    try:
        database, user, server_address, server_port, version = tuple(row)
        server_ip = str(server_address) if server_address is not None else ""
        major_version = re.match(r"^PostgreSQL\s+(\d+)", version or "")
        if (
            database != expected_database
            or user != expected_user
            or server_ip not in container_addresses
            or server_port != EXPECTED_POSTGRES_PORT
            or major_version is None
            or major_version.group(1) != "16"
        ):
            _fail("connected PostgreSQL identity does not match the approved local test profile")
    except RuntimeError:
        raise
    except Exception:
        _fail("connected PostgreSQL identity could not be verified")
