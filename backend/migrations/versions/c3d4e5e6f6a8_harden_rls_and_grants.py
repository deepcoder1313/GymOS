"""Harden tenant RLS, grants, and same-gym foreign keys.

Revision ID: c3d4e5e6f6a8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-09 11:37:00.000000

This migration replaces every existing policy on the GymOS tables listed below
with the canonical GymOS policy set. The FastAPI runtime login is gymos_runtime
and may SET ROLE gymos_app only. Platform APIs use a separate gymos_platform_runtime
login and the narrowly granted gymos_platform_admin group. Alembic uses its own
explicitly configured MIGRATION_DB_* connection.

This migration is intentionally forward-only. Its downgrade refuses to run
because the original grants, role state, and policies are not recoverable from
the post-upgrade catalog.
"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5e6f6a8'
down_revision: Union[str, Sequence[str], None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


CORE_TABLES = (
    'gyms',
    'users',
    'gym_users',
)

TENANT_TABLES = (
    'attendance',
    'audit_logs',
    'expenses',
    'member_memberships',
    'members',
    'membership_plans',
    'notifications',
    'payments',
)

ALL_PUBLIC_TABLES = (
    'alembic_version',
    *CORE_TABLES,
    *TENANT_TABLES,
)

GYMOS_APP_READ_WRITE_TABLES = (
    'attendance',
    'expenses',
    'member_memberships',
    'members',
    'membership_plans',
    'notifications',
    'payments',
)

POLICY_TABLES = ALL_PUBLIC_TABLES
RUNTIME_LOGIN_ROLE = 'gymos_runtime'
PLATFORM_LOGIN_ROLE = 'gymos_platform_runtime'
PLATFORM_GROUP_ROLE = 'gymos_platform_admin'
MIGRATION_LOGIN_ROLE = 'gymos_migrator'
SECURITY_DEFINER_ROLE = 'gymos_security_definer'
MEMBERSHIP_GUARD_ROLES = (
    RUNTIME_LOGIN_ROLE,
    PLATFORM_LOGIN_ROLE,
    'gymos_app',
    PLATFORM_GROUP_ROLE,
    SECURITY_DEFINER_ROLE,
    MIGRATION_LOGIN_ROLE,
)
EXPECTED_APP_MEMBERSHIPS = frozenset(
    {
        ('gymos_app', RUNTIME_LOGIN_ROLE, False, True, False),
        (PLATFORM_GROUP_ROLE, PLATFORM_LOGIN_ROLE, False, True, False),
    }
)


def _membership_catalog_is_exact(rows, *, granted: bool) -> bool:
    """Validate the exact role pairs and options before or after role grants."""
    observed = {tuple(row) for row in rows}
    if granted:
        return observed == EXPECTED_APP_MEMBERSHIPS
    # Before role DDL, either no application memberships or only the exact
    # approved pairs may already exist. Any other pair or option fails closed.
    return observed.issubset(EXPECTED_APP_MEMBERSHIPS)


def _assert_role_memberships(*, granted: bool) -> None:
    guarded_roles = ', '.join(f"'{role}'" for role in MEMBERSHIP_GUARD_ROLES)
    rows = op.get_bind().execute(
        text(
            f"""
            SELECT granted_role.rolname AS granted_role,
                   grantee.rolname AS grantee,
                   membership.inherit_option,
                   membership.set_option,
                   membership.admin_option
              FROM pg_auth_members AS membership
              JOIN pg_roles AS granted_role ON granted_role.oid = membership.roleid
              JOIN pg_roles AS grantee ON grantee.oid = membership.member
             WHERE granted_role.rolname IN ({guarded_roles})
                OR grantee.rolname IN ({guarded_roles})
            """
        )
    ).all()
    if not _membership_catalog_is_exact(rows, granted=granted):
        raise RuntimeError(
            'PostgreSQL role membership catalog does not match the dedicated '
            'runtime/platform login design.'
        )


def _current_gym_expression() -> str:
    """Return a verified, fail-closed tenant claim for RLS policies."""
    return "(SELECT NULLIF(gymos_private.tenant_claim('gym_id'), '')::uuid)"


def _current_user_expression() -> str:
    return "(SELECT NULLIF(gymos_private.tenant_claim('user_id'), '')::uuid)"


def _creating_user_expression() -> str:
    return "(SELECT NULLIF(gymos_private.tenant_claim('creating_user_id'), '')::uuid)"


def _drop_existing_policies() -> None:
    table_names = ', '.join(f"'{name}'" for name in POLICY_TABLES)
    op.execute(
        f"""
        DO $$
        DECLARE
            existing_policy record;
        BEGIN
            FOR existing_policy IN
                SELECT schemaname, tablename, policyname
                FROM pg_policies
                WHERE schemaname = 'public'
                  AND tablename = ANY(ARRAY[{table_names}]::text[])
            LOOP
                EXECUTE format(
                    'DROP POLICY %I ON %I.%I',
                    existing_policy.policyname,
                    existing_policy.schemaname,
                    existing_policy.tablename
                );
            END LOOP;
        END $$;
        """
    )


def _install_signed_context_functions() -> None:
    """Install narrowly scoped definer functions backed by a private HMAC key."""
    context_key = op.get_context().config.attributes.get(
        'database_context_signing_key'
    )
    if not isinstance(context_key, str) or len(context_key.encode('utf-8')) < 32:
        raise RuntimeError(
            'C3 requires the configured database context signing key; it is never generated by the migration'
        )
    op.execute('CREATE EXTENSION IF NOT EXISTS pgcrypto')
    hmac_schema = op.get_bind().execute(
        text(
            """
            SELECT n.nspname
              FROM pg_proc AS p
              JOIN pg_namespace AS n ON n.oid = p.pronamespace
             WHERE p.proname = 'hmac'
               AND oidvectortypes(p.proargtypes) = 'bytea, bytea, text'
               AND p.pronargs = 3
             ORDER BY n.nspname
             LIMIT 1
            """
        )
    ).scalar_one_or_none()
    if not hmac_schema:
        raise RuntimeError('C3 requires pgcrypto.hmac(bytea, bytea, text)')
    quote = op.get_bind().dialect.identifier_preparer.quote
    hmac_call = f'{quote(hmac_schema)}.hmac'

    op.execute(
        'CREATE SCHEMA gymos_private AUTHORIZATION gymos_security_definer'
    )
    op.execute('REVOKE ALL ON SCHEMA gymos_private FROM PUBLIC')
    op.execute(
        """
        CREATE TABLE gymos_private.security_keys (
            key_name text PRIMARY KEY,
            secret text NOT NULL CHECK (length(secret) >= 32),
            created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        'ALTER TABLE gymos_private.security_keys OWNER TO gymos_security_definer'
    )
    op.get_bind().execute(
        text(
            "INSERT INTO gymos_private.security_keys (key_name, secret) "
            "VALUES ('application_signing_v1', :secret)"
        ),
        {'secret': context_key},
    )
    op.execute(
        'REVOKE ALL ON TABLE gymos_private.security_keys FROM PUBLIC, '
        'gymos_runtime, gymos_platform_runtime, gymos_app, gymos_platform_admin'
    )

    op.execute(
        f"""
        CREATE FUNCTION gymos_private.tenant_claim(p_claim text)
        RETURNS text
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $function$
        DECLARE
            v_gym_id text := COALESCE(current_setting('app.current_gym_id', true), '');
            v_user_id text := COALESCE(current_setting('app.current_user_id', true), '');
            v_user_role text := COALESCE(current_setting('app.current_user_role', true), '');
            v_creator_id text := COALESCE(current_setting('app.creating_user_id', true), '');
            v_nonce text := COALESCE(current_setting('app.context_nonce', true), '');
            v_backend_pid text := COALESCE(current_setting('app.context_backend_pid', true), '');
            v_transaction_id text := COALESCE(current_setting('app.context_transaction_id', true), '');
            v_signature text := COALESCE(current_setting('app.context_signature', true), '');
            v_secret text;
            v_expected text;
        BEGIN
            IF p_claim NOT IN ('gym_id', 'user_id', 'user_role', 'creating_user_id')
               OR v_nonce !~ '^[A-Za-z0-9_-]{{16,128}}$'
               OR v_backend_pid IS DISTINCT FROM pg_backend_pid()::text
               OR v_transaction_id IS DISTINCT FROM pg_current_xact_id_if_assigned()::text
               OR v_signature !~ '^[0-9a-f]{{64}}$' THEN
                RETURN NULL;
            END IF;
            SELECT secret INTO v_secret
              FROM gymos_private.security_keys
             WHERE key_name = 'application_signing_v1';
            IF v_secret IS NULL THEN
                RETURN NULL;
            END IF;
            v_expected := encode(
                {hmac_call}(
                    convert_to(
                        'tenant-v1|' || v_gym_id || '|' || v_user_id || '|' ||
                        v_user_role || '|' || v_creator_id || '|' ||
                        v_backend_pid || '|' || v_transaction_id || '|' || v_nonce,
                        'UTF8'
                    ),
                    convert_to(v_secret, 'UTF8'),
                    'sha256'
                ),
                'hex'
            );
            IF v_expected IS DISTINCT FROM v_signature THEN
                RETURN NULL;
            END IF;
            RETURN CASE p_claim
                WHEN 'gym_id' THEN v_gym_id
                WHEN 'user_id' THEN v_user_id
                WHEN 'user_role' THEN v_user_role
                WHEN 'creating_user_id' THEN v_creator_id
                ELSE NULL
            END;
        END
        $function$
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION gymos_private.platform_claim(p_claim text)
        RETURNS text
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $function$
        DECLARE
            v_user_id text := COALESCE(current_setting('app.platform_user_id', true), '');
            v_nonce text := COALESCE(current_setting('app.platform_context_nonce', true), '');
            v_backend_pid text := COALESCE(current_setting('app.platform_context_backend_pid', true), '');
            v_transaction_id text := COALESCE(current_setting('app.platform_context_transaction_id', true), '');
            v_signature text := COALESCE(current_setting('app.platform_context_signature', true), '');
            v_secret text;
            v_expected text;
        BEGIN
            IF p_claim <> 'user_id'
               OR v_nonce !~ '^[A-Za-z0-9_-]{{16,128}}$'
               OR v_backend_pid IS DISTINCT FROM pg_backend_pid()::text
               OR v_transaction_id IS DISTINCT FROM pg_current_xact_id_if_assigned()::text
               OR v_signature !~ '^[0-9a-f]{{64}}$' THEN
                RETURN NULL;
            END IF;
            SELECT secret INTO v_secret
              FROM gymos_private.security_keys
             WHERE key_name = 'application_signing_v1';
            IF v_secret IS NULL THEN
                RETURN NULL;
            END IF;
            v_expected := encode(
                {hmac_call}(
                    convert_to(
                        'platform-v1|' || v_user_id || '|' || v_backend_pid || '|' ||
                        v_transaction_id || '|' || v_nonce,
                        'UTF8'
                    ),
                    convert_to(v_secret, 'UTF8'),
                    'sha256'
                ),
                'hex'
            );
            IF v_expected IS DISTINCT FROM v_signature THEN
                RETURN NULL;
            END IF;
            RETURN v_user_id;
        END
        $function$
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION gymos_private.registration_claim(p_claim text)
        RETURNS text
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $function$
        DECLARE
            v_gym_id text := COALESCE(current_setting('app.registration_gym_id', true), '');
            v_user_id text := COALESCE(current_setting('app.registration_user_id', true), '');
            v_nonce text := COALESCE(current_setting('app.registration_context_nonce', true), '');
            v_backend_pid text := COALESCE(current_setting('app.registration_context_backend_pid', true), '');
            v_transaction_id text := COALESCE(current_setting('app.registration_context_transaction_id', true), '');
            v_signature text := COALESCE(current_setting('app.registration_context_signature', true), '');
            v_secret text;
            v_expected text;
        BEGIN
            IF p_claim NOT IN ('gym_id', 'user_id')
               OR current_setting('app.platform_registration', true) IS DISTINCT FROM 'true'
               OR v_nonce !~ '^[A-Za-z0-9_-]{{16,128}}$'
               OR v_backend_pid IS DISTINCT FROM pg_backend_pid()::text
               OR v_transaction_id IS DISTINCT FROM pg_current_xact_id_if_assigned()::text
               OR v_signature !~ '^[0-9a-f]{{64}}$' THEN
                RETURN NULL;
            END IF;
            SELECT secret INTO v_secret
              FROM gymos_private.security_keys
             WHERE key_name = 'application_signing_v1';
            IF v_secret IS NULL THEN
                RETURN NULL;
            END IF;
            v_expected := encode(
                {hmac_call}(
                    convert_to(
                        'platform-registration-v1|' || v_gym_id || '|' || v_user_id || '|' ||
                        v_backend_pid || '|' || v_transaction_id || '|' || v_nonce,
                        'UTF8'
                    ),
                    convert_to(v_secret, 'UTF8'),
                    'sha256'
                ),
                'hex'
            );
            IF v_expected IS DISTINCT FROM v_signature THEN
                RETURN NULL;
            END IF;
            RETURN CASE p_claim
                WHEN 'gym_id' THEN v_gym_id
                WHEN 'user_id' THEN v_user_id
                ELSE NULL
            END;
        END
        $function$
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION gymos_private.lookup_login_account(
            p_email text,
            p_nonce text,
            p_backend_pid integer,
            p_transaction_id text,
            p_signature text
        )
        RETURNS TABLE (
            user_id uuid,
            hashed_password text,
            is_active boolean,
            is_super_admin boolean,
            gym_id uuid,
            gym_role text,
            gym_user_active boolean,
            gym_active boolean
        )
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $function$
        DECLARE
            v_email text := lower(btrim(p_email));
            v_secret text;
            v_expected text;
        BEGIN
            IF v_email = '' OR p_nonce !~ '^[A-Za-z0-9_-]{{16,128}}$'
               OR p_backend_pid IS DISTINCT FROM pg_backend_pid()
               OR p_transaction_id IS DISTINCT FROM pg_current_xact_id_if_assigned()::text
               OR p_signature !~ '^[0-9a-f]{{64}}$' THEN
                RETURN;
            END IF;
            SELECT secret INTO v_secret
              FROM gymos_private.security_keys
             WHERE key_name = 'application_signing_v1';
            IF v_secret IS NULL THEN
                RETURN;
            END IF;
            v_expected := encode(
                {hmac_call}(
                    convert_to(
                        'auth-v1|' || encode(convert_to(v_email, 'UTF8'), 'hex') ||
                        '|' || p_nonce || '|' || p_backend_pid::text || '|' ||
                        p_transaction_id,
                        'UTF8'
                    ),
                    convert_to(v_secret, 'UTF8'),
                    'sha256'
                ),
                'hex'
            );
            IF v_expected IS DISTINCT FROM p_signature THEN
                RETURN;
            END IF;
            RETURN QUERY
                SELECT u.id, u.hashed_password::text, u.is_active, u.is_super_admin,
                       selected_membership.gym_id,
                       selected_membership.role::text,
                       selected_membership.gym_user_active,
                       selected_membership.gym_active
                  FROM public.users AS u
                  LEFT JOIN LATERAL (
                      SELECT gu.gym_id, gu.role, gu.is_active AS gym_user_active,
                             g.is_active AS gym_active
                        FROM public.gym_users AS gu
                        JOIN public.gyms AS g ON g.id = gu.gym_id
                       WHERE gu.user_id = u.id
                       ORDER BY gu.created_at ASC
                       LIMIT 1
                  ) AS selected_membership ON true
                 WHERE lower(u.email) = v_email
                 ORDER BY u.created_at ASC, u.id ASC
                 LIMIT 1;
        END
        $function$
        """
    )
    for signature in (
        'gymos_private.tenant_claim(text)',
        'gymos_private.platform_claim(text)',
        'gymos_private.registration_claim(text)',
        'gymos_private.lookup_login_account(text, text, integer, text, text)',
    ):
        op.execute(f'ALTER FUNCTION {signature} OWNER TO gymos_security_definer')
        op.execute(f'REVOKE ALL ON FUNCTION {signature} FROM PUBLIC')
    op.execute('GRANT USAGE ON SCHEMA gymos_private TO gymos_app, gymos_platform_admin')
    op.execute(
        'GRANT EXECUTE ON FUNCTION gymos_private.tenant_claim(text) TO gymos_app'
    )
    op.execute(
        'GRANT EXECUTE ON FUNCTION gymos_private.platform_claim(text) '
        'TO gymos_platform_admin'
    )
    op.execute(
        'GRANT EXECUTE ON FUNCTION gymos_private.registration_claim(text) '
        'TO gymos_platform_admin'
    )
    op.execute(
        'GRANT EXECUTE ON FUNCTION '
        'gymos_private.lookup_login_account(text, text, integer, text, text) '
        'TO gymos_platform_admin'
    )
    op.execute('GRANT USAGE ON SCHEMA public TO gymos_security_definer')
    op.execute(f'GRANT USAGE ON SCHEMA {quote(hmac_schema)} TO gymos_security_definer')
    op.execute(
        f'GRANT EXECUTE ON FUNCTION {hmac_call}(bytea, bytea, text) '
        'TO gymos_security_definer'
    )
    op.execute(
        'GRANT SELECT ON TABLE public.users, public.gyms, public.gym_users '
        'TO gymos_security_definer'
    )
    op.execute(
        'GRANT SELECT ON TABLE gymos_private.security_keys TO gymos_security_definer'
    )


