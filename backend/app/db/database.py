"""FastAPI runtime and platform database identities."""

from functools import lru_cache
import os
import re

from sqlalchemy import URL, create_engine, event, text
from sqlalchemy.orm import Session, declarative_base

from app.db.safety import (
    assert_database_test_connection_allowed,
    get_test_database_settings,
    is_database_test_authorized,
    is_pytest_process,
    validate_dbapi_connection,
    validate_postgres_connection_identity,
)
from app.db.context_signing import (
    auth_lookup_identity_digest,
    sign_platform_context,
    sign_platform_registration,
    sign_tenant_context,
)


_TRANSACTION_CONTEXT_KEY = "_gymos_transaction_context"
_CONTEXT_KEYS = (
    "gym_id",
    "user_id",
    "user_role",
    "creating_user_id",
    "platform_user_id",
    "platform_auth",
    "platform_auth_identity_digest",
    "platform_registration",
    "registration_gym_id",
    "registration_user_id",
    "platform_trainer_onboarding",
    "onboarding_gym_id",
    "onboarding_token_hash",
)


Base = declarative_base()


def _engine_settings(identity: str) -> dict[str, str]:
    """Load one named connection only; never fall back across identities."""
    if is_pytest_process():
        if not is_database_test_authorized():
            raise RuntimeError(
                "Database engines are disabled in pytest without an approved profile"
            )
        return get_test_database_settings(identity)

    prefix = f"{identity}_DB"
    names = {
        "host": f"{prefix}_HOST",
        "port": f"{prefix}_PORT",
        "database": f"{prefix}_NAME",
        "username": f"{prefix}_USER",
        "password": f"{prefix}_PASSWORD",
    }
    selected = {key: os.environ.get(name) for key, name in names.items()}
    missing = [names[key] for key, value in selected.items() if not value]
    if missing:
        raise RuntimeError(
            f"Explicit {identity} database settings are required: "
            + ", ".join(missing)
        )
    settings = {key: value for key, value in selected.items() if value is not None}
    if not settings["port"].isdigit():
        raise RuntimeError(f"{prefix}_PORT must be an integer")
    return settings


def _make_engine(identity: str, settings: dict[str, str] | None = None):
    settings = settings or _engine_settings(identity)
    if is_pytest_process():
        assert_database_test_connection_allowed()
        if settings != get_test_database_settings(identity):
            raise RuntimeError("Pytest engines must use the approved profile settings")
    url = URL.create(
        drivername="postgresql+psycopg",
        username=settings["username"],
        password=settings["password"],
        host=settings["host"],
        port=int(settings["port"]),
        database=settings["database"],
    )
    engine = create_engine(url, pool_pre_ping=True)
    # Keep connection identity attached to the actual Engine, not only to
    # mutable Session.info flags. The transaction hook verifies this binding
    # before any SET ROLE statement.
    engine._gymos_identity = identity.upper()

    def verify_connected_identity(connection, record):
        if is_database_test_authorized():
            validate_dbapi_connection(
                connection,
                record,
                expected_user=settings["username"],
                expected_database=settings["database"],
            )
        else:
            validate_postgres_connection_identity(
                connection,
                expected_database=settings["database"],
                expected_user=settings["username"],
            )

    event.listen(engine, "connect", verify_connected_identity)
    return engine


@lru_cache(maxsize=3)
def get_runtime_engine():
    """Engine for gym-scoped FastAPI operations (APP_DB_* only)."""
    settings = _engine_settings("APP")
    if settings["username"] != "gymos_runtime":
        raise RuntimeError("APP_DB_USER must be the dedicated gymos_runtime login")
    return _make_engine("APP", settings)


@lru_cache(maxsize=3)
def get_platform_engine():
    """Engine for login/registration and separately guarded platform APIs."""
    settings = _engine_settings("PLATFORM")
    if settings["username"] != "gymos_platform_runtime":
        raise RuntimeError(
            "PLATFORM_DB_USER must be the dedicated gymos_platform_runtime login"
        )
    return _make_engine("PLATFORM", settings)


def _new_session(engine_factory) -> Session:
    return Session(bind=engine_factory(), autoflush=False, autocommit=False)


