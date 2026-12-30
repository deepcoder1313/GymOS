"""Static contracts for migration ordering and approved identity boundaries.

These tests inspect source only. They do not establish PostgreSQL behavior.
"""
import ast
import re
from pathlib import Path




BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / 'migrations' / 'versions'
C3_PATH = MIGRATIONS_DIR / 'c3d4e5e6f6a8_harden_rls_and_grants.py'


def _revision_metadata(path: Path) -> tuple[str | None, str | None]:
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    values: dict[str, object] = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id in {'revision', 'down_revision'}:
                values[node.target.id] = ast.literal_eval(node.value)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id in {'revision', 'down_revision'}:
                values[target.id] = ast.literal_eval(node.value)

    revision = values.get('revision')
    parent = values.get('down_revision')
    return (
        revision if isinstance(revision, str) else None,
        parent if isinstance(parent, str) else None,
    )


def _module_tuple_constant(path: Path, name: str) -> tuple:
    """Resolve simple top-level tuple constants without importing migration code."""
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    assignments = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                assignments[target.id] = node.value

    def evaluate(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return evaluate(assignments[node.id])
        if isinstance(node, ast.Starred):
            return evaluate(node.value)
        if isinstance(node, (ast.Tuple, ast.List)):
            values = []
            for element in node.elts:
                value = evaluate(element)
                if isinstance(element, ast.Starred):
                    values.extend(value)
                else:
                    values.append(value)
            return tuple(values)
        raise ValueError(f"Unsupported static tuple expression: {type(node).__name__}")

    value = evaluate(assignments[name])
    if not isinstance(value, tuple):
        raise ValueError(f"{name} is not a tuple constant")
    return value


def test_migration_graph_is_linear_and_c3_is_head():
    metadata = [_revision_metadata(path) for path in MIGRATIONS_DIR.glob('*.py')]
    revisions = [revision for revision, _ in metadata]
    assert len(revisions) == len(set(revisions))

    expected_order = [
        'c6bec6730eb5',
        '25abe27afa76',
        '1df81cd4bd5a',
        'fb07c687260c',
        'b4e3c2282069',
        '89eb4e629053',
        '994e3661315d',
        'f2943746b0eb',
        'aec8bda80b37',
        '70efb18856d0',
        '533f7c7167df',
        'a1b2c3d4e5f6',
        'b2c3d4e5f6a7',
        'c3d4e5e6f6a8',
    ]
    assert len(metadata) == len(expected_order)
    assert set(revisions) == set(expected_order)

    parent_by_revision = dict(metadata)
    assert parent_by_revision[expected_order[0]] is None
    assert all(
        parent_by_revision[revision] == expected_order[index - 1]
        for index, revision in enumerate(expected_order[1:], start=1)
    )
    assert _revision_metadata(C3_PATH) == ('c3d4e5e6f6a8', 'b2c3d4e5f6a7')


def test_migration_identity_source_contract_is_nonprivileged_and_role_split():
    identity_source = (
        BACKEND_DIR / 'app' / 'db' / 'migration_database.py'
    ).read_text(encoding='utf-8')
    c3_source = C3_PATH.read_text(encoding='utf-8')

    assert 'MIGRATION_LOGIN_ROLE = "gymos_migrator"' in identity_source
    assert 'SCHEMA_OWNER_ROLE = "gymos_schema_owner"' in identity_source
    assert 'f"{prefix}_is_superuser": False' in identity_source
    assert 'f"{prefix}_bypass_rls": False' in identity_source
    assert 'validate_migration_owner_identity' in identity_source
    assert 'session_user' in identity_source
    assert 'current_user' in identity_source

    # C3 is explicitly out of scope for Phase 1. Keep these as target-state
    # assertions so the still-unrefactored migration cannot be mistaken for
    # satisfying the approved identity architecture.
    assert 'C3 must run only as the approved gymos_migrator superuser' not in c3_source
    assert 'CREATE ROLE gymos_security_definer' not in c3_source
    # C3 contains these two legacy runtime membership edges.
    # They are valid edges in the approved three-edge role graph;
    # the authoritative complete graph is checked separately.
    assert 'GRANT gymos_app TO gymos_runtime' in c3_source
    assert 'GRANT gymos_platform_admin TO gymos_platform_runtime' in c3_source


def test_c3_legacy_source_forces_rls_on_alembic_metadata():
    """Characterize C3's known metadata-RLS defect; this is not approval."""
    source = C3_PATH.read_text(encoding='utf-8')

    # C3 includes Alembic metadata in its legacy policy-management list.
    assert 'alembic_version' in _module_tuple_constant(
        C3_PATH, 'ALL_PUBLIC_TABLES'
    )
    assert 'alembic_version' in _module_tuple_constant(
        C3_PATH, 'POLICY_TABLES'
    )

    # C3 explicitly enables and forces RLS on Alembic metadata.
    sql_literals = [
        node.value
        for node in ast.walk(ast.parse(source, filename=str(C3_PATH)))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    normalized_literals = [
        re.sub(r"\s+", " ", value).upper()
        for value in sql_literals
    ]

    for mode in ('ENABLE', 'FORCE'):
        assert any(
            f'ALTER TABLE PUBLIC.ALEMBIC_VERSION {mode} ROW LEVEL SECURITY'
            in value
            for value in normalized_literals
        )

def test_c3_legacy_source_contains_known_broad_privilege_revocations():
    """Characterize C3's known broad-revocation defect; this is not approval."""
    source = C3_PATH.read_text(encoding='utf-8')

    # C3 enumerates every non-system schema, not only GymOS-managed schemas.
    assert 'FOR schema_name IN' in source
    assert "WHERE nspname <> 'information_schema'" in source
    assert "AND left(nspname, 3) <> 'pg_'" in source

    # The legacy loop revokes four object classes from five GymOS roles.
    roles = (
        'gymos_app',
        'gymos_platform_admin',
        'gymos_runtime',
        'gymos_platform_runtime',
        'gymos_security_definer',
    )

    revocations = (
        'REVOKE ALL PRIVILEGES ON SCHEMA %I FROM',
        'REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM',
        'REVOKE ALL ON ALL SEQUENCES IN SCHEMA %I FROM',
        'REVOKE ALL ON ALL FUNCTIONS IN SCHEMA %I FROM',
    )

    for role in roles:
        for revocation in revocations:
            assert f"EXECUTE format('{revocation} {role}'" in source

    # This separate legacy statement also changes PUBLIC's schema privilege.
    assert 'REVOKE CREATE ON SCHEMA public FROM PUBLIC' in source



def test_c3_legacy_membership_helper_is_source_checked():
    """Characterize C3's legacy two-edge membership helper without importing it."""
    tree = ast.parse(
        C3_PATH.read_text(encoding='utf-8'),
        filename=str(C3_PATH),
    )

    helper = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == '_membership_catalog_is_exact'
    )

    # The helper converts rows into a set of tuples.
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == 'set'
        for node in ast.walk(helper)
    )

    # Granted state requires exact equality; pre-grant state allows a subset.
    comparisons = [
        node
        for node in ast.walk(helper)
        if isinstance(node, ast.Compare)
    ]
    assert any(
        isinstance(node.ops[0], ast.Eq)
        and isinstance(node.comparators[0], ast.Name)
        and node.comparators[0].id == 'EXPECTED_APP_MEMBERSHIPS'
        for node in comparisons
        if node.ops and node.comparators
    )
    assert any(
        isinstance(node.ops[0], ast.Attribute)
        and node.ops[0].attr == 'issubset'
        and isinstance(node.comparators[0], ast.Name)
        and node.comparators[0].id == 'EXPECTED_APP_MEMBERSHIPS'
        for node in comparisons
        if node.ops and node.comparators
    )

    source = C3_PATH.read_text(encoding='utf-8')
    assert "('gymos_app', RUNTIME_LOGIN_ROLE, False, True, False)" in source
    assert "(PLATFORM_GROUP_ROLE, PLATFORM_LOGIN_ROLE, False, True, False)" in source

    # Legacy C3 implementation only; this is NOT the approved three-edge graph.
    assert 'granted_role.oid = membership.roleid' in source
    assert 'grantee.oid = membership.member' in source
    assert 'membership.inherit_option' in source
    assert 'membership.set_option' in source
    assert 'membership.admin_option' in source
    assert 'granted_role.rolname IN ({guarded_roles})' in source
    assert 'grantee.rolname IN ({guarded_roles})' in source

    assert all(
        role in source
        for role in (
            'gymos_runtime',
            'gymos_platform_runtime',
            'gymos_app',
            'gymos_platform_admin',
            'gymos_security_definer',
            'gymos_migrator',
        )
    )

    upgrade_source = source[source.index('def upgrade()'):]
    assert (
        upgrade_source.index('_assert_role_memberships(granted=False)')
        < upgrade_source.index('op.execute(')
    )