def _create_tenant_table_policies(table_name: str, gym_expression: str) -> None:
    """Apply a restrictive tenant fence plus explicit app operations."""
    predicate = f'(gym_id = {gym_expression})'
    op.execute(
        f"""
        CREATE POLICY {table_name}_gym_guard ON public.{table_name}
        AS RESTRICTIVE FOR ALL TO PUBLIC
        USING {predicate}
        WITH CHECK {predicate}
        """
    )
    op.execute(
        f"""
        CREATE POLICY {table_name}_app_select ON public.{table_name}
        AS PERMISSIVE FOR SELECT TO gymos_app
        USING (true)
        """
    )
    op.execute(
        f"""
        CREATE POLICY {table_name}_app_insert ON public.{table_name}
        AS PERMISSIVE FOR INSERT TO gymos_app
        WITH CHECK (true)
        """
    )
    if table_name != 'audit_logs':
        op.execute(
            f"""
            CREATE POLICY {table_name}_app_update ON public.{table_name}
            AS PERMISSIVE FOR UPDATE TO gymos_app
            USING (true)
            WITH CHECK (true)
            """
        )


def _create_core_table_policies(gym_expression: str) -> None:
    """Keep gym and platform policies on disjoint non-login group roles."""
    op.execute(
        f"""
        CREATE POLICY gyms_gym_guard ON public.gyms
        AS RESTRICTIVE FOR ALL TO gymos_app
        USING (id = {gym_expression})
        WITH CHECK (id = {gym_expression})
        """
    )
    op.execute(
        """
        CREATE POLICY gyms_app_select ON public.gyms
        AS PERMISSIVE FOR SELECT TO gymos_app USING (true)
        """
    )
    op.execute(
        """
        CREATE POLICY gyms_app_update ON public.gyms
        AS PERMISSIVE FOR UPDATE TO gymos_app
        USING (true) WITH CHECK (true)
        """
    )
    verified_platform_admin = """EXISTS (
        SELECT 1 FROM public.users AS platform_user
        WHERE platform_user.id =
            (SELECT NULLIF(gymos_private.platform_claim('user_id'), '')::uuid)
          AND platform_user.is_active = true
          AND platform_user.is_super_admin = true
    )"""
    op.execute(
        f"""
        CREATE POLICY gyms_platform_select ON public.gyms
        AS PERMISSIVE FOR SELECT TO gymos_platform_admin
        USING (
            {verified_platform_admin}
            OR (
                current_setting('app.platform_registration', true) = 'true'
                AND id = (SELECT NULLIF(gymos_private.registration_claim('gym_id'), '')::uuid)
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY gyms_platform_insert ON public.gyms
        AS PERMISSIVE FOR INSERT TO gymos_platform_admin
        WITH CHECK (
            current_setting('app.platform_registration', true) = 'true'
            AND id = (SELECT NULLIF(gymos_private.registration_claim('gym_id'), '')::uuid)
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY gyms_platform_update ON public.gyms
        AS PERMISSIVE FOR UPDATE TO gymos_platform_admin
        USING ({verified_platform_admin})
        WITH CHECK ({verified_platform_admin})
        """
    )

    op.execute(
        f"""
        CREATE POLICY gym_users_gym_guard ON public.gym_users
        AS RESTRICTIVE FOR ALL TO gymos_app
        USING (gym_id = {gym_expression})
        WITH CHECK (gym_id = {gym_expression})
        """
    )
    for command, clause in (
        ('SELECT', 'USING (true)'),
        ('INSERT', 'WITH CHECK (true)'),
        ('UPDATE', 'USING (true) WITH CHECK (true)'),
    ):
        op.execute(
            f"""
            CREATE POLICY gym_users_app_{command.lower()} ON public.gym_users
            AS PERMISSIVE FOR {command} TO gymos_app
            {clause}
            """
        )
    op.execute(
        """
        CREATE POLICY gym_users_app_insert_role_guard ON public.gym_users
        AS RESTRICTIVE FOR INSERT TO gymos_app
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) = 'owner'
            AND role IN ('manager', 'receptionist')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY gym_users_app_update_role_guard ON public.gym_users
        AS RESTRICTIVE FOR UPDATE TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) = 'owner'
            AND role IN ('manager', 'receptionist')
        )
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) = 'owner'
            AND role IN ('manager', 'receptionist')
        )
        """
    )

    current_user_id = _current_user_expression()
    creating_user_id = _creating_user_expression()
    gym_membership = f"""EXISTS (
        SELECT 1
        FROM public.gym_users AS gu
        WHERE gu.user_id = users.id
          AND gu.gym_id = {gym_expression}
    )"""
    visible_user = (
        f'(id = {current_user_id} OR id = {creating_user_id} OR {gym_membership})'
    )
    actor_is_member = f"(is_super_admin = false AND {gym_membership})"

    op.execute(
        f"""
        CREATE POLICY users_gym_select_guard ON public.users
        AS RESTRICTIVE FOR SELECT TO gymos_app
        USING {visible_user}
        """
    )
    op.execute(
        f"""
        CREATE POLICY users_gym_insert_guard ON public.users
        AS RESTRICTIVE FOR INSERT TO gymos_app
        WITH CHECK (
            is_super_admin = false
            AND id = {creating_user_id}
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY users_gym_update_guard ON public.users
        AS RESTRICTIVE FOR UPDATE TO gymos_app
        USING {actor_is_member}
        WITH CHECK {actor_is_member}
        """
    )
    op.execute(
        f"""
        CREATE POLICY users_platform_select_guard ON public.users
        AS RESTRICTIVE FOR SELECT TO gymos_platform_admin
        USING (
            id = (SELECT NULLIF(gymos_private.platform_claim('user_id'), '')::uuid)
            AND is_active = true
            AND is_super_admin = true
            OR (
                current_setting('app.platform_registration', true) = 'true'
                AND id = (SELECT NULLIF(gymos_private.registration_claim('user_id'), '')::uuid)
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY users_platform_insert ON public.users
        AS PERMISSIVE FOR INSERT TO gymos_platform_admin
        WITH CHECK (
            current_setting('app.platform_registration', true) = 'true'
            AND is_super_admin = false
            AND id = (SELECT NULLIF(gymos_private.registration_claim('user_id'), '')::uuid)
        )
        """
    )
    for command, clause in (
        ('SELECT', 'USING (true)'),
        ('INSERT', 'WITH CHECK (true)'),
        ('UPDATE', 'USING (true) WITH CHECK (true)'),
    ):
        op.execute(
            f"""
            CREATE POLICY users_app_{command.lower()} ON public.users
            AS PERMISSIVE FOR {command} TO gymos_app
            {clause}
            """
        )
    op.execute(
        """
        CREATE POLICY users_platform_select ON public.users
        AS PERMISSIVE FOR SELECT TO gymos_platform_admin USING (true)
        """
    )

    op.execute(
        """
        CREATE POLICY gym_users_platform_select ON public.gym_users
        AS PERMISSIVE FOR SELECT TO gymos_platform_admin
        USING (
            (
                current_setting('app.platform_registration', true) = 'true'
                AND gym_id = (SELECT NULLIF(gymos_private.registration_claim('gym_id'), '')::uuid)
                AND user_id = (SELECT NULLIF(gymos_private.registration_claim('user_id'), '')::uuid)
            ) OR EXISTS (
                SELECT 1 FROM public.users AS platform_user
                WHERE platform_user.id =
                    (SELECT NULLIF(gymos_private.platform_claim('user_id'), '')::uuid)
                  AND platform_user.is_active = true
                  AND platform_user.is_super_admin = true
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY gym_users_platform_insert ON public.gym_users
        AS PERMISSIVE FOR INSERT TO gymos_platform_admin
        WITH CHECK (
            current_setting('app.platform_registration', true) = 'true'
            AND role = 'owner'
            AND gym_id = (SELECT NULLIF(gymos_private.registration_claim('gym_id'), '')::uuid)
            AND user_id = (SELECT NULLIF(gymos_private.registration_claim('user_id'), '')::uuid)
        )
        """
    )