def _assert_bound_identity(db: Session, expected: str) -> None:
    """Refuse to apply a tenant/platform role to the wrong engine."""
    get_bind = getattr(db, "get_bind", None)
    bind = get_bind() if callable(get_bind) else None
    identity = getattr(bind, "_gymos_identity", None)
    if identity is None:
        # Small test doubles can declare their identity without opening a DB.
        identity = getattr(db, "_gymos_identity", None)
    if identity != expected:
        raise RuntimeError(
            f"{expected} database context cannot be applied to this session"
        )


def _transaction_context(identity: str, context: dict) -> tuple[str, ...]:
    """Return the complete immutable identity and signed-context binding."""
    gym_id = context.get("gym_id")
    platform_modes = [
        bool(context.get("platform_auth")),
        bool(context.get("platform_registration")),
        bool(context.get("platform_user_id")),
        bool(context.get("platform_trainer_onboarding")),
    ]
    if sum(platform_modes) > 1:
        raise RuntimeError("A transaction cannot mix platform contexts")

    if identity == "APP":
        if any(platform_modes) or "platform_auth_identity_digest" in context:
            raise RuntimeError("Platform context requires the platform database engine")
        if not gym_id:
            raise RuntimeError("Runtime database sessions require an established gym context")
        return (
            "APP",
            "gym",
            str(gym_id),
            str(context.get("user_id") or ""),
            str(context.get("user_role") or ""),
            str(context.get("creating_user_id") or ""),
        )

    if identity != "PLATFORM":
        raise RuntimeError("Database session is not bound to an approved GymOS engine")
    if gym_id:
        raise RuntimeError("Gym context requires the runtime database engine")
    if platform_modes[0]:
        auth_digest = context.get("platform_auth_identity_digest")
        if not isinstance(auth_digest, str) or not re.fullmatch(
            r"[0-9a-f]{64}", auth_digest
        ):
            raise RuntimeError(
                "Platform authentication lookup identity is missing or invalid"
            )
        return ("PLATFORM", "auth", auth_digest)
    if "platform_auth_identity_digest" in context:
        raise RuntimeError("Authentication lookup identity requires platform authentication context")
    if platform_modes[1]:
        registration_gym_id = context.get("registration_gym_id")
        registration_user_id = context.get("registration_user_id")
        if not registration_gym_id or not registration_user_id:
            raise RuntimeError("Platform registration context is incomplete")
        return (
            "PLATFORM",
            "registration",
            str(registration_gym_id),
            str(registration_user_id),
        )
    if platform_modes[2]:
        return ("PLATFORM", "user", str(context["platform_user_id"]))
    if platform_modes[3]:
        onboarding_gym_id = context.get("onboarding_gym_id")
        onboarding_token_hash = context.get("onboarding_token_hash")
        if (
            not onboarding_gym_id
            or not isinstance(onboarding_token_hash, str)
            or not re.fullmatch(r"[0-9a-f]{64}", onboarding_token_hash)
        ):
            raise RuntimeError("Platform trainer onboarding context is incomplete or invalid")
        return (
            "PLATFORM",
            "trainer_onboarding",
            str(onboarding_gym_id),
            onboarding_token_hash,
        )
    raise RuntimeError("Platform database sessions require an established platform context")


def _assert_context_not_bound(db: Session, proposed: tuple[str, ...]) -> bool:
    """Reject context changes after after_begin has bound the transaction.

    Returns True when a binding already exists and the proposed context is an
    exact match. The caller may then return without sending any further SQL.
    """
    bound = db.info.get(_TRANSACTION_CONTEXT_KEY)
    if bound is None:
        return False
    if bound != proposed:
        raise RuntimeError("Database transaction context is immutable until it ends")
    return True


def SessionLocal() -> Session:
    """Compatibility factory for the least-privilege runtime session."""
    return _new_session(get_runtime_engine)


def PlatformSessionLocal() -> Session:
    return _new_session(get_platform_engine)


