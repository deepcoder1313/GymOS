"""Administrative database engine reserved for Alembic and test setup.

The migration login is deliberately unprivileged. Alembic's later transaction
lifecycle phase is responsible for switching to the schema owner with
``SET LOCAL ROLE``; these validators define the identities on either side of
that switch without performing it.
"""

from collections.abc import Iterable, Mapping
from functools import lru_cache

from app.db.database import _engine_settings, _make_engine
from sqlalchemy import text

MIGRATION_LOGIN_ROLE = "gymos_migrator"
SCHEMA_OWNER_ROLE = "gymos_schema_owner"

# The migration login may assume only its schema owner. Runtime logins may
# assume only their own application groups. Checking every edge that touches
# these roles also rejects alternate direct or indirect membership paths.
EXPECTED_ROLE_MEMBERSHIPS = frozenset(
    {
        ("gymos_schema_owner", MIGRATION_LOGIN_ROLE, False, True, False),
        ("gymos_app", "gymos_runtime", False, True, False),
        ("gymos_platform_admin", "gymos_platform_runtime", False, True, False),
    }
)

_PROTECTED_ROLE_NAMES = (
    "gymos_runtime",
    "gymos_app",
    "gymos_platform_runtime",
    "gymos_platform_admin",
    MIGRATION_LOGIN_ROLE,
    SCHEMA_OWNER_ROLE,
    "gymos_security_definer",
)
_PROTECTED_ROLE_BINDINGS = ", ".join(
    f":protected_role_{index}"
    for index, _role_name in enumerate(_PROTECTED_ROLE_NAMES)
)

_IDENTITY_SQL = text(
    """
    SELECT SESSION_USER AS session_identity,
           CURRENT_USER AS effective_identity,
           login_role.rolname AS migration_role,
           login_role.rolcanlogin AS migration_can_login,
           login_role.rolsuper AS migration_is_superuser,
           login_role.rolbypassrls AS migration_bypass_rls,
           login_role.rolinherit AS migration_inherits,
           login_role.rolcreatedb AS migration_can_create_database,
           login_role.rolcreaterole AS migration_can_create_roles,
           login_role.rolreplication AS migration_can_replicate,
           owner_role.rolname AS schema_owner_role,
           owner_role.rolcanlogin AS owner_can_login,
           owner_role.rolsuper AS owner_is_superuser,
           owner_role.rolbypassrls AS owner_bypass_rls,
           owner_role.rolinherit AS owner_inherits,
           owner_role.rolcreatedb AS owner_can_create_database,
           owner_role.rolcreaterole AS owner_can_create_roles,
           owner_role.rolreplication AS owner_can_replicate
      FROM pg_roles AS login_role
      CROSS JOIN pg_roles AS owner_role
     WHERE login_role.rolname = :migration_role
       AND owner_role.rolname = :schema_owner_role
    """
)

_MEMBERSHIPS_SQL = text(
    f"""
    SELECT granted_role.rolname AS granted_role,
           member_role.rolname AS member_role,
           membership.inherit_option AS inherit_option,
           membership.set_option AS set_option,
           membership.admin_option AS admin_option
      FROM pg_auth_members AS membership
      JOIN pg_roles AS granted_role ON granted_role.oid = membership.roleid
      JOIN pg_roles AS member_role ON member_role.oid = membership.member
     WHERE granted_role.rolname IN ({_PROTECTED_ROLE_BINDINGS})
        OR member_role.rolname IN ({_PROTECTED_ROLE_BINDINGS})
     ORDER BY granted_role.rolname, member_role.rolname
    """
)


def _catalog_membership_tuple(row) -> tuple[str, str, bool, bool, bool]:
    """Normalize a catalog row to (granted role, member, inherit, set, admin)."""
    if isinstance(row, Mapping):
        values = (
            row.get("granted_role"),
            row.get("member_role"),
            row.get("inherit_option"),
            row.get("set_option"),
            row.get("admin_option"),
        )
    else:
        values = tuple(row)
    if (
        len(values) != 5
        or not isinstance(values[0], str)
        or not isinstance(values[1], str)
        or any(type(value) is not bool for value in values[2:])
    ):
        raise ValueError("Malformed PostgreSQL role membership row")
    return values