def _assert_canonical_policies() -> None:
    """Fail if the installed policy names, commands, modes, or roles drift."""
    expected = []
    for table_name in TENANT_TABLES:
        expected.extend(
            [
                (table_name, f'{table_name}_gym_guard', 'ALL', 'RESTRICTIVE', 'public'),
                (table_name, f'{table_name}_app_select', 'SELECT', 'PERMISSIVE', 'gymos_app'),
                (table_name, f'{table_name}_app_insert', 'INSERT', 'PERMISSIVE', 'gymos_app'),
            ]
        )
        if table_name != 'audit_logs':
            expected.append(
                (table_name, f'{table_name}_app_update', 'UPDATE', 'PERMISSIVE', 'gymos_app')
            )

    expected.extend(
        [
            ('gyms', 'gyms_gym_guard', 'ALL', 'RESTRICTIVE', 'gymos_app'),
            ('gyms', 'gyms_app_select', 'SELECT', 'PERMISSIVE', 'gymos_app'),
            ('gyms', 'gyms_app_update', 'UPDATE', 'PERMISSIVE', 'gymos_app'),
            ('gyms', 'gyms_platform_select', 'SELECT', 'PERMISSIVE', 'gymos_platform_admin'),
            ('gyms', 'gyms_platform_insert', 'INSERT', 'PERMISSIVE', 'gymos_platform_admin'),
            ('gyms', 'gyms_platform_update', 'UPDATE', 'PERMISSIVE', 'gymos_platform_admin'),
            ('gym_users', 'gym_users_gym_guard', 'ALL', 'RESTRICTIVE', 'gymos_app'),
            ('gym_users', 'gym_users_app_insert_role_guard', 'INSERT', 'RESTRICTIVE', 'gymos_app'),
            ('gym_users', 'gym_users_app_update_role_guard', 'UPDATE', 'RESTRICTIVE', 'gymos_app'),
            ('gym_users', 'gym_users_platform_select', 'SELECT', 'PERMISSIVE', 'gymos_platform_admin'),
            ('gym_users', 'gym_users_platform_insert', 'INSERT', 'PERMISSIVE', 'gymos_platform_admin'),
            ('users', 'users_gym_select_guard', 'SELECT', 'RESTRICTIVE', 'gymos_app'),
            ('users', 'users_gym_insert_guard', 'INSERT', 'RESTRICTIVE', 'gymos_app'),
            ('users', 'users_gym_update_guard', 'UPDATE', 'RESTRICTIVE', 'gymos_app'),
            ('users', 'users_platform_select_guard', 'SELECT', 'RESTRICTIVE', 'gymos_platform_admin'),
            ('users', 'users_platform_insert', 'INSERT', 'PERMISSIVE', 'gymos_platform_admin'),
            ('users', 'users_platform_select', 'SELECT', 'PERMISSIVE', 'gymos_platform_admin'),
        ]
    )
    expected.extend(
        (table_name, f'{table_name}_app_{command}', command.upper(), 'PERMISSIVE', 'gymos_app')
        for table_name in ('gym_users', 'users')
        for command in ('select', 'insert', 'update')
    )

    expected_values = ',\n'.join(
        "('%s', '%s', '%s', '%s', '%s')" % row
        for row in expected
    )
    policy_tables = ', '.join(f"'{name}'" for name in POLICY_TABLES)
    op.execute(
        f"""
        DO $$
        DECLARE
            invalid_policy record;
        BEGIN
            FOR invalid_policy IN
                WITH expected(table_name, policy_name, command, permissive, target_role) AS (
                    VALUES {expected_values}
                )
                SELECT e.table_name, e.policy_name
                FROM expected AS e
                LEFT JOIN pg_policies AS p
                  ON p.schemaname = 'public'
                 AND p.tablename = e.table_name
                 AND p.policyname = e.policy_name
                WHERE p.policyname IS NULL
                   OR p.cmd <> e.command
                   OR p.permissive <> e.permissive
                   OR p.roles <> ARRAY[e.target_role]::name[]
            LOOP
                RAISE EXCEPTION
                    'GymOS RLS policy definition mismatch: %.%',
                    invalid_policy.table_name,
                    invalid_policy.policy_name;
            END LOOP;

            IF EXISTS (
                SELECT 1
                FROM pg_policies AS p
                WHERE p.schemaname = 'public'
                  AND p.tablename = ANY(ARRAY[{policy_tables}]::text[])
                  AND NOT EXISTS (
                      SELECT 1
                      FROM (VALUES {expected_values}) AS e(
                          table_name, policy_name, command, permissive, target_role
                      )
                      WHERE e.table_name = p.tablename
                        AND e.policy_name = p.policyname
                  )
            ) THEN
                RAISE EXCEPTION 'Unexpected GymOS RLS policy remains after reconciliation';
            END IF;

            -- The exact expressions are created above from fixed migration
            -- predicates. Check their required context/shape in the catalog as
            -- well, so a same-name but weakened policy cannot pass validation.
            IF EXISTS (
                SELECT 1
                FROM pg_policies AS p
                WHERE p.schemaname = 'public'
                  AND p.tablename = ANY(ARRAY[{policy_tables}]::text[])
                  AND (
                      (
                          p.policyname LIKE '%_gym_guard'
                          AND (
                              COALESCE(p.qual, '') NOT LIKE '%tenant_claim%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%tenant_claim%'
                              OR (
                                  p.tablename = 'gyms'
                                  AND (
                                      COALESCE(p.qual, '') NOT LIKE '%id =%'
                                      OR COALESCE(p.with_check, '') NOT LIKE '%id =%'
                                  )
                              )
                              OR (
                                  p.tablename <> 'gyms'
                                  AND (
                                      COALESCE(p.qual, '') NOT LIKE '%gym_id%'
                                      OR COALESCE(p.with_check, '') NOT LIKE '%gym_id%'
                                  )
                              )
                              OR COALESCE(p.qual, '') ~* '\\mOR\\M'
                              OR COALESCE(p.with_check, '') ~* '\\mOR\\M'
                          )
                      )
                      OR (
                          p.policyname = 'users_gym_select_guard'
                          AND (
                              COALESCE(p.qual, '') NOT LIKE '%tenant_claim%user_id%'
                              OR COALESCE(p.qual, '') NOT LIKE '%tenant_claim%creating_user_id%'
                              OR COALESCE(p.qual, '') NOT LIKE '%tenant_claim%gym_id%'
                              OR p.with_check IS NOT NULL
                          )
                      )
                      OR (
                          p.policyname = 'users_gym_insert_guard'
                          AND (
                              p.qual IS NOT NULL
                              OR COALESCE(p.with_check, '') NOT LIKE '%tenant_claim%creating_user_id%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%is_super_admin%'
                          )
                      )
                      OR (
                          p.policyname = 'users_gym_update_guard'
                          AND (
                              COALESCE(p.qual, '') NOT LIKE '%tenant_claim%gym_id%'
                              OR COALESCE(p.qual, '') NOT LIKE '%is_super_admin%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%tenant_claim%gym_id%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%is_super_admin%'
                          )
                      )
                      OR (
                          p.policyname = 'users_platform_select_guard'
                          AND (
                              COALESCE(p.qual, '') NOT LIKE '%platform_claim%user_id%'
                              OR COALESCE(p.qual, '') NOT LIKE '%registration_claim%user_id%'
                              OR COALESCE(p.qual, '') NOT LIKE '%is_super_admin%'
                              OR p.with_check IS NOT NULL
                          )
                      )
                      OR (
                          p.policyname = 'users_platform_insert'
                          AND (
                              p.qual IS NOT NULL
                              OR COALESCE(p.with_check, '') NOT LIKE '%app.platform_registration%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%is_super_admin%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%registration_claim%user_id%'
                          )
                      )
                      OR (
                          p.policyname = 'gyms_platform_select'
                          AND (
                              COALESCE(p.qual, '') NOT LIKE '%platform_claim%user_id%'
                              OR COALESCE(p.qual, '') NOT LIKE '%registration_claim%gym_id%'
                              OR p.with_check IS NOT NULL
                          )
                      )
                      OR (
                          p.policyname = 'gyms_platform_insert'
                          AND (
                              p.qual IS NOT NULL
                              OR COALESCE(p.with_check, '') NOT LIKE '%app.platform_registration%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%registration_claim%gym_id%'
                          )
                      )
                      OR (
                          p.policyname = 'gyms_platform_update'
                          AND (
                              COALESCE(p.qual, '') NOT LIKE '%platform_claim%user_id%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%platform_claim%user_id%'
                          )
                      )
                      OR (
                          p.policyname = 'gym_users_platform_select'
                          AND (
                              COALESCE(p.qual, '') NOT LIKE '%platform_claim%user_id%'
                              OR COALESCE(p.qual, '') NOT LIKE '%registration_claim%user_id%'
                              OR COALESCE(p.qual, '') NOT LIKE '%registration_claim%gym_id%'
                              OR p.with_check IS NOT NULL
                          )
                      )
                      OR (
                          p.policyname = 'gym_users_platform_insert'
                          AND (
                              p.qual IS NOT NULL
                              OR COALESCE(p.with_check, '') NOT LIKE '%app.platform_registration%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%owner%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%registration_claim%gym_id%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%registration_claim%user_id%'
                          )
                      )
                      OR (
                          p.policyname = 'gym_users_app_insert_role_guard'
                          AND (
                              COALESCE(p.with_check, '') NOT LIKE '%tenant_claim%user_role%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%owner%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%manager%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%receptionist%'
                              OR p.qual IS NOT NULL
                          )
                      )
                      OR (
                          p.policyname = 'gym_users_app_update_role_guard'
                          AND (
                              COALESCE(p.qual, '') NOT LIKE '%tenant_claim%user_role%'
                              OR COALESCE(p.qual, '') NOT LIKE '%owner%'
                              OR COALESCE(p.qual, '') NOT LIKE '%manager%'
                              OR COALESCE(p.qual, '') NOT LIKE '%receptionist%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%tenant_claim%user_role%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%owner%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%manager%'
                              OR COALESCE(p.with_check, '') NOT LIKE '%receptionist%'
                          )
                      )
                      OR (
                          p.policyname LIKE '%_app_select'
                          AND (COALESCE(p.qual, '') <> 'true' OR p.with_check IS NOT NULL)
                      )
                      OR (
                          p.policyname LIKE '%_app_insert'
                          AND (p.qual IS NOT NULL OR COALESCE(p.with_check, '') <> 'true')
                      )
                      OR (
                          p.policyname LIKE '%_app_update'
                          AND (
                              COALESCE(p.qual, '') <> 'true'
                              OR COALESCE(p.with_check, '') <> 'true'
                          )
                      )
                      OR (
                          p.policyname = 'users_platform_select'
                          AND (COALESCE(p.qual, '') <> 'true' OR p.with_check IS NOT NULL)
                      )
                  )
            ) THEN
                RAISE EXCEPTION 'GymOS RLS USING/WITH CHECK expression mismatch';
            END IF;
        END $$;
        """
    )