@event.listens_for(Session, "after_begin")
def apply_database_role(session, transaction, connection):
    """Bind one immutable signed identity before the first transaction SQL."""
    identity = getattr(connection.engine, "_gymos_identity", None)
    if identity not in {"APP", "PLATFORM"}:
        raise RuntimeError("Database session is not bound to an approved GymOS engine")
    binding = _transaction_context(identity, session.info)
    existing_binding = session.info.get(_TRANSACTION_CONTEXT_KEY)
    if existing_binding is not None:
        if existing_binding != binding:
            raise RuntimeError("Database transaction context is immutable until it ends")
        return

    if binding[:2] == ("PLATFORM", "auth"):
        connection.exec_driver_sql("SET LOCAL ROLE gymos_platform_admin")
    elif binding[:2] == ("PLATFORM", "trainer_onboarding"):
        connection.exec_driver_sql("SET LOCAL ROLE gymos_platform_admin")
    elif binding[:2] == ("PLATFORM", "registration"):
        connection.exec_driver_sql("SET LOCAL ROLE gymos_platform_admin")
        _apply_signed_platform_registration_context(connection, session.info)
    elif binding[:2] == ("PLATFORM", "user"):
        connection.exec_driver_sql("SET LOCAL ROLE gymos_platform_admin")
        _apply_signed_platform_context(connection, session.info)
    else:
        connection.exec_driver_sql("SET LOCAL ROLE gymos_app")
        _apply_signed_tenant_context(connection, session.info)
    session.info[_TRANSACTION_CONTEXT_KEY] = binding


@event.listens_for(Session, "after_transaction_end")
def release_transaction_context_binding(session, transaction):
    """Release only the Python transaction pin after the outer transaction ends.

    PostgreSQL's SET LOCAL role and signed GUCs are transaction-local and end
    with the database transaction. Desired Session.info context remains staged
    for a later transaction until explicitly replaced or cleared.
    """
    if getattr(transaction, "parent", None) is None:
        session.info.pop(_TRANSACTION_CONTEXT_KEY, None)


def _apply_signed_tenant_context(connection, context: dict) -> None:
    gym_id = str(context["gym_id"])
    user_id = str(context.get("user_id") or "")
    user_role = str(context.get("user_role") or "")
    creating_user_id = str(context.get("creating_user_id") or "")
    backend_pid, transaction_id = connection.execute(
        text("SELECT pg_backend_pid(), pg_current_xact_id()::text")
    ).one()
    nonce, signature = sign_tenant_context(
        gym_id,
        user_id,
        user_role,
        creating_user_id or None,
        backend_pid,
        transaction_id,
    )
    connection.execute(
        text(
            "SELECT "
            "set_config('app.current_gym_id', :gym_id, true), "
            "set_config('app.current_user_id', :user_id, true), "
            "set_config('app.current_user_role', :user_role, true), "
            "set_config('app.creating_user_id', :creating_user_id, true), "
            "set_config('app.context_nonce', :nonce, true), "
            "set_config('app.context_backend_pid', :backend_pid, true), "
            "set_config('app.context_transaction_id', :transaction_id, true), "
            "set_config('app.context_signature', :signature, true)"
        ),
        {
            "gym_id": gym_id,
            "user_id": user_id,
            "user_role": user_role,
            "creating_user_id": creating_user_id,
            "nonce": nonce,
            "backend_pid": str(backend_pid),
            "transaction_id": str(transaction_id),
            "signature": signature,
        },
    )


def _apply_signed_platform_context(connection, context: dict) -> None:
    backend_pid, transaction_id = connection.execute(
        text("SELECT pg_backend_pid(), pg_current_xact_id()::text")
    ).one()
    nonce, signature = sign_platform_context(
        context["platform_user_id"], backend_pid, transaction_id
    )
    connection.execute(
        text(
            "SELECT "
            "set_config('app.platform_user_id', :user_id, true), "
            "set_config('app.platform_context_nonce', :nonce, true), "
            "set_config('app.platform_context_backend_pid', :backend_pid, true), "
            "set_config('app.platform_context_transaction_id', :transaction_id, true), "
            "set_config('app.platform_context_signature', :signature, true)"
        ),
        {
            "user_id": str(context["platform_user_id"]),
            "nonce": nonce,
            "backend_pid": str(backend_pid),
            "transaction_id": str(transaction_id),
            "signature": signature,
        },
    )


