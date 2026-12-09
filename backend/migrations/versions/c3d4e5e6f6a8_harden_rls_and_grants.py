"""harden rls and database grants

Revision ID: c3d4e5e6f6a8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-09 11:37:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5e6f6a8'
down_revision: Union[str, Sequence[str], None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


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
    'gyms',
    'users',
    'gym_users',
    *TENANT_TABLES,
)


def upgrade() -> None:
    """Codify gymos_app role, least-privilege grants, and hardened RLS policies."""
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gymos_app') THEN
                CREATE ROLE gymos_app NOLOGIN NOINHERIT;
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            EXECUTE format('GRANT gymos_app TO %I', current_user);
        END $$;
        """
    )

    op.execute('GRANT USAGE ON SCHEMA public TO gymos_app')

    # Revoke overly broad privileges from PUBLIC and Supabase client roles if present.
    for table_name in ALL_PUBLIC_TABLES:
        op.execute(f'REVOKE ALL ON TABLE public.{table_name} FROM PUBLIC')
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

    # Least-privilege grants for gymos_app.
    op.execute('REVOKE ALL ON TABLE public.alembic_version FROM gymos_app')

    for table_name in ('gyms', 'users', 'gym_users'):
        op.execute(f'REVOKE ALL ON TABLE public.{table_name} FROM gymos_app')
        op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE public.{table_name} TO gymos_app')

    for table_name in (
        'attendance',
        'expenses',
        'member_memberships',
        'members',
        'membership_plans',
        'notifications',
        'payments',
    ):
        op.execute(f'REVOKE ALL ON TABLE public.{table_name} FROM gymos_app')
        op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE public.{table_name} TO gymos_app')

    op.execute('REVOKE ALL ON TABLE public.audit_logs FROM gymos_app')
    op.execute('GRANT SELECT, INSERT ON TABLE public.audit_logs TO gymos_app')

    # Enable and optimize RLS on the 8 tenant-scoped operational tables without dropping existing policies.
    tenant_expr = "(gym_id = (SELECT NULLIF(current_setting('app.current_gym_id'::text, true), ''::text)::uuid))"
    for table_name in TENANT_TABLES:
        policy_name = f'{table_name}_tenant_isolation'
        op.execute(f'ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE public.{table_name} FORCE ROW LEVEL SECURITY')
        op.execute(
            f"""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_policies
                    WHERE schemaname = 'public'
                      AND tablename = '{table_name}'
                      AND policyname = '{policy_name}'
                ) THEN
                    CREATE POLICY {policy_name} ON public.{table_name}
                    AS PERMISSIVE FOR ALL TO gymos_app
                    USING {tenant_expr}
                    WITH CHECK {tenant_expr};
                ELSE
                    ALTER POLICY {policy_name} ON public.{table_name}
                    TO gymos_app
                    USING {tenant_expr}
                    WITH CHECK {tenant_expr};
                END IF;
            END $$;
            """
        )

    # Lock down alembic_version completely for non-owner/app roles.
    op.execute('ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY')

    # Enable RLS on gyms with tenant-scoped SELECT and UPDATE (no INSERT/DELETE via gymos_app).
    op.execute('ALTER TABLE public.gyms ENABLE ROW LEVEL SECURITY')
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = 'public' AND tablename = 'gyms' AND policyname = 'gyms_tenant_select'
            ) THEN
                CREATE POLICY gyms_tenant_select ON public.gyms
                AS PERMISSIVE FOR SELECT TO gymos_app
                USING (id = (SELECT NULLIF(current_setting('app.current_gym_id'::text, true), ''::text)::uuid));
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = 'public' AND tablename = 'gyms' AND policyname = 'gyms_tenant_update'
            ) THEN
                CREATE POLICY gyms_tenant_update ON public.gyms
                AS PERMISSIVE FOR UPDATE TO gymos_app
                USING (id = (SELECT NULLIF(current_setting('app.current_gym_id'::text, true), ''::text)::uuid))
                WITH CHECK (id = (SELECT NULLIF(current_setting('app.current_gym_id'::text, true), ''::text)::uuid));
            END IF;
        END $$;
        """
    )

    # Enable RLS on gym_users scoped by gym_id and valid staff roles.
    op.execute('ALTER TABLE public.gym_users ENABLE ROW LEVEL SECURITY')
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = 'public' AND tablename = 'gym_users' AND policyname = 'gym_users_tenant_select'
            ) THEN
                CREATE POLICY gym_users_tenant_select ON public.gym_users
                AS PERMISSIVE FOR SELECT TO gymos_app
                USING (gym_id = (SELECT NULLIF(current_setting('app.current_gym_id'::text, true), ''::text)::uuid));
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = 'public' AND tablename = 'gym_users' AND policyname = 'gym_users_tenant_insert'
            ) THEN
                CREATE POLICY gym_users_tenant_insert ON public.gym_users
                AS PERMISSIVE FOR INSERT TO gymos_app
                WITH CHECK (
                    gym_id = (SELECT NULLIF(current_setting('app.current_gym_id'::text, true), ''::text)::uuid)
                    AND role IN ('owner', 'manager', 'receptionist')
                );
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = 'public' AND tablename = 'gym_users' AND policyname = 'gym_users_tenant_update'
            ) THEN
                CREATE POLICY gym_users_tenant_update ON public.gym_users
                AS PERMISSIVE FOR UPDATE TO gymos_app
                USING (gym_id = (SELECT NULLIF(current_setting('app.current_gym_id'::text, true), ''::text)::uuid))
                WITH CHECK (
                    gym_id = (SELECT NULLIF(current_setting('app.current_gym_id'::text, true), ''::text)::uuid)
                    AND role IN ('owner', 'manager', 'receptionist')
                );
            END IF;
        END $$;
        """
    )

    # Enable RLS on users: visible only to current user, newly created staff row in transaction,
    # or users belonging to the active tenant gym; gymos_app can never create/promote super admins.
    op.execute('ALTER TABLE public.users ENABLE ROW LEVEL SECURITY')
    users_visible_expr = """(
        id = (SELECT NULLIF(current_setting('app.current_user_id'::text, true), ''::text)::uuid)
        OR id = (SELECT NULLIF(current_setting('app.creating_user_id'::text, true), ''::text)::uuid)
        OR EXISTS (
            SELECT 1 FROM public.gym_users gu
            WHERE gu.user_id = users.id
              AND gu.gym_id = (SELECT NULLIF(current_setting('app.current_gym_id'::text, true), ''::text)::uuid)
        )
    )"""
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = 'public' AND tablename = 'users' AND policyname = 'users_tenant_select'
            ) THEN
                CREATE POLICY users_tenant_select ON public.users
                AS PERMISSIVE FOR SELECT TO gymos_app
                USING {users_visible_expr};
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = 'public' AND tablename = 'users' AND policyname = 'users_tenant_insert'
            ) THEN
                CREATE POLICY users_tenant_insert ON public.users
                AS PERMISSIVE FOR INSERT TO gymos_app
                WITH CHECK (is_super_admin = false);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = 'public' AND tablename = 'users' AND policyname = 'users_tenant_update'
            ) THEN
                CREATE POLICY users_tenant_update ON public.users
                AS PERMISSIVE FOR UPDATE TO gymos_app
                USING (
                    is_super_admin = false
                    AND EXISTS (
                        SELECT 1 FROM public.gym_users gu
                        WHERE gu.user_id = users.id
                          AND gu.gym_id = (SELECT NULLIF(current_setting('app.current_gym_id'::text, true), ''::text)::uuid)
                    )
                )
                WITH CHECK (is_super_admin = false);
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    """Revert newly added RLS hardening on gyms, users, gym_users, and alembic_version."""
    for table_name, policy_name in (
        ('users', 'users_tenant_update'),
        ('users', 'users_tenant_insert'),
        ('users', 'users_tenant_select'),
        ('gym_users', 'gym_users_tenant_update'),
        ('gym_users', 'gym_users_tenant_insert'),
        ('gym_users', 'gym_users_tenant_select'),
        ('gyms', 'gyms_tenant_update'),
        ('gyms', 'gyms_tenant_select'),
    ):
        op.execute(f'DROP POLICY IF EXISTS {policy_name} ON public.{table_name}')

    for table_name in ('users', 'gym_users', 'gyms', 'alembic_version'):
        op.execute(f'ALTER TABLE public.{table_name} DISABLE ROW LEVEL SECURITY')