def test_c3_policy_catalog_and_canonical_shape_are_source_checked():
    source = C3_PATH.read_text(encoding='utf-8')
    assert 'FROM pg_policies' in source
    assert 'AS RESTRICTIVE' in source
    assert 'AS PERMISSIVE' in source
    assert "p.cmd <> e.command" in source
    assert 'p.permissive <> e.permissive' in source
    assert 'p.roles <> ARRAY[e.target_role]::name[]' in source
    assert "gymos_private.tenant_claim('gym_id')" in source
    assert "p.with_check, '') NOT LIKE '%tenant_claim%'" in source
    assert 'CREATE FUNCTION gymos_private.tenant_claim' in source
    assert 'CREATE FUNCTION gymos_private.platform_claim' in source
    assert 'CREATE FUNCTION gymos_private.registration_claim' in source
    assert 'CREATE FUNCTION gymos_private.lookup_login_account' in source
    assert "key_name = 'application_signing_v1'" in source
    assert 'platform-registration-v1|' in source
    assert 'GRANT EXECUTE ON FUNCTION gymos_private.registration_claim(text)' in source
    assert "id = NULLIF(current_setting('app.registration_gym_id', true), '')::uuid" not in source
    assert "id = NULLIF(current_setting('app.registration_user_id', true), '')::uuid" not in source
    assert 'gym_users_app_insert_role_guard' in source
    assert 'gym_users_app_update_role_guard' in source
    assert "tenant_claim('user_role')) = 'owner'" in source
    assert 'users_gym_select_guard' in source
    assert 'users_gym_insert_guard' in source
    assert 'users_gym_update_guard' in source