def validate_role_memberships(rows: Iterable) -> None:
    """Require the complete approved membership graph for protected roles."""
    if rows is None:
        raise RuntimeError("Migration role memberships could not be verified")

    try:
        normalized = [_catalog_membership_tuple(row) for row in rows]
    except (TypeError, ValueError):
        raise RuntimeError("Migration role memberships could not be verified") from None

    protected_roles = frozenset(_PROTECTED_ROLE_NAMES)
    relevant = [
        edge
        for edge in normalized
        if edge[0] in protected_roles or edge[1] in protected_roles
    ]
    actual = frozenset(relevant)
    if len(actual) != len(relevant):
        raise RuntimeError("Duplicate PostgreSQL role membership rows were returned")
    if actual != EXPECTED_ROLE_MEMBERSHIPS:
        raise RuntimeError(
            "PostgreSQL role memberships do not match the approved GymOS identity graph"
        )


def _validate_role_attributes(row: Mapping, prefix: str, *, can_login: bool) -> None:
    expected = {
        f"{prefix}_can_login": can_login,
        f"{prefix}_is_superuser": False,
        f"{prefix}_bypass_rls": False,
        f"{prefix}_inherits": False,
        f"{prefix}_can_create_database": False,
        f"{prefix}_can_create_roles": False,
        f"{prefix}_can_replicate": False,
    }
    if any(row.get(key) is not value for key, value in expected.items()):
        raise RuntimeError(
            "Migration login and schema owner must have the approved nonprivileged "
            "PostgreSQL attributes"
        )


def _validate_identity_catalog(row: Mapping, memberships: Iterable) -> None:
    if row is None or not isinstance(row, Mapping):
        raise RuntimeError("Migration database identity could not be verified")
    if (
        row.get("migration_role") != MIGRATION_LOGIN_ROLE
        or row.get("schema_owner_role") != SCHEMA_OWNER_ROLE
    ):
        raise RuntimeError("Migration database roles do not match the approved identities")

    _validate_role_attributes(row, "migration", can_login=True)
    _validate_role_attributes(row, "owner", can_login=False)
    validate_role_memberships(memberships)


def validate_migration_identity(row: Mapping, memberships: Iterable) -> None:
    """Validate the connection before Alembic performs its owner-role switch."""
    _validate_identity_catalog(row, memberships)
    if (
        row.get("session_identity") != MIGRATION_LOGIN_ROLE
        or row.get("effective_identity") != MIGRATION_LOGIN_ROLE
    ):
        raise RuntimeError(
            "Before the migration role switch, session_user and current_user "
            "must both be gymos_migrator"
        )


def validate_migration_owner_identity(row: Mapping, memberships: Iterable) -> None:
    """Validate the effective schema-owner identity after the approved switch."""
    _validate_identity_catalog(row, memberships)
    if (
        row.get("session_identity") != MIGRATION_LOGIN_ROLE
        or row.get("effective_identity") != SCHEMA_OWNER_ROLE
    ):
        raise RuntimeError(
            "After the migration role switch, session_user must remain "
            "gymos_migrator and current_user must be gymos_schema_owner"
        )


def _read_identity_catalog(connection):
    identity = connection.execute(
        _IDENTITY_SQL,
        {
            "migration_role": MIGRATION_LOGIN_ROLE,
            "schema_owner_role": SCHEMA_OWNER_ROLE,
        },
    ).mappings().one_or_none()
    if identity is None:
        raise RuntimeError("Required GymOS migration roles are missing")
    membership_parameters = {
        f"protected_role_{index}": role_name
        for index, role_name in enumerate(_PROTECTED_ROLE_NAMES)
    }
    memberships = connection.execute(
        _MEMBERSHIPS_SQL, membership_parameters
    ).all()
    return identity, memberships


def verify_migration_identity(connection) -> None:
    """Verify the login state before an Alembic role switch."""
    row, memberships = _read_identity_catalog(connection)
    validate_migration_identity(row, memberships)


def verify_migration_owner_identity(connection) -> None:
    """Verify both identities after Alembic has switched to the schema owner."""
    row, memberships = _read_identity_catalog(connection)
    validate_migration_owner_identity(row, memberships)


@lru_cache(maxsize=1)
def get_migration_engine():
    """Create the separate migration engine from MIGRATION_DB_* only."""
    settings = _engine_settings("MIGRATION")
    if settings["username"] != MIGRATION_LOGIN_ROLE:
        raise RuntimeError("MIGRATION_DB_USER must be the pinned gymos_migrator login")
    return _make_engine("MIGRATION", settings)