def _apply_signed_platform_registration_context(connection, context: dict) -> None:
    gym_id = str(context["registration_gym_id"])
    user_id = str(context["registration_user_id"])
    backend_pid, transaction_id = connection.execute(
        text("SELECT pg_backend_pid(), pg_current_xact_id()::text")
    ).one()
    nonce, signature = sign_platform_registration(
        gym_id, user_id, backend_pid, transaction_id
    )
    connection.execute(
        text(
            "SELECT "
            "set_config('app.platform_registration', 'true', true), "
            "set_config('app.registration_gym_id', :gym_id, true), "
            "set_config('app.registration_user_id', :user_id, true), "
            "set_config('app.registration_context_nonce', :nonce, true), "
            "set_config('app.registration_context_backend_pid', :backend_pid, true), "
            "set_config('app.registration_context_transaction_id', :transaction_id, true), "
            "set_config('app.registration_context_signature', :signature, true)"
        ),
        {
            "gym_id": gym_id,
            "user_id": user_id,
            "nonce": nonce,
            "backend_pid": str(backend_pid),
            "transaction_id": str(transaction_id),
            "signature": signature,
        },
    )


def set_tenant_context(
    db: Session,
    gym_id,
    user_id=None,
    *,
    user_role: str | None = None,
    creating_user_id=None,
):
    _assert_bound_identity(db, "APP")
    proposed = dict(db.info)
    for key in (
        "platform_user_id",
        "platform_auth",
        "platform_auth_identity_digest",
        "platform_registration",
        "registration_gym_id",
        "registration_user_id",
        "platform_trainer_onboarding",
        "onboarding_gym_id",
        "onboarding_token_hash",
    ):
        proposed.pop(key, None)
    proposed.update(
        {
            "gym_id": str(gym_id),
            "user_id": str(user_id) if user_id is not None else "",
            "user_role": user_role or "",
            "creating_user_id": (
                str(creating_user_id) if creating_user_id is not None else ""
            ),
        }
    )
    if _assert_context_not_bound(db, _transaction_context("APP", proposed)):
        return
    for key in (
        "platform_user_id",
        "platform_auth",
        "platform_auth_identity_digest",
        "platform_registration",
        "registration_gym_id",
        "registration_user_id",
        "platform_trainer_onboarding",
        "onboarding_gym_id",
        "onboarding_token_hash",
    ):
        db.info.pop(key, None)
    db.info.update({key: proposed[key] for key in _CONTEXT_KEYS if key in proposed})


def set_creating_user_context(db: Session, creating_user_id) -> None:
    _assert_bound_identity(db, "APP")
    if "gym_id" not in db.info:
        raise RuntimeError("Signed gym context is required before setting creator")
    proposed = dict(db.info)
    proposed["creating_user_id"] = (
        str(creating_user_id) if creating_user_id is not None else ""
    )
    if _assert_context_not_bound(db, _transaction_context("APP", proposed)):
        return
    db.info["creating_user_id"] = proposed["creating_user_id"]


def set_platform_context(db: Session, user_id):
    _assert_bound_identity(db, "PLATFORM")
    proposed = dict(db.info)
    for key in (
        "gym_id",
        "user_id",
        "user_role",
        "creating_user_id",
        "platform_auth",
        "platform_auth_identity_digest",
        "platform_registration",
        "registration_gym_id",
        "registration_user_id",
        "platform_trainer_onboarding",
        "onboarding_gym_id",
        "onboarding_token_hash",
    ):
        proposed.pop(key, None)
    proposed["platform_user_id"] = str(user_id)
    if _assert_context_not_bound(db, _transaction_context("PLATFORM", proposed)):
        return
    for key in _CONTEXT_KEYS:
        db.info.pop(key, None)
    db.info["platform_user_id"] = str(user_id)


def set_platform_registration_context(db: Session, *, gym_id, user_id):
    _assert_bound_identity(db, "PLATFORM")
    proposed = dict(db.info)
    for key in _CONTEXT_KEYS:
        proposed.pop(key, None)
    proposed.update(
        {
            "platform_registration": True,
            "registration_gym_id": str(gym_id),
            "registration_user_id": str(user_id),
        }
    )
    if _assert_context_not_bound(db, _transaction_context("PLATFORM", proposed)):
        return
    for key in _CONTEXT_KEYS:
        db.info.pop(key, None)
    for key in ("platform_registration", "registration_gym_id", "registration_user_id"):
        db.info[key] = proposed[key]


