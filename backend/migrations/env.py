
from logging.config import fileConfig

from alembic import context

from app.db.database import Base
from app.db.migration_database import (
    SCHEMA_OWNER_ROLE,
    get_migration_engine,
    verify_migration_identity,
    verify_migration_owner_identity,
)
from app.db.safety import is_test_mode, verify_test_database_identity
import app.models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline():
    raise RuntimeError(
        "Offline migrations are disabled: GymOS must verify the pinned "
        "migration administrator against PostgreSQL before executing DDL."
    )


def _run_migrations_on_connection(connection, migration_engine):
    """Verify, switch role transaction-locally, and migrate on one connection."""
    if connection.engine is not migration_engine:
        raise RuntimeError("Alembic requires the dedicated migration engine connection")

    transaction_preexisted = connection.in_transaction()
    try:
        if is_test_mode():
            # This check uses the very connection Alembic will use below.
            verify_test_database_identity("MIGRATION", connection=connection)
        verify_migration_identity(connection)
    except BaseException:
        # Do not roll back a transaction owned by a caller. If the preflight
        # opened its own read-only transaction, release it before Alembic
        # determines whether it owns the migration transaction.
        if not transaction_preexisted and connection.in_transaction():
            connection.rollback()
        raise

    if not transaction_preexisted and connection.in_transaction():
        connection.rollback()

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        version_table_schema="public",
        transactional_ddl=True,
    )

    with context.begin_transaction():
        connection.exec_driver_sql(f"SET LOCAL ROLE {SCHEMA_OWNER_ROLE}")
        verify_migration_owner_identity(connection)
        context.run_migrations()


def run_migrations_online():
    migration_engine = get_migration_engine()
    # A caller may inject a connection for a controlled migration/test setup.
    # The env never replaces it with a second connection and never closes it.
    supplied_connection = config.attributes.get("connection")
    if supplied_connection is not None:
        _run_migrations_on_connection(supplied_connection, migration_engine)
        return

    with migration_engine.connect() as connection:
        _run_migrations_on_connection(connection, migration_engine)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
