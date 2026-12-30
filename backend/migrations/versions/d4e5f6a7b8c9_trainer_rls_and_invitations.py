"""Add Trainer role constraints, assignment RLS, and OTP onboarding invitations.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5e6f6a8
Create Date: 2026-12-24 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c3d4e5e6f6a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _resolve_hmac_call() -> str:
    hmac_schema = op.get_bind().execute(
        sa.text(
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
        raise RuntimeError("Trainer onboarding requires pgcrypto.hmac(bytea, bytea, text)")
    quote = op.get_bind().dialect.identifier_preparer.quote
    return f"{quote(hmac_schema)}.hmac"


def upgrade() -> None:
    hmac_call = _resolve_hmac_call()

    # 1. Include 'trainer' in gym_users role constraint.
    op.drop_constraint("ck_gym_users_role", "gym_users", type_="check")
    op.create_check_constraint(
        "ck_gym_users_role",
        "gym_users",
        "role IN ('owner', 'manager', 'receptionist', 'trainer')",
    )

    # 2. Add members.trainer_user_id and composite gym-scoped foreign key.
    op.add_column(
        "members",
        sa.Column("trainer_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_members_trainer_user_id", "members", ["trainer_user_id"], unique=False)
    op.create_index(
        "ix_members_gym_id_trainer_user_id",
        "members",
        ["gym_id", "trainer_user_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_members_trainer_gym_user",
        "members",
        "gym_users",
        ["gym_id", "trainer_user_id"],
        ["gym_id", "user_id"],
    )

    # 3. Enforce at the database layer that members.trainer_user_id references
    # an active Trainer in the same gym, only Owners can change assignments via
    # gymos_app, and Trainers cannot be deactivated/altered while assigned.
    op.execute(
        """
        CREATE FUNCTION gymos_private.enforce_member_trainer_role()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pg_temp
        AS $function$
        DECLARE
            v_role text;
            v_active boolean;
        BEGIN
            IF current_user = 'gymos_app'
               AND (
                   (TG_OP = 'INSERT' AND NEW.trainer_user_id IS NOT NULL)
                   OR (
                       TG_OP = 'UPDATE'
                       AND NEW.trainer_user_id IS DISTINCT FROM OLD.trainer_user_id
                   )
               )
               AND (SELECT gymos_private.tenant_claim('user_role')) IS DISTINCT FROM 'owner' THEN
                RAISE EXCEPTION
                    'Only the gym owner can assign or change a member trainer'
                    USING ERRCODE = '42501';
            END IF;

            IF NEW.trainer_user_id IS NULL THEN
                RETURN NEW;
            END IF;

            SELECT gu.role, gu.is_active
              INTO v_role, v_active
              FROM public.gym_users AS gu
             WHERE gu.gym_id = NEW.gym_id
               AND gu.user_id = NEW.trainer_user_id
             FOR SHARE;

            IF NOT FOUND OR v_role IS DISTINCT FROM 'trainer' THEN
                RAISE EXCEPTION
                    'Assigned trainer_user_id must belong to a user with the trainer role in the same gym'
                    USING ERRCODE = '23514';
            END IF;

            IF (
                TG_OP = 'INSERT'
                OR NEW.trainer_user_id IS DISTINCT FROM OLD.trainer_user_id
                OR NEW.gym_id IS DISTINCT FROM OLD.gym_id
            ) AND NOT COALESCE(v_active, false) THEN
                RAISE EXCEPTION
                    'Cannot assign a member to an inactive trainer'
                    USING ERRCODE = '23514';
            END IF;

            RETURN NEW;
        END
        $function$
        """
    )
    op.execute(
        """
        CREATE FUNCTION gymos_private.guard_trainer_gym_user_changes()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pg_temp
        AS $function$
        BEGIN
            IF OLD.role = 'trainer' THEN
                IF TG_OP = 'DELETE' THEN
                    IF EXISTS (
                        SELECT 1
                          FROM public.members AS m
                         WHERE m.gym_id = OLD.gym_id
                           AND m.trainer_user_id = OLD.user_id
                    ) THEN
                        RAISE EXCEPTION
                            'Cannot delete Trainer membership while members are assigned'
                            USING ERRCODE = '23514';
                    END IF;
                    RETURN OLD;
                END IF;

                IF NEW.role IS DISTINCT FROM 'trainer'
                   OR NEW.gym_id IS DISTINCT FROM OLD.gym_id
                   OR NEW.user_id IS DISTINCT FROM OLD.user_id THEN
                    IF EXISTS (
                        SELECT 1
                          FROM public.members AS m
                         WHERE m.gym_id = OLD.gym_id
                           AND m.trainer_user_id = OLD.user_id
                    ) THEN
                        RAISE EXCEPTION
                            'Cannot change Trainer role or identity while members are assigned'
                            USING ERRCODE = '23514';
                    END IF;
                END IF;

                IF OLD.is_active = true AND NEW.is_active = false THEN
                    IF EXISTS (
                        SELECT 1
                          FROM public.members AS m
                         WHERE m.gym_id = OLD.gym_id
                           AND m.trainer_user_id = OLD.user_id
                    ) THEN
                        RAISE EXCEPTION
                            'Cannot deactivate a Trainer while members are assigned'
                            USING ERRCODE = '23514';
                    END IF;
                END IF;
            END IF;

            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END
        $function$
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION gymos_private.enforce_member_trainer_role() "
        "FROM PUBLIC, gymos_app, gymos_platform_admin"
    )
    op.execute(
        "REVOKE ALL ON FUNCTION gymos_private.guard_trainer_gym_user_changes() "
        "FROM PUBLIC, gymos_app, gymos_platform_admin"
    )
    op.execute(
        """
        CREATE TRIGGER trg_members_enforce_trainer_role
        BEFORE INSERT OR UPDATE OF gym_id, trainer_user_id ON public.members
        FOR EACH ROW
        EXECUTE FUNCTION gymos_private.enforce_member_trainer_role()
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_gym_users_guard_trainer_assignment
        BEFORE UPDATE OF gym_id, user_id, role, is_active OR DELETE ON public.gym_users
        FOR EACH ROW
        EXECUTE FUNCTION gymos_private.guard_trainer_gym_user_changes()
        """
    )

    # 4. Create trainer_invitations table with strict tenant & owner RLS.
    op.create_table(
        "trainer_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("gym_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("gyms.id"), nullable=False),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("otp_hash", sa.String(64), nullable=True),
        sa.Column("otp_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("otp_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("otp_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("otp_send_count", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("otp_attempts >= 0", name="ck_trainer_invitations_otp_attempts_nonnegative"),
        sa.CheckConstraint("otp_send_count >= 0", name="ck_trainer_invitations_otp_send_count_nonnegative"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["gym_id", "created_by_user_id"],
            ["gym_users.gym_id", "gym_users.user_id"],
            name="fk_trainer_invitations_gym_creator",
        ),
    )
    op.create_index("ix_trainer_invitations_gym_id", "trainer_invitations", ["gym_id"])
    op.execute(
        "CREATE INDEX ix_trainer_invitations_gym_email ON public.trainer_invitations (gym_id, lower(email))"
    )
    op.execute(
        "REVOKE ALL ON TABLE public.trainer_invitations "
        "FROM PUBLIC, gymos_runtime, gymos_platform_runtime, gymos_platform_admin, gymos_security_definer"
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                REVOKE ALL ON TABLE public.trainer_invitations FROM anon;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE ALL ON TABLE public.trainer_invitations FROM authenticated;
            END IF;
        END $$;
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE public.trainer_invitations TO gymos_app")
    op.execute("ALTER TABLE public.trainer_invitations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.trainer_invitations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY trainer_invitations_gym_guard
        ON public.trainer_invitations
        AS RESTRICTIVE FOR ALL TO PUBLIC
        USING (gym_id = (SELECT NULLIF(gymos_private.tenant_claim('gym_id'), '')::uuid))
        WITH CHECK (gym_id = (SELECT NULLIF(gymos_private.tenant_claim('gym_id'), '')::uuid))
        """
    )
    op.execute(
        """
        CREATE POLICY trainer_invitations_owner_guard
        ON public.trainer_invitations
        AS RESTRICTIVE FOR ALL TO gymos_app
        USING ((SELECT gymos_private.tenant_claim('user_role')) = 'owner')
        WITH CHECK ((SELECT gymos_private.tenant_claim('user_role')) = 'owner')
        """
    )
    op.execute(
        "CREATE POLICY trainer_invitations_app_select ON public.trainer_invitations "
        "AS PERMISSIVE FOR SELECT TO gymos_app USING (true)"
    )
    op.execute(
        "CREATE POLICY trainer_invitations_app_insert ON public.trainer_invitations "
        "AS PERMISSIVE FOR INSERT TO gymos_app WITH CHECK (true)"
    )
    op.execute(
        "CREATE POLICY trainer_invitations_app_update ON public.trainer_invitations "
        "AS PERMISSIVE FOR UPDATE TO gymos_app USING (true) WITH CHECK (true)"
    )

    # 5. Narrowly scoped SECURITY DEFINER functions for public Trainer OTP
    # onboarding (invoked only by gymos_platform_admin with HMAC signatures).
    op.execute(
        "GRANT SELECT, UPDATE ON TABLE public.trainer_invitations TO gymos_security_definer"
    )
    op.execute(
        "GRANT INSERT ON TABLE public.users, public.gym_users, public.audit_logs TO gymos_security_definer"
    )

    op.execute(
        f"""
        CREATE FUNCTION gymos_private.prepare_trainer_otp_send(
            p_gym_id uuid,
            p_token_hash text,
            p_otp_hash text,
            p_otp_expires_us bigint,
            p_now_us bigint,
            p_cooldown_seconds integer,
            p_max_sends integer,
            p_max_attempts integer,
            p_nonce text,
            p_backend_pid integer,
            p_transaction_id text,
            p_signature text
        )
        RETURNS TABLE (
            outcome text,
            invitation_id uuid,
            email text,
            phone text,
            prev_otp_hash text,
            prev_otp_expires_us bigint,
            prev_otp_sent_us bigint,
            prev_otp_attempts integer
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $function$
        DECLARE
            v_secret text;
            v_expected text;
            v_inv record;
            v_now timestamptz;
            v_otp_expires_at timestamptz;
        BEGIN
            IF p_gym_id IS NULL
               OR p_now_us IS NULL
               OR p_otp_expires_us IS NULL
               OR p_cooldown_seconds IS NULL
               OR p_cooldown_seconds < 60
               OR p_max_sends IS NULL
               OR p_max_sends < 1
               OR p_max_sends > 3
               OR p_max_attempts IS NULL
               OR p_max_attempts < 1
               OR p_max_attempts > 5
               OR p_otp_expires_us <= p_now_us
               OR (p_otp_expires_us - p_now_us) > 300000000
               OR p_token_hash IS NULL
               OR p_token_hash !~ '^[0-9a-f]{{64}}$'
               OR p_otp_hash IS NULL
               OR p_otp_hash !~ '^[0-9a-f]{{64}}$'
               OR p_nonce IS NULL
               OR p_nonce !~ '^[A-Za-z0-9_-]{{16,128}}$'
               OR p_backend_pid IS DISTINCT FROM pg_backend_pid()
               OR p_transaction_id IS NULL
               OR p_transaction_id IS DISTINCT FROM pg_current_xact_id_if_assigned()::text
               OR p_signature IS NULL
               OR p_signature !~ '^[0-9a-f]{{64}}$' THEN
                RETURN QUERY SELECT 'unauthorized'::text, NULL::uuid, NULL::text, NULL::text,
                    NULL::text, NULL::bigint, NULL::bigint, NULL::integer;
                RETURN;
            END IF;

            SELECT secret INTO v_secret
              FROM gymos_private.security_keys
             WHERE key_name = 'application_signing_v1';
            IF v_secret IS NULL THEN
                RETURN QUERY SELECT 'unauthorized'::text, NULL::uuid, NULL::text, NULL::text,
                    NULL::text, NULL::bigint, NULL::bigint, NULL::integer;
                RETURN;
            END IF;

            v_expected := encode(
                {hmac_call}(
                    convert_to(
                        'trainer-otp-send-v2|' || p_gym_id::text || '|' || p_token_hash || '|' ||
                        p_otp_hash || '|' || p_otp_expires_us::text || '|' || p_now_us::text || '|' ||
                        p_cooldown_seconds::text || '|' || p_max_sends::text || '|' ||
                        p_max_attempts::text || '|' || p_nonce || '|' || p_backend_pid::text || '|' ||
                        p_transaction_id,
                        'UTF8'
                    ),
                    convert_to(v_secret, 'UTF8'),
                    'sha256'
                ),
                'hex'
            );
            IF v_expected IS NULL OR v_expected IS DISTINCT FROM p_signature THEN
                RETURN QUERY SELECT 'unauthorized'::text, NULL::uuid, NULL::text, NULL::text,
                    NULL::text, NULL::bigint, NULL::bigint, NULL::integer;
                RETURN;
            END IF;

            v_now := TIMESTAMPTZ '1970-01-01 00:00:00+00'
                + ((p_now_us / 1000000) * INTERVAL '1 second')
                + ((p_now_us % 1000000) * INTERVAL '1 microsecond');
            v_otp_expires_at := TIMESTAMPTZ '1970-01-01 00:00:00+00'
                + ((p_otp_expires_us / 1000000) * INTERVAL '1 second')
                + ((p_otp_expires_us % 1000000) * INTERVAL '1 microsecond');

            SELECT ti.id, ti.email, ti.phone, ti.otp_hash, ti.otp_expires_at,
                   ti.otp_sent_at, ti.otp_attempts, ti.otp_send_count,
                   ti.expires_at, ti.consumed_at, ti.revoked_at,
                   g.is_active AS gym_active
              INTO v_inv
              FROM public.trainer_invitations AS ti
              JOIN public.gyms AS g ON g.id = ti.gym_id
             WHERE ti.gym_id = p_gym_id
               AND ti.token_hash = p_token_hash
             FOR UPDATE OF ti;

            IF NOT FOUND
               OR v_inv.consumed_at IS NOT NULL
               OR v_inv.revoked_at IS NOT NULL
               OR v_inv.expires_at <= v_now THEN
                RETURN QUERY SELECT 'invalid_invitation'::text, NULL::uuid, NULL::text, NULL::text,
                    NULL::text, NULL::bigint, NULL::bigint, NULL::integer;
                RETURN;
            END IF;

            IF NOT COALESCE(v_inv.gym_active, false) THEN
                RETURN QUERY SELECT 'gym_inactive'::text, NULL::uuid, NULL::text, NULL::text,
                    NULL::text, NULL::bigint, NULL::bigint, NULL::integer;
                RETURN;
            END IF;

            IF v_inv.otp_attempts >= p_max_attempts THEN
                RETURN QUERY SELECT 'too_many_attempts'::text, v_inv.id, NULL::text, NULL::text,
                    NULL::text, NULL::bigint, NULL::bigint, NULL::integer;
                RETURN;
            END IF;

            IF v_inv.otp_sent_at IS NOT NULL
               AND (v_now - v_inv.otp_sent_at) < make_interval(secs => p_cooldown_seconds) THEN
                RETURN QUERY SELECT 'cooldown'::text, v_inv.id, NULL::text, NULL::text,
                    NULL::text, NULL::bigint, NULL::bigint, NULL::integer;
                RETURN;
            END IF;

            IF v_inv.otp_send_count >= p_max_sends THEN
                RETURN QUERY SELECT 'max_sends'::text, v_inv.id, NULL::text, NULL::text,
                    NULL::text, NULL::bigint, NULL::bigint, NULL::integer;
                RETURN;
            END IF;

            -- Preserve cumulative otp_attempts across resends so resending cannot
            -- reset lockout progress.
            UPDATE public.trainer_invitations
               SET otp_hash = p_otp_hash,
                   otp_expires_at = v_otp_expires_at,
                   otp_sent_at = v_now,
                   otp_send_count = otp_send_count + 1
             WHERE id = v_inv.id;

            RETURN QUERY SELECT
                'ok'::text,
                v_inv.id,
                v_inv.email::text,
                v_inv.phone::text,
                v_inv.otp_hash::text,
                CASE WHEN v_inv.otp_expires_at IS NULL THEN NULL::bigint
                     ELSE trunc(extract(epoch from v_inv.otp_expires_at) * 1000000)::bigint END,
                CASE WHEN v_inv.otp_sent_at IS NULL THEN NULL::bigint
                     ELSE trunc(extract(epoch from v_inv.otp_sent_at) * 1000000)::bigint END,
                v_inv.otp_attempts;
        END
        $function$
        """
    )

    op.execute(
        f"""
        CREATE FUNCTION gymos_private.rollback_trainer_otp_send(
            p_gym_id uuid,
            p_token_hash text,
            p_expected_otp_hash text,
            p_expected_otp_sent_us bigint,
            p_prev_otp_hash text,
            p_prev_otp_expires_us bigint,
            p_prev_otp_sent_us bigint,
            p_prev_otp_attempts integer,
            p_now_us bigint,
            p_nonce text,
            p_backend_pid integer,
            p_transaction_id text,
            p_signature text
        )
        RETURNS boolean
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $function$
        DECLARE
            v_secret text;
            v_expected text;
            v_expected_sent_at timestamptz;
            v_prev_expires_at timestamptz;
            v_prev_sent_at timestamptz;
            v_restore_hash text;
            v_restore_expires_at timestamptz;
        BEGIN
            IF p_gym_id IS NULL
               OR p_expected_otp_sent_us IS NULL
               OR p_prev_otp_attempts IS NULL
               OR p_prev_otp_attempts < 0
               OR p_now_us IS NULL
               OR p_token_hash IS NULL
               OR p_token_hash !~ '^[0-9a-f]{{64}}$'
               OR p_expected_otp_hash IS NULL
               OR p_expected_otp_hash !~ '^[0-9a-f]{{64}}$'
               OR (p_prev_otp_hash IS NOT NULL AND p_prev_otp_hash !~ '^[0-9a-f]{{64}}$')
               OR p_nonce IS NULL
               OR p_nonce !~ '^[A-Za-z0-9_-]{{16,128}}$'
               OR p_backend_pid IS DISTINCT FROM pg_backend_pid()
               OR p_transaction_id IS NULL
               OR p_transaction_id IS DISTINCT FROM pg_current_xact_id_if_assigned()::text
               OR p_signature IS NULL
               OR p_signature !~ '^[0-9a-f]{{64}}$' THEN
                RETURN false;
            END IF;

            SELECT secret INTO v_secret
              FROM gymos_private.security_keys
             WHERE key_name = 'application_signing_v1';
            IF v_secret IS NULL THEN
                RETURN false;
            END IF;

            v_expected := encode(
                {hmac_call}(
                    convert_to(
                        'trainer-otp-rollback-v2|' || p_gym_id::text || '|' || p_token_hash || '|' ||
                        p_expected_otp_hash || '|' || p_expected_otp_sent_us::text || '|' ||
                        COALESCE(p_prev_otp_hash, '') || '|' ||
                        COALESCE(p_prev_otp_expires_us::text, '') || '|' ||
                        COALESCE(p_prev_otp_sent_us::text, '') || '|' ||
                        p_prev_otp_attempts::text || '|' || p_now_us::text || '|' ||
                        p_nonce || '|' || p_backend_pid::text || '|' || p_transaction_id,
                        'UTF8'
                    ),
                    convert_to(v_secret, 'UTF8'),
                    'sha256'
                ),
                'hex'
            );
            IF v_expected IS NULL OR v_expected IS DISTINCT FROM p_signature THEN
                RETURN false;
            END IF;

            v_expected_sent_at := TIMESTAMPTZ '1970-01-01 00:00:00+00'
                + ((p_expected_otp_sent_us / 1000000) * INTERVAL '1 second')
                + ((p_expected_otp_sent_us % 1000000) * INTERVAL '1 microsecond');
            v_prev_sent_at := CASE WHEN p_prev_otp_sent_us IS NULL THEN NULL
                ELSE TIMESTAMPTZ '1970-01-01 00:00:00+00'
                    + ((p_prev_otp_sent_us / 1000000) * INTERVAL '1 second')
                    + ((p_prev_otp_sent_us % 1000000) * INTERVAL '1 microsecond') END;
            v_prev_expires_at := CASE WHEN p_prev_otp_expires_us IS NULL THEN NULL
                ELSE TIMESTAMPTZ '1970-01-01 00:00:00+00'
                    + ((p_prev_otp_expires_us / 1000000) * INTERVAL '1 second')
                    + ((p_prev_otp_expires_us % 1000000) * INTERVAL '1 microsecond') END;

            -- Do not restore an expired/stale OTP hash on failed delivery.
            IF p_prev_otp_hash IS NOT NULL
               AND p_prev_otp_expires_us IS NOT NULL
               AND p_prev_otp_expires_us > p_now_us THEN
                v_restore_hash := p_prev_otp_hash;
                v_restore_expires_at := v_prev_expires_at;
            ELSE
                v_restore_hash := NULL;
                v_restore_expires_at := NULL;
            END IF;

            UPDATE public.trainer_invitations
               SET otp_hash = v_restore_hash,
                   otp_expires_at = v_restore_expires_at,
                   otp_sent_at = v_prev_sent_at,
                   otp_attempts = GREATEST(otp_attempts, p_prev_otp_attempts),
                   otp_send_count = GREATEST(0, otp_send_count - 1)
             WHERE gym_id = p_gym_id
               AND token_hash = p_token_hash
               AND otp_hash = p_expected_otp_hash
               AND otp_sent_at = v_expected_sent_at
               AND consumed_at IS NULL
               AND revoked_at IS NULL;

            RETURN FOUND;
        END
        $function$
        """
    )

    op.execute(
        f"""
        CREATE FUNCTION gymos_private.verify_trainer_otp_and_activate(
            p_gym_id uuid,
            p_token_hash text,
            p_candidate_otp_hash text,
            p_new_user_id uuid,
            p_hashed_password text,
            p_now_us bigint,
            p_max_attempts integer,
            p_nonce text,
            p_backend_pid integer,
            p_transaction_id text,
            p_signature text
        )
        RETURNS TABLE (
            outcome text,
            activated_user_id uuid
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $function$
        DECLARE
            v_secret text;
            v_expected text;
            v_inv record;
            v_gym_user_id uuid;
            v_email text;
            v_now timestamptz;
            v_stored_bytes bytea;
            v_cand_bytes bytea;
            v_diff integer := 0;
            i integer;
        BEGIN
            IF p_gym_id IS NULL
               OR p_new_user_id IS NULL
               OR p_hashed_password IS NULL
               OR length(p_hashed_password) < 20
               OR p_now_us IS NULL
               OR p_max_attempts IS NULL
               OR p_max_attempts < 1
               OR p_max_attempts > 5
               OR p_token_hash IS NULL
               OR p_token_hash !~ '^[0-9a-f]{{64}}$'
               OR p_candidate_otp_hash IS NULL
               OR p_candidate_otp_hash !~ '^[0-9a-f]{{64}}$'
               OR p_nonce IS NULL
               OR p_nonce !~ '^[A-Za-z0-9_-]{{16,128}}$'
               OR p_backend_pid IS DISTINCT FROM pg_backend_pid()
               OR p_transaction_id IS NULL
               OR p_transaction_id IS DISTINCT FROM pg_current_xact_id_if_assigned()::text
               OR p_signature IS NULL
               OR p_signature !~ '^[0-9a-f]{{64}}$' THEN
                RETURN QUERY SELECT 'unauthorized'::text, NULL::uuid;
                RETURN;
            END IF;

            SELECT secret INTO v_secret
              FROM gymos_private.security_keys
             WHERE key_name = 'application_signing_v1';
            IF v_secret IS NULL THEN
                RETURN QUERY SELECT 'unauthorized'::text, NULL::uuid;
                RETURN;
            END IF;

            v_expected := encode(
                {hmac_call}(
                    convert_to(
                        'trainer-otp-verify-v2|' || p_gym_id::text || '|' || p_token_hash || '|' ||
                        p_candidate_otp_hash || '|' || p_new_user_id::text || '|' ||
                        encode(convert_to(p_hashed_password, 'UTF8'), 'hex') || '|' ||
                        p_now_us::text || '|' || p_max_attempts::text || '|' || p_nonce || '|' ||
                        p_backend_pid::text || '|' || p_transaction_id,
                        'UTF8'
                    ),
                    convert_to(v_secret, 'UTF8'),
                    'sha256'
                ),
                'hex'
            );
            IF v_expected IS NULL OR v_expected IS DISTINCT FROM p_signature THEN
                RETURN QUERY SELECT 'unauthorized'::text, NULL::uuid;
                RETURN;
            END IF;

            v_now := TIMESTAMPTZ '1970-01-01 00:00:00+00'
                + ((p_now_us / 1000000) * INTERVAL '1 second')
                + ((p_now_us % 1000000) * INTERVAL '1 microsecond');

            SELECT ti.id, ti.gym_id, ti.full_name, ti.email, ti.otp_hash,
                   ti.otp_expires_at, ti.otp_attempts, ti.expires_at,
                   ti.consumed_at, ti.revoked_at,
                   g.is_active AS gym_active
              INTO v_inv
              FROM public.trainer_invitations AS ti
              JOIN public.gyms AS g ON g.id = ti.gym_id
             WHERE ti.gym_id = p_gym_id
               AND ti.token_hash = p_token_hash
             FOR UPDATE OF ti;

            IF NOT FOUND
               OR v_inv.consumed_at IS NOT NULL
               OR v_inv.revoked_at IS NOT NULL
               OR v_inv.expires_at <= v_now THEN
                RETURN QUERY SELECT 'invalid_invitation'::text, NULL::uuid;
                RETURN;
            END IF;

            IF NOT COALESCE(v_inv.gym_active, false) THEN
                RETURN QUERY SELECT 'gym_inactive'::text, NULL::uuid;
                RETURN;
            END IF;

            IF v_inv.otp_attempts >= p_max_attempts THEN
                RETURN QUERY SELECT 'too_many_attempts'::text, NULL::uuid;
                RETURN;
            END IF;

            IF v_inv.otp_hash IS NULL
               OR v_inv.otp_expires_at IS NULL
               OR v_inv.otp_expires_at <= v_now THEN
                RETURN QUERY SELECT 'otp_expired'::text, NULL::uuid;
                RETURN;
            END IF;

            v_stored_bytes := decode(v_inv.otp_hash, 'hex');
            v_cand_bytes := decode(p_candidate_otp_hash, 'hex');
            IF octet_length(v_stored_bytes) <> 32 OR octet_length(v_cand_bytes) <> 32 THEN
                v_diff := 1;
            ELSE
                FOR i IN 0..31 LOOP
                    v_diff := v_diff | (get_byte(v_stored_bytes, i) # get_byte(v_cand_bytes, i));
                END LOOP;
            END IF;

            IF v_diff <> 0 THEN
                UPDATE public.trainer_invitations
                   SET otp_attempts = otp_attempts + 1,
                       otp_hash = CASE WHEN otp_attempts + 1 >= p_max_attempts THEN NULL ELSE otp_hash END,
                       otp_expires_at = CASE WHEN otp_attempts + 1 >= p_max_attempts THEN NULL ELSE otp_expires_at END
                 WHERE id = v_inv.id;

                IF v_inv.otp_attempts + 1 >= p_max_attempts THEN
                    INSERT INTO public.audit_logs (
                        id, gym_id, user_id, action, entity_type, entity_id,
                        description, changes, created_at
                    ) VALUES (
                        gen_random_uuid(),
                        v_inv.gym_id,
                        NULL,
                        'TRAINER_OTP_LOCKED',
                        'trainer_invitation',
                        v_inv.id::text,
                        'Trainer onboarding invitation locked after maximum OTP attempts',
                        jsonb_build_object('email', lower(v_inv.email), 'attempts', v_inv.otp_attempts + 1),
                        v_now
                    );
                END IF;

                RETURN QUERY SELECT 'invalid_otp'::text, NULL::uuid;
                RETURN;
            END IF;

            v_email := lower(btrim(v_inv.email));
            IF EXISTS (
                SELECT 1
                  FROM public.users AS u
                 WHERE lower(u.email) = v_email
            ) THEN
                RETURN QUERY SELECT 'email_conflict'::text, NULL::uuid;
                RETURN;
            END IF;

            BEGIN
                INSERT INTO public.users (
                    id, full_name, email, hashed_password,
                    is_active, is_super_admin, created_at
                ) VALUES (
                    p_new_user_id,
                    v_inv.full_name,
                    v_email,
                    p_hashed_password,
                    true,
                    false,
                    v_now
                );
            EXCEPTION
                WHEN unique_violation THEN
                    RETURN QUERY SELECT 'email_conflict'::text, NULL::uuid;
                    RETURN;
            END;

            v_gym_user_id := gen_random_uuid();
            INSERT INTO public.gym_users (
                id, gym_id, user_id, role, is_active, created_at, updated_at
            ) VALUES (
                v_gym_user_id,
                v_inv.gym_id,
                p_new_user_id,
                'trainer',
                true,
                v_now,
                v_now
            );

            UPDATE public.trainer_invitations
               SET consumed_at = v_now,
                   otp_hash = NULL,
                   otp_expires_at = NULL
             WHERE id = v_inv.id;

            INSERT INTO public.audit_logs (
                id, gym_id, user_id, action, entity_type, entity_id,
                description, changes, created_at
            ) VALUES (
                gen_random_uuid(),
                v_inv.gym_id,
                p_new_user_id,
                'TRAINER_ACTIVATED',
                'gym_user',
                v_gym_user_id::text,
                'Trainer account activated for ' || v_email,
                jsonb_build_object(
                    'role', 'trainer',
                    'email', v_email,
                    'invitation_id', v_inv.id::text
                ),
                v_now
            );

            RETURN QUERY SELECT 'activated'::text, p_new_user_id;
        END
        $function$
        """
    )

    for fn_signature in (
        "gymos_private.prepare_trainer_otp_send(uuid, text, text, bigint, bigint, integer, integer, integer, text, integer, text, text)",
        "gymos_private.rollback_trainer_otp_send(uuid, text, text, bigint, text, bigint, bigint, integer, bigint, text, integer, text, text)",
        "gymos_private.verify_trainer_otp_and_activate(uuid, text, text, uuid, text, bigint, integer, text, integer, text, text)",
    ):
        op.execute(f"ALTER FUNCTION {fn_signature} OWNER TO gymos_security_definer")
        op.execute(
            f"REVOKE ALL ON FUNCTION {fn_signature} FROM PUBLIC, gymos_app, gymos_runtime, gymos_platform_runtime"
        )
        op.execute(f"GRANT EXECUTE ON FUNCTION {fn_signature} TO gymos_platform_admin")

    # 6. Assignment-level and role-level RLS policies for Trainer isolation.
    # gym_users: Trainers only see their own row; Owners can update trainer is_active.
    op.execute(
        """
        CREATE POLICY gym_users_app_select_role_guard
        ON public.gym_users
        AS RESTRICTIVE FOR SELECT TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
            OR user_id = (SELECT NULLIF(gymos_private.tenant_claim('user_id'), '')::uuid)
        )
        """
    )
    op.execute("DROP POLICY gym_users_app_update_role_guard ON public.gym_users")
    op.execute(
        """
        CREATE POLICY gym_users_app_update_role_guard
        ON public.gym_users
        AS RESTRICTIVE FOR UPDATE TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) = 'owner'
            AND role IN ('manager', 'receptionist', 'trainer')
        )
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) = 'owner'
            AND role IN ('manager', 'receptionist', 'trainer')
        )
        """
    )

    # members: Trainers only read assigned members and cannot write members.
    op.execute(
        """
        CREATE POLICY members_app_trainer_select_guard
        ON public.members
        AS RESTRICTIVE FOR SELECT TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
            OR (
                (SELECT gymos_private.tenant_claim('user_role')) = 'trainer'
                AND trainer_user_id = (SELECT NULLIF(gymos_private.tenant_claim('user_id'), '')::uuid)
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY members_app_insert_role_guard
        ON public.members
        AS RESTRICTIVE FOR INSERT TO gymos_app
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY members_app_update_role_guard
        ON public.members
        AS RESTRICTIVE FOR UPDATE TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        """
    )

    # member_memberships: Trainers only read memberships of assigned members and cannot write.
    op.execute(
        """
        CREATE POLICY member_memberships_app_trainer_select_guard
        ON public.member_memberships
        AS RESTRICTIVE FOR SELECT TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
            OR (
                (SELECT gymos_private.tenant_claim('user_role')) = 'trainer'
                AND EXISTS (
                    SELECT 1
                      FROM public.members AS m
                     WHERE m.id = member_memberships.member_id
                       AND m.gym_id = member_memberships.gym_id
                       AND m.trainer_user_id = (SELECT NULLIF(gymos_private.tenant_claim('user_id'), '')::uuid)
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY member_memberships_app_insert_role_guard
        ON public.member_memberships
        AS RESTRICTIVE FOR INSERT TO gymos_app
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY member_memberships_app_update_role_guard
        ON public.member_memberships
        AS RESTRICTIVE FOR UPDATE TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        """
    )

    # attendance: Trainers only read attendance of assigned members and cannot write.
    op.execute(
        """
        CREATE POLICY attendance_app_trainer_select_guard
        ON public.attendance
        AS RESTRICTIVE FOR SELECT TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
            OR (
                (SELECT gymos_private.tenant_claim('user_role')) = 'trainer'
                AND EXISTS (
                    SELECT 1
                      FROM public.members AS m
                     WHERE m.id = attendance.member_id
                       AND m.gym_id = attendance.gym_id
                       AND m.trainer_user_id = (SELECT NULLIF(gymos_private.tenant_claim('user_id'), '')::uuid)
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY attendance_app_insert_role_guard
        ON public.attendance
        AS RESTRICTIVE FOR INSERT TO gymos_app
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY attendance_app_update_role_guard
        ON public.attendance
        AS RESTRICTIVE FOR UPDATE TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        """
    )

    # Financial, plans, and audit tables: deny Trainer access at RLS layer as defense in depth.
    op.execute(
        """
        CREATE POLICY payments_app_role_guard
        ON public.payments
        AS RESTRICTIVE FOR ALL TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY expenses_app_role_guard
        ON public.expenses
        AS RESTRICTIVE FOR ALL TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager')
        )
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY membership_plans_app_role_guard
        ON public.membership_plans
        AS RESTRICTIVE FOR ALL TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY audit_logs_app_role_guard
        ON public.audit_logs
        AS RESTRICTIVE FOR ALL TO gymos_app
        USING (
            (SELECT gymos_private.tenant_claim('user_role')) = 'owner'
        )
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager', 'receptionist')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY notifications_app_insert_role_guard
        ON public.notifications
        AS RESTRICTIVE FOR INSERT TO gymos_app
        WITH CHECK (
            (SELECT gymos_private.tenant_claim('user_role')) IN ('owner', 'manager')
        )
        """
    )


def downgrade() -> None:
    trainer_rows = op.get_bind().exec_driver_sql(
        "SELECT count(*) FROM public.gym_users WHERE role = 'trainer'"
    ).scalar_one()
    assigned_members = op.get_bind().exec_driver_sql(
        "SELECT count(*) FROM public.members WHERE trainer_user_id IS NOT NULL"
    ).scalar_one()
    invitation_rows = op.get_bind().exec_driver_sql(
        "SELECT count(*) FROM public.trainer_invitations"
    ).scalar_one()
    if trainer_rows or assigned_members or invitation_rows:
        raise RuntimeError(
            "Trainer accounts, assignments, or invitations exist; "
            "refusing destructive downgrade. Preserve or remove this data explicitly first."
        )
    op.execute("DROP POLICY IF EXISTS notifications_app_insert_role_guard ON public.notifications")
    op.execute("DROP POLICY IF EXISTS audit_logs_app_role_guard ON public.audit_logs")
    op.execute("DROP POLICY IF EXISTS membership_plans_app_role_guard ON public.membership_plans")
    op.execute("DROP POLICY IF EXISTS expenses_app_role_guard ON public.expenses")
    op.execute("DROP POLICY IF EXISTS payments_app_role_guard ON public.payments")

    op.execute("DROP POLICY IF EXISTS attendance_app_update_role_guard ON public.attendance")
    op.execute("DROP POLICY IF EXISTS attendance_app_insert_role_guard ON public.attendance")
    op.execute("DROP POLICY IF EXISTS attendance_app_trainer_select_guard ON public.attendance")

    op.execute("DROP POLICY IF EXISTS member_memberships_app_update_role_guard ON public.member_memberships")
    op.execute("DROP POLICY IF EXISTS member_memberships_app_insert_role_guard ON public.member_memberships")
    op.execute("DROP POLICY IF EXISTS member_memberships_app_trainer_select_guard ON public.member_memberships")

    op.execute("DROP POLICY IF EXISTS members_app_update_role_guard ON public.members")
    op.execute("DROP POLICY IF EXISTS members_app_insert_role_guard ON public.members")
    op.execute("DROP POLICY IF EXISTS members_app_trainer_select_guard ON public.members")

    op.execute("DROP POLICY IF EXISTS gym_users_app_update_role_guard ON public.gym_users")
    op.execute(
        """
        CREATE POLICY gym_users_app_update_role_guard
        ON public.gym_users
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
    op.execute("DROP POLICY IF EXISTS gym_users_app_select_role_guard ON public.gym_users")

    for fn_signature in (
        "gymos_private.verify_trainer_otp_and_activate(uuid, text, text, uuid, text, bigint, integer, text, integer, text, text)",
        "gymos_private.rollback_trainer_otp_send(uuid, text, text, bigint, text, bigint, bigint, integer, bigint, text, integer, text, text)",
        "gymos_private.prepare_trainer_otp_send(uuid, text, text, bigint, bigint, integer, integer, integer, text, integer, text, text)",
    ):
        op.execute(f"DROP FUNCTION IF EXISTS {fn_signature}")

    op.execute(
        "REVOKE INSERT ON TABLE public.users, public.gym_users, public.audit_logs FROM gymos_security_definer"
    )
    op.execute(
        "REVOKE SELECT, UPDATE ON TABLE public.trainer_invitations FROM gymos_security_definer"
    )

    op.execute("DROP POLICY IF EXISTS trainer_invitations_app_update ON public.trainer_invitations")
    op.execute("DROP POLICY IF EXISTS trainer_invitations_app_insert ON public.trainer_invitations")
    op.execute("DROP POLICY IF EXISTS trainer_invitations_app_select ON public.trainer_invitations")
    op.execute("DROP POLICY IF EXISTS trainer_invitations_owner_guard ON public.trainer_invitations")
    op.execute("DROP POLICY IF EXISTS trainer_invitations_gym_guard ON public.trainer_invitations")
    op.execute("DROP INDEX IF EXISTS public.ix_trainer_invitations_gym_email")
    op.drop_index("ix_trainer_invitations_gym_id", table_name="trainer_invitations")
    op.drop_table("trainer_invitations")

    op.execute("DROP TRIGGER IF EXISTS trg_gym_users_guard_trainer_assignment ON public.gym_users")
    op.execute("DROP TRIGGER IF EXISTS trg_members_enforce_trainer_role ON public.members")
    op.execute("DROP FUNCTION IF EXISTS gymos_private.guard_trainer_gym_user_changes()")
    op.execute("DROP FUNCTION IF EXISTS gymos_private.enforce_member_trainer_role()")

    op.drop_constraint("fk_members_trainer_gym_user", "members", type_="foreignkey")
    op.drop_index("ix_members_gym_id_trainer_user_id", table_name="members")
    op.drop_index("ix_members_trainer_user_id", table_name="members")
    op.drop_column("members", "trainer_user_id")

    op.drop_constraint("ck_gym_users_role", "gym_users", type_="check")
    op.create_check_constraint(
        "ck_gym_users_role",
        "gym_users",
        "role IN ('owner', 'manager', 'receptionist')",
    )