def set_platform_auth_context(db: Session, lookup_identity: str):
    """Bind one canonical login identity to this platform-auth transaction."""
    _assert_bound_identity(db, "PLATFORM")
    lookup_digest = auth_lookup_identity_digest(lookup_identity)
    proposed = dict(db.info)
    for key in _CONTEXT_KEYS:
        proposed.pop(key, None)
    proposed["platform_auth"] = True
    proposed["platform_auth_identity_digest"] = lookup_digest
    already_bound = _assert_context_not_bound(
        db, _transaction_context("PLATFORM", proposed)
    )
    if not already_bound:
        for key in _CONTEXT_KEYS:
            db.info.pop(key, None)
        db.info["platform_auth"] = True
        db.info["platform_auth_identity_digest"] = lookup_digest
    connection = db.connection()
    return connection.execute(
        text("SELECT pg_backend_pid(), pg_current_xact_id()::text")
    ).one()


def assert_platform_auth_lookup_identity(db: Session, lookup_identity: str) -> None:
    """Require a lookup call to match the subject pinned to this transaction."""
    _assert_bound_identity(db, "PLATFORM")
    lookup_digest = auth_lookup_identity_digest(lookup_identity)
    binding = db.info.get(_TRANSACTION_CONTEXT_KEY)
    if (
        not isinstance(binding, tuple)
        or len(binding) != 3
        or binding[:2] != ("PLATFORM", "auth")
        or db.info.get("platform_auth_identity_digest") != lookup_digest
        or binding[2] != lookup_digest
    ):
        raise RuntimeError(
            "Platform authentication lookup identity differs from its transaction binding"
        )


def set_platform_trainer_onboarding_context(db: Session, *, gym_id, token_hash: str):
    """Bind one trainer invitation subject to this narrowly scoped platform transaction."""
    _assert_bound_identity(db, "PLATFORM")
    if not isinstance(token_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", token_hash):
        raise ValueError("Invitation token digest has an invalid format")
    gym_id_str = str(gym_id)
    proposed = dict(db.info)
    for key in _CONTEXT_KEYS:
        proposed.pop(key, None)
    proposed["platform_trainer_onboarding"] = True
    proposed["onboarding_gym_id"] = gym_id_str
    proposed["onboarding_token_hash"] = token_hash
    already_bound = _assert_context_not_bound(
        db, _transaction_context("PLATFORM", proposed)
    )
    if not already_bound:
        for key in _CONTEXT_KEYS:
            db.info.pop(key, None)
        db.info["platform_trainer_onboarding"] = True
        db.info["onboarding_gym_id"] = gym_id_str
        db.info["onboarding_token_hash"] = token_hash
    connection = db.connection()
    return connection.execute(
        text("SELECT pg_backend_pid(), pg_current_xact_id()::text")
    ).one()


def assert_platform_trainer_onboarding_binding(
    db: Session, *, gym_id, token_hash: str
) -> None:
    """Require onboarding DB calls to match the invitation pinned to this transaction."""
    _assert_bound_identity(db, "PLATFORM")
    gym_id_str = str(gym_id)
    binding = db.info.get(_TRANSACTION_CONTEXT_KEY)
    if (
        not isinstance(binding, tuple)
        or len(binding) != 4
        or binding[:2] != ("PLATFORM", "trainer_onboarding")
        or db.info.get("onboarding_gym_id") != gym_id_str
        or db.info.get("onboarding_token_hash") != token_hash
        or binding[2] != gym_id_str
        or binding[3] != token_hash
    ):
        raise RuntimeError(
            "Platform trainer onboarding subject differs from its transaction binding"
        )


def clear_tenant_context(db: Session):
    if _TRANSACTION_CONTEXT_KEY in db.info or db.in_transaction():
        raise RuntimeError(
            "Cannot clear database context while its transaction is active; "
            "end the transaction first"
        )
    for key in _CONTEXT_KEYS:
        db.info.pop(key, None)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_platform_db():
    db = PlatformSessionLocal()
    try:
        yield db
    finally:
        db.close()