def test_c3_rls_and_app_grants_cover_only_expected_tables_and_operations():
    source = C3_PATH.read_text(encoding='utf-8')
    for table_name in (
        'attendance', 'audit_logs', 'expenses', 'member_memberships',
        'members', 'membership_plans', 'notifications', 'payments',
    ):
        assert f"'{table_name}'" in source
    assert "ALTER TABLE public.{table_name} FORCE ROW LEVEL SECURITY" in source
    assert 'GRANT SELECT ON TABLE public.gyms TO gymos_app' in source
    assert 'GRANT SELECT (id, full_name, email, is_active, is_super_admin, created_at)' in source
    assert "has_column_privilege(\n                'gymos_app', 'public.users', 'hashed_password', 'SELECT'" in source
    assert 'GRANT SELECT (id, full_name, email, hashed_password, is_active, ' not in source
    assert "'gymos_platform_admin', 'public.users', 'hashed_password', 'SELECT'" in source
    assert 'platform application role can read password hashes outside the lookup function' in source
    assert 'GRANT SELECT, INSERT, UPDATE ON TABLE public.gym_users TO gymos_app' in source
    assert 'GRANT SELECT, INSERT ON TABLE public.audit_logs TO gymos_app' in source
    assert 'TRUNCATE' in source
    assert 'has_table_privilege' in source
    assert 'REVOKE ALL ON TABLE public.{table_name} FROM gymos_app' in source
    # C3's dynamic schema-wide sequence revocation is characterized separately.
    # This assertion only confirms there is no additional hard-coded public-only form.
    assert 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM gymos_app' not in source
    assert 'FROM service_role' not in source
    assert 'TO service_role' not in source
    assert 'Table-level REVOKE ALL does not remove column-level ACLs' in source
    assert "JOIN pg_attribute AS a ON a.attrelid = c.oid" in source
    assert "REVOKE %s (%I) ON TABLE public.%I FROM PUBLIC" in source
    assert "'gymos_platform_runtime'" in source
    assert 'FastAPI database groups have privileges on an unmodeled public relation' in source
    assert "has_column_privilege('gymos_platform_admin'" in source


def test_c3_keeps_core_platform_path_separate_from_gym_scoped_app_role():
    source = C3_PATH.read_text(encoding='utf-8')
    core_block = source.split('for table_name in CORE_TABLES:', 1)[1].split(
        '_create_core_table_policies(', 1
    )[0]
    assert "ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY" in core_block
    assert "ALTER TABLE public.{table_name} FORCE ROW LEVEL SECURITY" in core_block
    assert 'gyms_platform_select' in source
    assert 'users_platform_select_guard' in source
    assert 'SET LOCAL ROLE gymos_app' in Path(
        BACKEND_DIR / 'app' / 'db' / 'database.py'
    ).read_text(encoding='utf-8')