def _add_same_gym_constraints() -> None:
    """Make cross-gym member, plan, membership, and expense actors impossible."""
    op.create_unique_constraint(
        'uq_members_gym_id_id', 'members', ['gym_id', 'id']
    )
    op.create_unique_constraint(
        'uq_membership_plans_gym_id_id', 'membership_plans', ['gym_id', 'id']
    )
    op.create_unique_constraint(
        'uq_member_memberships_gym_id_id', 'member_memberships', ['gym_id', 'id']
    )
    op.create_unique_constraint(
        'uq_member_memberships_gym_member_id',
        'member_memberships',
        ['gym_id', 'member_id', 'id'],
    )

    op.create_foreign_key(
        'fk_member_memberships_gym_member',
        'member_memberships',
        'members',
        ['gym_id', 'member_id'],
        ['gym_id', 'id'],
    )
    op.create_foreign_key(
        'fk_member_memberships_gym_plan',
        'member_memberships',
        'membership_plans',
        ['gym_id', 'plan_id'],
        ['gym_id', 'id'],
    )
    op.create_foreign_key(
        'fk_payments_gym_member',
        'payments',
        'members',
        ['gym_id', 'member_id'],
        ['gym_id', 'id'],
    )
    op.create_foreign_key(
        'fk_payments_gym_membership',
        'payments',
        'member_memberships',
        ['gym_id', 'member_id', 'membership_id'],
        ['gym_id', 'member_id', 'id'],
    )
    op.create_foreign_key(
        'fk_attendance_gym_member',
        'attendance',
        'members',
        ['gym_id', 'member_id'],
        ['gym_id', 'id'],
    )

    for actor_column in ('created_by', 'approved_by', 'deleted_by'):
        op.create_foreign_key(
            f'fk_expenses_gym_{actor_column}',
            'expenses',
            'gym_users',
            ['gym_id', actor_column],
            ['gym_id', 'user_id'],
        )


