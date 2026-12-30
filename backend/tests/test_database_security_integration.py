"""Real PostgreSQL integration tests for credential and RLS boundaries.

These tests require the separate approved Docker test database, the C3 schema,
and the HMAC key provisioned through the reviewed local secret workflow. They
are not mocked tests and have not been executed in the remediation task.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.db.context_signing import sign_auth_lookup
from app.db.database import (
    assert_platform_auth_lookup_identity,
    set_platform_auth_context,
)
from app.db.migration_database import verify_migration_identity


pytestmark = pytest.mark.db


def test_platform_login_can_only_lookup_one_signed_account(
    client, platform_db_session
):
    first_response = client.post(
        "/auth/register",
        json={
            "gym_name": "Auth Lookup Gym A",
            "full_name": "Auth Lookup Owner A",
            "email": "lookup-owner-a@example.com",
            "password": "IntegrationPassA123!",
        },
    )
    assert first_response.status_code == 201
    first_user_id = client.get(
        "/auth/me",
        headers={
            "Authorization": f"Bearer {first_response.json()['access_token']}"
        },
    ).json()["id"]

    second_response = client.post(
        "/auth/register",
        json={
            "gym_name": "Auth Lookup Gym B",
            "full_name": "Auth Lookup Owner B",
            "email": "lookup-owner-b@example.com",
            "password": "IntegrationPassB123!",
        },
    )
    assert second_response.status_code == 201

    lookup_email = "lookup-owner-a@example.com"
    backend_pid, transaction_id = set_platform_auth_context(
        platform_db_session, lookup_email
    )
    assert_platform_auth_lookup_identity(platform_db_session, lookup_email)
    assert platform_db_session.execute(
        text(
            "SELECT user_id FROM gymos_private.lookup_login_account "
            "(:email, :nonce, :backend_pid, :transaction_id, :signature)"
        ),
        {
            "email": lookup_email,
            "nonce": "invalid-nonce-value",
            "backend_pid": backend_pid,
            "transaction_id": transaction_id,
            "signature": "0" * 64,
        },
    ).all() == []

    nonce, signature = sign_auth_lookup(
        lookup_email,
        backend_pid=backend_pid,
        transaction_id=transaction_id,
    )
    rows = platform_db_session.execute(
        text(
            "SELECT user_id, hashed_password "
            "FROM gymos_private.lookup_login_account "
            "(:email, :nonce, :backend_pid, :transaction_id, :signature)"
        ),
        {
            "email": lookup_email,
            "nonce": nonce,
            "backend_pid": backend_pid,
            "transaction_id": transaction_id,
            "signature": signature,
        },
    ).all()
    assert len(rows) == 1
    assert str(rows[0].user_id) == first_user_id
    assert rows[0].hashed_password

    # The platform group has no direct hash SELECT grant. Hash access must go
    # through the single-account signed function above.
    with pytest.raises(ProgrammingError):
        platform_db_session.execute(
            text("SELECT hashed_password FROM public.users")
        ).all()
    platform_db_session.rollback()


def test_migration_identity_guard_rejects_the_fastapi_runtime_login(db_session):
    with pytest.raises(RuntimeError, match="approved gymos_migrator"):
        verify_migration_identity(db_session.connection())


def test_platform_role_cannot_forge_platform_access_with_custom_gucs(
    client, platform_db_session,
):
    registration = client.post(
        "/auth/register",
        json={
            "gym_name": "Signed Registration Gym",
            "full_name": "Signed Registration Owner",
            "email": "signed-registration@example.com",
            "password": "IntegrationPassRegistration123!",
        },
    )
    assert registration.status_code == 201
    owner = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {registration.json()['access_token']}"},
    ).json()

    # The platform runtime login may set arbitrary custom GUC values. Without
    # the process-generated HMAC bound to this backend and transaction, the
    # SECURITY DEFINER verifiers must return NULL and platform RLS sees no rows,
    # even when the attacker knows a real gym and user ID.
    platform_db_session.execute(text("SET LOCAL ROLE gymos_platform_admin"))
    backend_pid, transaction_id = platform_db_session.execute(
        text("SELECT pg_backend_pid(), pg_current_xact_id()::text")
    ).one()
    platform_db_session.execute(
        text(
            "SELECT "
            "set_config('app.platform_user_id', :user_id, true), "
            "set_config('app.platform_context_nonce', :nonce, true), "
            "set_config('app.platform_context_backend_pid', :backend_pid, true), "
            "set_config('app.platform_context_transaction_id', :transaction_id, true), "
            "set_config('app.platform_context_signature', :signature, true), "
            "set_config('app.platform_registration', 'true', true), "
            "set_config('app.registration_gym_id', :gym_id, true), "
            "set_config('app.registration_user_id', :user_id, true), "
            "set_config('app.registration_context_nonce', :nonce, true), "
            "set_config('app.registration_context_backend_pid', :backend_pid, true), "
            "set_config('app.registration_context_transaction_id', :transaction_id, true), "
            "set_config('app.registration_context_signature', :signature, true)"
        ),
        {
            "user_id": owner["id"],
            "gym_id": owner["gym_id"],
            "nonce": "n" * 24,
            "backend_pid": str(backend_pid),
            "transaction_id": transaction_id,
            "signature": "0" * 64,
        },
    )

    assert platform_db_session.execute(text("SELECT id FROM public.gyms")).all() == []
    platform_db_session.rollback()