def test_c3_adds_same_gym_constraints_for_operational_references():
    source = C3_PATH.read_text(encoding='utf-8')
    for constraint in (
        'fk_member_memberships_gym_member',
        'fk_member_memberships_gym_plan',
        'fk_payments_gym_member',
        'fk_payments_gym_membership',
        'fk_attendance_gym_member',
        'fk_expenses_gym_created_by',
        'fk_expenses_gym_approved_by',
        'fk_expenses_gym_deleted_by',
    ):
        assert constraint in source
    assert 'uq_member_memberships_gym_member_id' in source
    assert "['gym_id', actor_column]" in source
    assert "['gym_id', 'user_id']" in source
    assert "['gym_id', 'member_id', 'membership_id']" in source


def test_c3_downgrade_refuses_to_leave_a_partial_security_rollback():
    tree = ast.parse(C3_PATH.read_text(encoding='utf-8'), filename=str(C3_PATH))
    downgrade = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == 'downgrade'
    )
    assert len(downgrade.body) == 1
    statement = downgrade.body[0]
    assert isinstance(statement, ast.Raise)
    assert isinstance(statement.exc, ast.Call)
    assert isinstance(statement.exc.func, ast.Name)
    assert statement.exc.func.id == 'RuntimeError'


def test_pre_c3_data_migrations_keep_the_legacy_role_and_expense_defaults():
    a1_path = MIGRATIONS_DIR / 'a1b2c3d4e5f6_add_rbac_staff_and_super_admin_columns.py'
    b2_path = MIGRATIONS_DIR / 'b2c3d4e5f6a7_add_expense_workflow_and_audit_changes.py'
    a1_source = a1_path.read_text(encoding='utf-8')
    b2_source = b2_path.read_text(encoding='utf-8')

    assert "UPDATE gym_users SET role = 'owner' WHERE role = 'gym_owner'" in a1_source
    assert "server_default=sa.text('false')" in a1_source
    assert "server_default=sa.text(\"'pending'\")" in b2_source
    assert "server_default=sa.text('false')" in b2_source


def test_alembic_uses_one_checked_connection_and_transaction_local_schema_owner():
    env_path = BACKEND_DIR / 'migrations' / 'env.py'
    source = env_path.read_text(encoding='utf-8')
    tree = ast.parse(source, filename=str(env_path))
    migration_runner = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == '_run_migrations_on_connection'
    )
    exception_handlers = [
        node for node in ast.walk(migration_runner)
        if isinstance(node, ast.ExceptHandler)
    ]
    assert len(exception_handlers) == 1
    assert any(
        isinstance(node, ast.Raise)
        for node in ast.walk(exception_handlers[0])
    )

    online_source = source.split('def _run_migrations_on_connection', 1)[1].split(
        'def run_migrations_online', 1
    )[0]

    ordered_contract = (
        'transaction_preexisted = connection.in_transaction()',
        'verify_test_database_identity("MIGRATION", connection=connection)',
        'verify_migration_identity(connection)',
        'connection.rollback()',
        'context.configure(',
        'connection=connection,',
        'transactional_ddl=True,',
        'with context.begin_transaction():',
        'SET LOCAL ROLE {SCHEMA_OWNER_ROLE}',
        'verify_migration_owner_identity(connection)',
        'context.run_migrations()',
    )
    positions = [online_source.index(contract) for contract in ordered_contract]
    assert positions == sorted(positions)
    assert 'SET ROLE gymos_schema_owner' not in source
    assert 'get_migration_engine()' not in online_source
    assert 'except BaseException:' in online_source
    assert 'if not transaction_preexisted and connection.in_transaction():' in online_source

    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == 'rollback'
        for node in ast.walk(exception_handlers[0])
    )

    online_entry = source.split('def run_migrations_online', 1)[1]
    assert 'config.attributes.get("connection")' in online_entry
    assert '_run_migrations_on_connection(supplied_connection, migration_engine)' in online_entry
    assert 'with migration_engine.connect() as connection:' in online_entry
    assert '_run_migrations_on_connection(connection, migration_engine)' in online_entry

    fixture_source = (BACKEND_DIR / 'tests' / 'conftest.py').read_text(encoding='utf-8')
    migration_fixture = fixture_source.split('def apply_test_migrations', 1)[1]
    # The fixture injects the connection; migrations/env.py performs
    # identity verification on that exact supplied connection.
    assert 'connection = engine.connect()' in migration_fixture
    assert 'alembic_cfg.attributes["connection"] = connection' in migration_fixture
    assert 'connection.close()' in migration_fixture