def upgrade() -> None:
    """Install fail-closed tenant isolation and least-privilege app access."""
    # Reject unexpected membership chains before touching role attributes or
    # grants. The catalog check inspects both granted-role and grantee sides.
    _assert_role_memberships(granted=False)

    # Role hardening may need to clear SUPERUSER/BYPASSRLS and touches every
    # table, grant, and policy below. Fail before any data/security DDL unless
    # the executor has the required superuser authority.
    op.execute(
        """
        DO $$
        DECLARE
            current_role_is_superuser boolean;
            migration_login_oid oid;
            app_role_oid oid;
            runtime_role_oid oid;
            platform_role_oid oid;
            platform_login_oid oid;
            security_role_oid oid;
            expected_table_count integer;
        BEGIN
            SELECT r.rolsuper
              INTO current_role_is_superuser
              FROM pg_roles AS r
             WHERE r.rolname = current_user;

            IF current_user <> 'gymos_migrator'
               OR NOT COALESCE(current_role_is_superuser, false) THEN
                RAISE EXCEPTION
                    'C3 must run only as the approved gymos_migrator superuser';
            END IF;
            SELECT oid INTO migration_login_oid
              FROM pg_roles
             WHERE rolname = 'gymos_migrator'
               AND rolcanlogin
               AND rolsuper
               AND rolbypassrls
               AND NOT rolinherit;
            IF migration_login_oid IS NULL THEN
                RAISE EXCEPTION
                    'gymos_migrator must be the explicitly approved LOGIN superuser with BYPASSRLS and NOINHERIT';
            END IF;
            IF EXISTS (
                SELECT 1 FROM pg_roles
                 WHERE oid = migration_login_oid
                   AND (rolcreatedb OR rolcreaterole OR rolreplication)
            ) THEN
                RAISE EXCEPTION
                    'gymos_migrator must not have explicit database, role, or replication attributes';
            END IF;
            IF EXISTS (
                SELECT 1 FROM pg_auth_members
                 WHERE member = migration_login_oid OR roleid = migration_login_oid
            ) THEN
                RAISE EXCEPTION 'gymos_migrator must not participate in role memberships';
            END IF;

            SELECT oid INTO runtime_role_oid
              FROM pg_roles WHERE rolname = 'gymos_runtime'
               AND rolcanlogin AND NOT rolsuper AND NOT rolbypassrls
               AND NOT rolinherit AND NOT rolcreatedb AND NOT rolcreaterole
               AND NOT rolreplication;
            IF runtime_role_oid IS NULL THEN
                RAISE EXCEPTION
                    'Pre-provision gymos_runtime as LOGIN, NOSUPERUSER, NOBYPASSRLS, NOINHERIT with no administrative attributes';
            END IF;
            SELECT oid INTO platform_login_oid
              FROM pg_roles WHERE rolname = 'gymos_platform_runtime'
               AND rolcanlogin AND NOT rolsuper AND NOT rolbypassrls
               AND NOT rolinherit AND NOT rolcreatedb AND NOT rolcreaterole
               AND NOT rolreplication;
            IF platform_login_oid IS NULL THEN
                RAISE EXCEPTION
                    'Pre-provision gymos_platform_runtime as a non-privileged LOGIN with NOINHERIT';
            END IF;

            SELECT count(*)
              INTO expected_table_count
              FROM pg_class AS c
              JOIN pg_namespace AS n ON n.oid = c.relnamespace
             WHERE n.nspname = 'public'
               AND c.relname = ANY(ARRAY[
                   'alembic_version', 'gyms', 'users', 'gym_users',
                   'attendance', 'audit_logs', 'expenses',
                   'member_memberships', 'members', 'membership_plans',
                   'notifications', 'payments'
               ]::text[])
               AND c.relkind IN ('r', 'p');
            IF expected_table_count <> 12 THEN
                RAISE EXCEPTION
                    'C3 expected all 12 GymOS tables in public; found %',
                    expected_table_count;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gymos_app') THEN
                CREATE ROLE gymos_app
                    NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT
                    NOCREATEDB NOCREATEROLE NOREPLICATION;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gymos_platform_admin') THEN
                CREATE ROLE gymos_platform_admin
                    NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT
                    NOCREATEDB NOCREATEROLE NOREPLICATION;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gymos_security_definer') THEN
                CREATE ROLE gymos_security_definer
                    NOLOGIN NOSUPERUSER BYPASSRLS NOINHERIT
                    NOCREATEDB NOCREATEROLE NOREPLICATION;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_roles
                 WHERE rolname = 'gymos_security_definer'
                   AND NOT rolcanlogin AND NOT rolsuper AND rolbypassrls
                   AND NOT rolinherit AND NOT rolcreatedb AND NOT rolcreaterole
                   AND NOT rolreplication
            ) THEN
                RAISE EXCEPTION 'gymos_security_definer role attributes are unsafe';
            END IF;

            SELECT oid
              INTO app_role_oid
              FROM pg_roles
             WHERE rolname = 'gymos_app';
            SELECT oid INTO platform_role_oid
              FROM pg_roles WHERE rolname = 'gymos_platform_admin';
            SELECT oid INTO security_role_oid
              FROM pg_roles WHERE rolname = 'gymos_security_definer';

            IF EXISTS (
                SELECT 1
                  FROM pg_class AS c
                  JOIN pg_namespace AS n ON n.oid = c.relnamespace
                 WHERE n.nspname = 'public'
                   AND c.relname = ANY(ARRAY[
                       'alembic_version', 'gyms', 'users', 'gym_users',
                       'attendance', 'audit_logs', 'expenses',
                       'member_memberships', 'members', 'membership_plans',
                       'notifications', 'payments'
                   ]::text[])
                   AND c.relowner IN (
                       app_role_oid, runtime_role_oid,
                        platform_role_oid, platform_login_oid, security_role_oid
                   )
            ) THEN
                RAISE EXCEPTION
                    'A runtime or platform role owns a GymOS table; ownership must remain administrative';
            END IF;
            IF EXISTS (
                SELECT 1
                  FROM pg_namespace
                 WHERE nspname = 'public'
                   AND nspowner IN (
                       app_role_oid, runtime_role_oid,
                    platform_role_oid, platform_login_oid, security_role_oid
                   )
            ) THEN
                RAISE EXCEPTION 'A runtime or platform role owns schema public';
            END IF;
            IF EXISTS (
                SELECT 1
                  FROM pg_database
                 WHERE datname = current_database()
                   AND datdba IN (
                       app_role_oid, runtime_role_oid,
                    platform_role_oid, platform_login_oid, security_role_oid
                   )
            ) OR EXISTS (
                SELECT 1
                  FROM pg_namespace
                 WHERE nspname <> 'information_schema'
                   AND left(nspname, 3) <> 'pg_'
                   AND nspowner IN (
                       app_role_oid, runtime_role_oid,
                    platform_role_oid, platform_login_oid, security_role_oid
                   )
            ) OR EXISTS (
                SELECT 1
                  FROM pg_class AS c
                  JOIN pg_namespace AS n ON n.oid = c.relnamespace
                 WHERE n.nspname <> 'information_schema'
                   AND left(n.nspname, 3) <> 'pg_'
                   AND c.relowner IN (
                       app_role_oid, runtime_role_oid,
                        platform_role_oid, platform_login_oid, security_role_oid
                   )
            ) OR EXISTS (
                SELECT 1
                  FROM pg_proc AS p
                  JOIN pg_namespace AS n ON n.oid = p.pronamespace
                 WHERE n.nspname <> 'information_schema'
                   AND left(n.nspname, 3) <> 'pg_'
                   AND p.proowner IN (
                       app_role_oid, runtime_role_oid,
                        platform_role_oid, platform_login_oid, security_role_oid
                   )
            ) THEN
                RAISE EXCEPTION
                    'A runtime or platform role owns a database, schema, relation, or function';
            END IF;

            IF EXISTS (
                SELECT 1
                  FROM pg_default_acl AS d
                  CROSS JOIN LATERAL aclexplode(d.defaclacl) AS acl
                 WHERE acl.grantee IN (
                     app_role_oid, runtime_role_oid,
                      platform_role_oid, platform_login_oid, security_role_oid
                 )
            ) THEN
                RAISE EXCEPTION 'A runtime or platform role has default privileges';
            END IF;

            ALTER ROLE gymos_app
                NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT
                NOCREATEDB NOCREATEROLE NOREPLICATION;
            IF EXISTS (
                SELECT 1
                  FROM pg_roles
                 WHERE rolname = 'gymos_app'
                   AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolinherit
                        OR rolcreatedb OR rolcreaterole OR rolreplication)
            ) THEN
                RAISE EXCEPTION 'gymos_app role attributes did not harden as required';
            END IF;
            ALTER ROLE gymos_platform_admin
                NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT
                NOCREATEDB NOCREATEROLE NOREPLICATION;
            IF EXISTS (
                SELECT 1 FROM pg_roles WHERE rolname = 'gymos_platform_admin'
                  AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolinherit
                       OR rolcreatedb OR rolcreaterole OR rolreplication)
            ) THEN
                RAISE EXCEPTION 'gymos_platform_admin role attributes did not harden';
            END IF;
        END $$;
        """
    )
    _assert_role_memberships(granted=False)
    _install_signed_context_functions()

    _add_same_gym_constraints()

    op.execute(
        """
        DO $$
        BEGIN
            EXECUTE format(
                'GRANT CONNECT ON DATABASE %I TO gymos_runtime',
                current_database()
            );
            EXECUTE format(
                'GRANT CONNECT ON DATABASE %I TO gymos_platform_runtime',
                current_database()
            );
        END $$;
        """
    )

    # Grant each no-login group only to its pre-provisioned login. This is the
    # correct pg_auth_members direction: roleid=group, member=login.
    op.execute(
        'GRANT gymos_app TO gymos_runtime WITH INHERIT FALSE, SET TRUE'
    )
    op.execute(
        'GRANT gymos_platform_admin TO gymos_platform_runtime '
        'WITH INHERIT FALSE, SET TRUE'
    )
    _assert_role_memberships(granted=True)

    # gymos_app is a public-schema application role. Remove any stale direct
    # grants on other user schemas/objects rather than carrying unknown access
    # forward. The source-reviewed FastAPI models use only the public schema.
    op.execute(
        """
        DO $$
        DECLARE
            schema_name text;
        BEGIN
            FOR schema_name IN
                SELECT nspname
                FROM pg_namespace
                WHERE nspname <> 'information_schema'
                  AND left(nspname, 3) <> 'pg_'
            LOOP
                EXECUTE format('REVOKE ALL PRIVILEGES ON SCHEMA %I FROM gymos_app', schema_name);
                EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM gymos_app', schema_name);
                EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA %I FROM gymos_app', schema_name);
                EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA %I FROM gymos_app', schema_name);
                EXECUTE format('REVOKE ALL PRIVILEGES ON SCHEMA %I FROM gymos_platform_admin', schema_name);
                EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM gymos_platform_admin', schema_name);
                EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA %I FROM gymos_platform_admin', schema_name);
                EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA %I FROM gymos_platform_admin', schema_name);
                EXECUTE format('REVOKE ALL PRIVILEGES ON SCHEMA %I FROM gymos_runtime', schema_name);
                EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM gymos_runtime', schema_name);
                EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA %I FROM gymos_runtime', schema_name);
                EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA %I FROM gymos_runtime', schema_name);
                EXECUTE format('REVOKE ALL PRIVILEGES ON SCHEMA %I FROM gymos_platform_runtime', schema_name);
                EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM gymos_platform_runtime', schema_name);
                EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA %I FROM gymos_platform_runtime', schema_name);
                EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA %I FROM gymos_platform_runtime', schema_name);
                EXECUTE format('REVOKE ALL PRIVILEGES ON SCHEMA %I FROM gymos_security_definer', schema_name);
                EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM gymos_security_definer', schema_name);
                EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA %I FROM gymos_security_definer', schema_name);
                EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA %I FROM gymos_security_definer', schema_name);
            END LOOP;
        END $$;
        """
    )

    # Remove schema creation from application/public roles; preserve any
    # explicit Supabase service_role administration as a managed role.
    op.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
    op.execute('GRANT USAGE ON SCHEMA public TO gymos_app')
    op.execute('GRANT USAGE ON SCHEMA public TO gymos_platform_admin')
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                REVOKE CREATE ON SCHEMA public FROM anon;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE CREATE ON SCHEMA public FROM authenticated;
            END IF;
        END $$;
        """
    )

    # Strip PUBLIC and Supabase client roles from the GymOS tables. service_role
    # is intentionally not altered; it is a Supabase-managed administrative
    # role and must never be used as the FastAPI runtime connection.
    for table_name in ALL_PUBLIC_TABLES:
        op.execute(f'REVOKE ALL ON TABLE public.{table_name} FROM PUBLIC')
        op.execute(f'REVOKE ALL ON TABLE public.{table_name} FROM gymos_runtime')
        op.execute(f'REVOKE ALL ON TABLE public.{table_name} FROM gymos_platform_runtime')
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                    REVOKE ALL ON TABLE public.{table_name} FROM anon;
                END IF;
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                    REVOKE ALL ON TABLE public.{table_name} FROM authenticated;
                END IF;
            END $$;
            """
        )

    # GymOS uses UUID keys, not sequences. Remove all sequence access from the
    # client and app roles; TRUNCATE/sequence privileges are outside RLS.
    op.execute('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC')
    op.execute('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM gymos_app')
    op.execute('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM gymos_platform_admin')
    op.execute('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM gymos_runtime')
    op.execute('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM gymos_platform_runtime')
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM authenticated;
            END IF;
        END $$;
        """
    )

    # Replace all direct gymos_app table privileges, then grant only operations
    # used by the FastAPI routes. No DELETE/TRUNCATE/REFERENCES/TRIGGER grants.
    for table_name in ALL_PUBLIC_TABLES:
        op.execute(f'REVOKE ALL ON TABLE public.{table_name} FROM gymos_app')
        op.execute(f'REVOKE ALL ON TABLE public.{table_name} FROM gymos_platform_admin')
        op.execute(f'REVOKE ALL ON TABLE public.{table_name} FROM gymos_security_definer')
    op.execute(
        """
        DO $$
        DECLARE
            table_name text;
            column_name text;
            privilege_name text;
            role_name text;
        BEGIN
            -- Table-level REVOKE ALL does not remove column-level ACLs.
            -- Reconcile them on every managed table before regranting the
            -- narrowly scoped users columns below.
            FOREACH privilege_name IN ARRAY ARRAY[
                'SELECT', 'INSERT', 'UPDATE', 'REFERENCES'
            ]::text[]
            LOOP
                FOR table_name, column_name IN
                    SELECT c.relname, a.attname
                      FROM pg_class AS c
                      JOIN pg_namespace AS n ON n.oid = c.relnamespace
                      JOIN pg_attribute AS a ON a.attrelid = c.oid
                     WHERE n.nspname = 'public'
                       AND c.relname = ANY(ARRAY[
                           'alembic_version', 'gyms', 'users', 'gym_users',
                           'attendance', 'audit_logs', 'expenses',
                           'member_memberships', 'members', 'membership_plans',
                           'notifications', 'payments'
                       ]::text[])
                       AND a.attnum > 0
                       AND NOT a.attisdropped
                LOOP
                    EXECUTE format(
                        'REVOKE %s (%I) ON TABLE public.%I FROM PUBLIC',
                        privilege_name, column_name, table_name
                    );
                    FOREACH role_name IN ARRAY ARRAY[
                        'anon', 'authenticated', 'gymos_app',
                        'gymos_platform_admin', 'gymos_runtime',
                        'gymos_platform_runtime', 'gymos_security_definer'
                    ]::text[]
                    LOOP
                        IF EXISTS (
                            SELECT 1 FROM pg_roles WHERE rolname = role_name
                        ) THEN
                            EXECUTE format(
                                'REVOKE %s (%I) ON TABLE public.%I FROM %I',
                                privilege_name, column_name, table_name, role_name
                            );
                        END IF;
                    END LOOP;
                END LOOP;
            END LOOP;
        END $$;
        """
    )
    op.execute('GRANT SELECT ON TABLE public.gyms TO gymos_app')
    op.execute(
        'GRANT SELECT (id, full_name, email, is_active, is_super_admin, created_at) '
        'ON TABLE public.users TO gymos_app'
    )
    op.execute(
        'GRANT INSERT (id, full_name, email, hashed_password, is_active, '
        'is_super_admin, created_at) ON TABLE public.users TO gymos_app'
    )
    op.execute('GRANT SELECT, INSERT, UPDATE ON TABLE public.gym_users TO gymos_app')

    # Platform identity is distinct from gymos_runtime and is limited to
    # signed authentication lookup plus Super Admin administration endpoints.
    op.execute('GRANT SELECT, INSERT, UPDATE ON TABLE public.gyms TO gymos_platform_admin')
    op.execute(
        'GRANT SELECT (id, full_name, email, is_active, '
        'is_super_admin, created_at) ON TABLE public.users TO gymos_platform_admin'
    )
    op.execute(
        'GRANT INSERT (id, full_name, email, hashed_password, is_active, '
        'is_super_admin, created_at) ON TABLE public.users TO gymos_platform_admin'
    )
    op.execute('GRANT SELECT, INSERT ON TABLE public.gym_users TO gymos_platform_admin')

    for table_name in GYMOS_APP_READ_WRITE_TABLES:
        op.execute(
            f'GRANT SELECT, INSERT, UPDATE ON TABLE public.{table_name} TO gymos_app'
        )
    op.execute('GRANT SELECT, INSERT ON TABLE public.audit_logs TO gymos_app')

    _install_signed_context_functions()

    # Verify effective privileges, including any ACLs inherited through roles.
    # The role membership preflight above ensures gymos_app has no parent role;
    # these checks also guard against grants left on PUBLIC/anon/authenticated.
    app_privilege_values = [
        ('gyms', 'SELECT'),
        ('gym_users', 'SELECT'),
        ('gym_users', 'INSERT'),
        ('gym_users', 'UPDATE'),
        *((table_name, privilege) for table_name in GYMOS_APP_READ_WRITE_TABLES
          for privilege in ('SELECT', 'INSERT', 'UPDATE')),
        ('audit_logs', 'SELECT'),
        ('audit_logs', 'INSERT'),
    ]
    expected_app_privileges = ',\n'.join(
        "('%s', '%s')" % (table_name, privilege)
        for table_name, privilege in app_privilege_values
    )
    platform_privilege_values = [
        ('gyms', 'SELECT'), ('gyms', 'INSERT'), ('gyms', 'UPDATE'),
        ('gym_users', 'SELECT'), ('gym_users', 'INSERT'),
    ]
    expected_platform_privileges = ',\n'.join(
        "('%s', '%s')" % (table_name, privilege)
        for table_name, privilege in platform_privilege_values
    )
    app_check_tables = ', '.join(f"'{name}'" for name in ALL_PUBLIC_TABLES)
    op.execute(
        f"""
        DO $$
        DECLARE
            invalid_privilege record;
            checked_role record;
            checked_table text;
            checked_privilege text;
            checked_object record;
        BEGIN
            IF has_schema_privilege('gymos_app', 'public', 'CREATE') THEN
                RAISE EXCEPTION 'gymos_app retains CREATE on schema public';
            END IF;
            IF EXISTS (
                SELECT 1
                  FROM pg_namespace AS n
                 WHERE n.nspname <> 'public'
                   AND n.nspname <> 'information_schema'
                   AND left(n.nspname, 3) <> 'pg_'
                   AND NOT (
                       n.nspname = 'gymos_private'
                       AND has_schema_privilege('gymos_app', n.oid, 'USAGE')
                       AND NOT has_schema_privilege('gymos_app', n.oid, 'CREATE')
                   )
                   AND (has_schema_privilege('gymos_app', n.oid, 'USAGE')
                        OR has_schema_privilege('gymos_app', n.oid, 'CREATE'))
            ) THEN
                RAISE EXCEPTION
                    'gymos_app retains access to a non-public application schema';
            END IF;
            IF has_schema_privilege('gymos_platform_admin', 'public', 'CREATE') THEN
                RAISE EXCEPTION 'gymos_platform_admin retains CREATE on schema public';
            END IF;
            IF EXISTS (
                SELECT 1 FROM pg_namespace AS n
                 WHERE n.nspname <> 'public'
                   AND n.nspname <> 'information_schema'
                   AND left(n.nspname, 3) <> 'pg_'
                   AND NOT (
                       n.nspname = 'gymos_private'
                       AND has_schema_privilege('gymos_platform_admin', n.oid, 'USAGE')
                       AND NOT has_schema_privilege('gymos_platform_admin', n.oid, 'CREATE')
                   )
                   AND (has_schema_privilege('gymos_platform_admin', n.oid, 'USAGE')
                        OR has_schema_privilege('gymos_platform_admin', n.oid, 'CREATE'))
            ) THEN
                RAISE EXCEPTION 'gymos_platform_admin retains non-public schema access';
            END IF;

            -- Do not assume the public schema contains only GymOS tables.
            -- Existing PUBLIC column grants are not removed by table-level
            -- REVOKE ALL, so abort if either app group can still access an
            -- unmodeled public relation after the managed-table ACL cleanup.
            IF EXISTS (
                SELECT 1
                  FROM pg_class AS c
                  JOIN pg_namespace AS n ON n.oid = c.relnamespace
                 WHERE n.nspname = 'public'
                   AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
                   AND NOT (c.relname = ANY(ARRAY[{app_check_tables}]::text[]))
                   AND (
                       has_table_privilege('gymos_app', c.oid, 'SELECT')
                       OR has_table_privilege('gymos_app', c.oid, 'INSERT')
                       OR has_table_privilege('gymos_app', c.oid, 'UPDATE')
                       OR has_table_privilege('gymos_app', c.oid, 'DELETE')
                       OR has_table_privilege('gymos_app', c.oid, 'TRUNCATE')
                       OR has_table_privilege('gymos_app', c.oid, 'REFERENCES')
                       OR has_table_privilege('gymos_app', c.oid, 'TRIGGER')
                       OR has_table_privilege('gymos_platform_admin', c.oid, 'SELECT')
                       OR has_table_privilege('gymos_platform_admin', c.oid, 'INSERT')
                       OR has_table_privilege('gymos_platform_admin', c.oid, 'UPDATE')
                       OR has_table_privilege('gymos_platform_admin', c.oid, 'DELETE')
                       OR has_table_privilege('gymos_platform_admin', c.oid, 'TRUNCATE')
                       OR has_table_privilege('gymos_platform_admin', c.oid, 'REFERENCES')
                       OR has_table_privilege('gymos_platform_admin', c.oid, 'TRIGGER')
                       OR EXISTS (
                           SELECT 1
                             FROM pg_attribute AS a
                            WHERE a.attrelid = c.oid
                              AND a.attnum > 0
                              AND NOT a.attisdropped
                              AND (
                                  has_column_privilege('gymos_app', c.oid, a.attname, 'SELECT')
                                  OR has_column_privilege('gymos_app', c.oid, a.attname, 'INSERT')
                                  OR has_column_privilege('gymos_app', c.oid, a.attname, 'UPDATE')
                                  OR has_column_privilege('gymos_app', c.oid, a.attname, 'REFERENCES')
                                  OR has_column_privilege('gymos_platform_admin', c.oid, a.attname, 'SELECT')
                                  OR has_column_privilege('gymos_platform_admin', c.oid, a.attname, 'INSERT')
                                  OR has_column_privilege('gymos_platform_admin', c.oid, a.attname, 'UPDATE')
                                  OR has_column_privilege('gymos_platform_admin', c.oid, a.attname, 'REFERENCES')
                              )
                       )
                   )
            ) THEN
                RAISE EXCEPTION
                    'FastAPI database groups have privileges on an unmodeled public relation';
            END IF;

            FOR checked_object IN
                SELECT c.oid, c.relkind, n.nspname, c.relname
                  FROM pg_class AS c
                  JOIN pg_namespace AS n ON n.oid = c.relnamespace
                 WHERE n.nspname <> 'public'
                   AND n.nspname <> 'information_schema'
                   AND left(n.nspname, 3) <> 'pg_'
            LOOP
                IF checked_object.relkind = 'S' THEN
                    IF has_sequence_privilege('gymos_platform_admin', checked_object.oid, 'USAGE')
                       OR has_sequence_privilege('gymos_platform_admin', checked_object.oid, 'SELECT')
                       OR has_sequence_privilege('gymos_platform_admin', checked_object.oid, 'UPDATE') THEN
                        RAISE EXCEPTION 'gymos_platform_admin retains non-public sequence access';
                    END IF;
                ELSIF checked_object.relkind IN ('r', 'p', 'v', 'm', 'f') THEN
                    IF has_table_privilege('gymos_platform_admin', checked_object.oid, 'SELECT')
                       OR has_table_privilege('gymos_platform_admin', checked_object.oid, 'INSERT')
                       OR has_table_privilege('gymos_platform_admin', checked_object.oid, 'UPDATE')
                       OR has_table_privilege('gymos_platform_admin', checked_object.oid, 'DELETE')
                       OR has_table_privilege('gymos_platform_admin', checked_object.oid, 'TRUNCATE')
                       OR has_table_privilege('gymos_platform_admin', checked_object.oid, 'REFERENCES')
                       OR has_table_privilege('gymos_platform_admin', checked_object.oid, 'TRIGGER') THEN
                        RAISE EXCEPTION 'gymos_platform_admin retains non-public relation access';
                    END IF;
                END IF;
            END LOOP;
            IF EXISTS (
                SELECT 1
                  FROM pg_proc AS p
                  JOIN pg_namespace AS n ON n.oid = p.pronamespace
                 WHERE n.nspname <> 'public'
                   AND n.nspname <> 'information_schema'
                   AND left(n.nspname, 3) <> 'pg_'
                   AND NOT (
                      n.nspname = 'gymos_private'
                      AND (
                          (p.proname = 'registration_claim'
                           AND oidvectortypes(p.proargtypes) = 'text')
                          OR
                          (p.proname = 'platform_claim'
                           AND oidvectortypes(p.proargtypes) = 'text')
                          OR
                          (p.proname = 'lookup_login_account'
                           AND oidvectortypes(p.proargtypes) = 'text, text, integer, text, text')
                      )
                  )
                  AND has_function_privilege('gymos_platform_admin', p.oid, 'EXECUTE')
            ) OR EXISTS (
                SELECT 1 FROM pg_proc AS p
                JOIN pg_namespace AS n ON n.oid = p.pronamespace
                WHERE n.nspname = 'public' AND p.prosecdef
                  AND has_function_privilege('gymos_platform_admin', p.oid, 'EXECUTE')
            ) THEN
                RAISE EXCEPTION 'gymos_platform_admin retains unsafe function execution';
            END IF;

            FOR checked_role IN
                SELECT rolname FROM pg_roles
                 WHERE rolname IN ('gymos_runtime', 'gymos_platform_runtime')
            LOOP
                IF has_schema_privilege(checked_role.rolname, 'public', 'CREATE') THEN
                    RAISE EXCEPTION '% retains CREATE on public', checked_role.rolname;
                END IF;
                FOREACH checked_table IN ARRAY ARRAY[{app_check_tables}]::text[]
                LOOP
                    FOREACH checked_privilege IN ARRAY ARRAY[
                        'SELECT', 'INSERT', 'UPDATE', 'DELETE',
                        'TRUNCATE', 'REFERENCES', 'TRIGGER'
                    ]::text[]
                    LOOP
                        IF has_table_privilege(
                            checked_role.rolname,
                            format('public.%I', checked_table),
                            checked_privilege
                        ) THEN
                            RAISE EXCEPTION
                                '% has direct table privileges before SET ROLE on public.%',
                                checked_role.rolname,
                                checked_table;
                        END IF;
                    END LOOP;
                END LOOP;
            END LOOP;

            FOR checked_object IN
                SELECT c.oid, c.relkind, n.nspname, c.relname
                  FROM pg_class AS c
                  JOIN pg_namespace AS n ON n.oid = c.relnamespace
                 WHERE n.nspname <> 'public'
                   AND n.nspname <> 'information_schema'
                   AND left(n.nspname, 3) <> 'pg_'
            LOOP
                IF checked_object.relkind = 'S' THEN
                    IF has_sequence_privilege('gymos_app', checked_object.oid, 'USAGE')
                       OR has_sequence_privilege('gymos_app', checked_object.oid, 'SELECT')
                       OR has_sequence_privilege('gymos_app', checked_object.oid, 'UPDATE') THEN
                        RAISE EXCEPTION
                            'gymos_app retains sequence access outside public: %.%',
                            checked_object.nspname,
                            checked_object.relname;
                    END IF;
                ELSIF checked_object.relkind IN ('r', 'p', 'v', 'm', 'f') THEN
                    IF has_table_privilege('gymos_app', checked_object.oid, 'SELECT')
                       OR has_table_privilege('gymos_app', checked_object.oid, 'INSERT')
                       OR has_table_privilege('gymos_app', checked_object.oid, 'UPDATE')
                       OR has_table_privilege('gymos_app', checked_object.oid, 'DELETE')
                       OR has_table_privilege('gymos_app', checked_object.oid, 'TRUNCATE')
                       OR has_table_privilege('gymos_app', checked_object.oid, 'REFERENCES')
                       OR has_table_privilege('gymos_app', checked_object.oid, 'TRIGGER') THEN
                        RAISE EXCEPTION
                            'gymos_app retains relation access outside public: %.%',
                            checked_object.nspname,
                            checked_object.relname;
                    END IF;
                END IF;
            END LOOP;

            FOR checked_object IN
                SELECT c.oid, c.relname
                  FROM pg_class AS c
                  JOIN pg_namespace AS n ON n.oid = c.relnamespace
                 WHERE n.nspname = 'public'
                   AND c.relkind = 'S'
            LOOP
                IF has_sequence_privilege('gymos_app', checked_object.oid, 'USAGE')
                   OR has_sequence_privilege('gymos_app', checked_object.oid, 'SELECT')
                   OR has_sequence_privilege('gymos_app', checked_object.oid, 'UPDATE') THEN
                    RAISE EXCEPTION
                        'gymos_app retains sequence privileges on public.%',
                        checked_object.relname;
                END IF;
            END LOOP;

            IF EXISTS (
                SELECT 1
                  FROM pg_proc AS p
                  JOIN pg_namespace AS n ON n.oid = p.pronamespace
                 WHERE n.nspname <> 'public'
                   AND n.nspname <> 'information_schema'
                   AND left(n.nspname, 3) <> 'pg_'
                   AND NOT (
                       n.nspname = 'gymos_private'
                       AND p.proname = 'tenant_claim'
                       AND oidvectortypes(p.proargtypes) = 'text'
                   )
                   AND has_function_privilege('gymos_app', p.oid, 'EXECUTE')
            ) THEN
                RAISE EXCEPTION
                    'gymos_app retains function execution outside its signed tenant claim helper';
            END IF;
            IF EXISTS (
                SELECT 1
                  FROM pg_proc AS p
                  JOIN pg_namespace AS n ON n.oid = p.pronamespace
                 WHERE n.nspname = 'public'
                   AND p.prosecdef
                   AND has_function_privilege('gymos_app', p.oid, 'EXECUTE')
            ) THEN
                RAISE EXCEPTION
                    'gymos_app can execute a SECURITY DEFINER function in public; review it before C3';
            END IF;

            FOR invalid_privilege IN
                WITH expected(table_name, privilege) AS (
                    VALUES {expected_app_privileges}
                ),
                required(table_name, privilege) AS (
                    SELECT table_list.table_name, privilege_list.privilege
                    FROM unnest(ARRAY[{app_check_tables}]::text[])
                         AS table_list(table_name)
                    CROSS JOIN unnest(ARRAY[
                        'SELECT', 'INSERT', 'UPDATE', 'DELETE',
                        'TRUNCATE', 'REFERENCES', 'TRIGGER'
                    ]::text[]) AS privilege_list(privilege)
                )
                SELECT required.table_name, required.privilege
                FROM required
                WHERE has_table_privilege(
                    'gymos_app',
                    format('public.%I', required.table_name),
                    required.privilege
                ) IS DISTINCT FROM (
                    EXISTS (
                    SELECT 1 FROM expected
                    WHERE expected.table_name = required.table_name
                      AND expected.privilege = required.privilege
                    )
                )
            LOOP
                RAISE EXCEPTION
                    'gymos_app privilege mismatch on %.%',
                    invalid_privilege.table_name,
                    invalid_privilege.privilege;
            END LOOP;

            IF has_column_privilege(
                'gymos_app', 'public.users', 'hashed_password', 'SELECT'
            ) THEN
                RAISE EXCEPTION 'gymos_app can read users.hashed_password';
            END IF;
            IF NOT has_column_privilege(
                'gymos_app', 'public.users', 'id', 'SELECT'
            ) OR NOT has_column_privilege(
                'gymos_app', 'public.users', 'hashed_password', 'INSERT'
            ) THEN
                RAISE EXCEPTION 'gymos_app user column grants are incomplete';
            END IF;

            FOR invalid_privilege IN
                WITH expected(table_name, privilege) AS (
                    VALUES {expected_platform_privileges}
                ),
                required(table_name, privilege) AS (
                    SELECT table_list.table_name, privilege_list.privilege
                    FROM unnest(ARRAY[{app_check_tables}]::text[])
                         AS table_list(table_name)
                    CROSS JOIN unnest(ARRAY[
                        'SELECT', 'INSERT', 'UPDATE', 'DELETE',
                        'TRUNCATE', 'REFERENCES', 'TRIGGER'
                    ]::text[]) AS privilege_list(privilege)
                )
                SELECT required.table_name, required.privilege
                FROM required
                WHERE has_table_privilege(
                    'gymos_platform_admin',
                    format('public.%I', required.table_name),
                    required.privilege
                ) IS DISTINCT FROM (
                    EXISTS (
                        SELECT 1 FROM expected
                        WHERE expected.table_name = required.table_name
                          AND expected.privilege = required.privilege
                    )
                )
            LOOP
                RAISE EXCEPTION
                    'gymos_platform_admin privilege mismatch on %.%',
                    invalid_privilege.table_name,
                    invalid_privilege.privilege;
            END LOOP;
            IF NOT has_column_privilege(
                'gymos_platform_admin', 'public.users', 'email', 'SELECT'
            ) OR NOT has_column_privilege(
                'gymos_platform_admin', 'public.users', 'is_super_admin', 'SELECT'
            ) OR NOT has_column_privilege(
                'gymos_platform_admin', 'public.users', 'hashed_password', 'INSERT'
            ) THEN
                RAISE EXCEPTION 'platform database column grants are incomplete';
            END IF;
            IF has_column_privilege(
                'gymos_platform_admin', 'public.users', 'hashed_password', 'SELECT'
            ) THEN
                RAISE EXCEPTION
                    'platform application role can read password hashes outside the lookup function';
            END IF;
            IF NOT has_function_privilege(
                'gymos_app', 'gymos_private.tenant_claim(text)', 'EXECUTE'
            ) OR has_function_privilege(
                'gymos_app',
                'gymos_private.lookup_login_account(text, text, integer, text, text)',
                'EXECUTE'
            ) OR NOT has_function_privilege(
                'gymos_platform_admin',
                'gymos_private.lookup_login_account(text, text, integer, text, text)',
                'EXECUTE'
            ) OR has_function_privilege(
                'gymos_platform_admin', 'gymos_private.tenant_claim(text)', 'EXECUTE'
            ) OR NOT has_function_privilege(
                'gymos_platform_admin',
                'gymos_private.platform_claim(text)',
                'EXECUTE'
            ) OR NOT has_function_privilege(
                'gymos_platform_admin',
                'gymos_private.registration_claim(text)',
                'EXECUTE'
            ) OR has_function_privilege(
                'gymos_app',
                'gymos_private.platform_claim(text)',
                'EXECUTE'
            ) OR has_function_privilege(
                'gymos_app',
                'gymos_private.registration_claim(text)',
                'EXECUTE'
            ) THEN
                RAISE EXCEPTION 'private security function grants do not match the intended callers';
            END IF;
            IF NOT has_schema_privilege('gymos_app', 'gymos_private', 'USAGE')
               OR has_schema_privilege('gymos_app', 'gymos_private', 'CREATE')
               OR NOT has_schema_privilege('gymos_platform_admin', 'gymos_private', 'USAGE')
               OR has_schema_privilege('gymos_platform_admin', 'gymos_private', 'CREATE') THEN
                RAISE EXCEPTION 'FastAPI roles have unsafe private-schema privileges';
            END IF;
            IF has_table_privilege('gymos_security_definer', 'public.members', 'SELECT')
               OR has_table_privilege('gymos_security_definer', 'public.expenses', 'SELECT')
               OR has_table_privilege('gymos_security_definer', 'public.payments', 'SELECT')
               OR has_table_privilege('gymos_security_definer', 'public.attendance', 'SELECT') THEN
                RAISE EXCEPTION 'security definer role has unrelated tenant-table access';
            END IF;
            IF EXISTS (
                SELECT 1
                  FROM pg_auth_members AS membership
                  JOIN pg_roles AS granted_role ON granted_role.oid = membership.roleid
                  JOIN pg_roles AS grantee ON grantee.oid = membership.member
                 WHERE (
                     granted_role.rolname IN (
                         'gymos_runtime', 'gymos_platform_runtime', 'gymos_app',
                         'gymos_platform_admin', 'gymos_security_definer',
                         'gymos_migrator'
                     )
                     OR grantee.rolname IN (
                         'gymos_runtime', 'gymos_platform_runtime', 'gymos_app',
                         'gymos_platform_admin', 'gymos_security_definer',
                         'gymos_migrator'
                     )
                 )
                   AND NOT (
                       (granted_role.rolname = 'gymos_app'
                        AND grantee.rolname = 'gymos_runtime'
                        AND membership.inherit_option = false
                        AND membership.set_option = true
                        AND membership.admin_option = false)
                       OR
                       (granted_role.rolname = 'gymos_platform_admin'
                        AND grantee.rolname = 'gymos_platform_runtime'
                        AND membership.inherit_option = false
                        AND membership.set_option = true
                        AND membership.admin_option = false)
                   )
            ) OR (
                SELECT count(*)
                  FROM pg_auth_members AS membership
                  JOIN pg_roles AS granted_role ON granted_role.oid = membership.roleid
                  JOIN pg_roles AS grantee ON grantee.oid = membership.member
                 WHERE (granted_role.rolname = 'gymos_app'
                        AND grantee.rolname = 'gymos_runtime'
                        AND membership.inherit_option = false
                        AND membership.set_option = true
                        AND membership.admin_option = false)
                    OR (granted_role.rolname = 'gymos_platform_admin'
                        AND grantee.rolname = 'gymos_platform_runtime'
                        AND membership.inherit_option = false
                        AND membership.set_option = true
                        AND membership.admin_option = false)
            ) <> 2 THEN
                RAISE EXCEPTION 'Postflight role membership catalog does not match the approved design';
            END IF;

            FOR checked_role IN
                SELECT rolname FROM pg_roles
                WHERE rolname IN ('anon', 'authenticated')
            LOOP
                IF has_schema_privilege(checked_role.rolname, 'public', 'CREATE') THEN
                    RAISE EXCEPTION '% retains CREATE on schema public', checked_role.rolname;
                END IF;
                FOREACH checked_table IN ARRAY ARRAY[{app_check_tables}]::text[]
                LOOP
                    FOREACH checked_privilege IN ARRAY ARRAY[
                        'SELECT', 'INSERT', 'UPDATE', 'DELETE',
                        'TRUNCATE', 'REFERENCES', 'TRIGGER'
                    ]::text[]
                    LOOP
                        IF has_table_privilege(
                            checked_role.rolname,
                            format('public.%I', checked_table),
                            checked_privilege
                        ) THEN
                            RAISE EXCEPTION
                                '% retains % on public.%',
                                checked_role.rolname,
                                checked_privilege,
                                checked_table;
                        END IF;
                    END LOOP;
                END LOOP;
                FOR checked_object IN
                    SELECT c.oid, c.relname
                      FROM pg_class AS c
                      JOIN pg_namespace AS n ON n.oid = c.relnamespace
                     WHERE n.nspname = 'public'
                       AND c.relkind = 'S'
                LOOP
                    IF has_sequence_privilege(checked_role.rolname, checked_object.oid, 'USAGE')
                       OR has_sequence_privilege(checked_role.rolname, checked_object.oid, 'SELECT')
                       OR has_sequence_privilege(checked_role.rolname, checked_object.oid, 'UPDATE') THEN
                        RAISE EXCEPTION
                            '% retains sequence privileges on public.%',
                            checked_role.rolname,
                            checked_object.relname;
                    END IF;
                END LOOP;
            END LOOP;
        END $$;
        """
    )

    # The policy reconciliation is intentional: PostgreSQL permissive policies
    # combine with OR, so retaining unknown policies could defeat the tenant
    # fence. Platform administration uses only its dedicated group policies.
    _drop_existing_policies()

    gym_expression = _current_gym_expression()

    # Every operational tenant table, including audit_logs, is forced through
    # RLS even for its owner. A restrictive PUBLIC fence ensures an additional
    # permissive policy cannot widen tenant access in a later change.
    for table_name in TENANT_TABLES:
        op.execute(f'ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE public.{table_name} FORCE ROW LEVEL SECURITY')
        _create_tenant_table_policies(table_name, gym_expression)

    # Platform administration now uses its own group role and explicit
    # platform policies; core tables can therefore force RLS as well.
    for table_name in CORE_TABLES:
        op.execute(f'ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE public.{table_name} FORCE ROW LEVEL SECURITY')

    op.execute('ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE public.alembic_version FORCE ROW LEVEL SECURITY')
    _create_core_table_policies(gym_expression)
    _assert_canonical_policies()


def downgrade() -> None:
    """Refuse rollback because the prior security state cannot be reconstructed."""
    raise RuntimeError(
        'Revision c3d4e5e6f6a8 is forward-only: its previous role memberships, '
        'grants, RLS states, and policies were not captured and cannot be safely restored.'
    )
