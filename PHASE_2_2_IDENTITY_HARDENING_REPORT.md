# GymOS Phase 2.2 — Database Identity Boundary Hardening

## Scope and result

Source-level changes were made to fail closed on unscoped SQLAlchemy sessions and to validate the complete Docker published-port map. Focused in-memory and static checks were performed. No database or Docker operation was performed, and pytest was not run.

## Files changed

- `backend/app/db/database.py`
- `backend/app/db/safety.py`
- `backend/tests/test_database_identity_boundaries.py`
- `PHASE_2_2_IDENTITY_HARDENING_REPORT.md`

The worktree already contained other uncommitted GymOS files before this task. Those files were left unchanged by this task.

## Findings addressed

### Fail-closed database sessions

`apply_database_role()` now checks the engine identity and transaction context before issuing `SET LOCAL ROLE` or signed-context SQL:

- An `APP` session requires a gym context and rejects any platform context.
- A `PLATFORM` session requires a platform context and rejects any gym context.
- An unknown/unapproved engine identity is rejected.
- Mixed gym/platform context remains rejected.

Legitimate scoped paths were inspected and retained. Gym token resolution sets tenant context before its first identity query. Platform login calls `set_platform_auth_context()` before the login lookup; platform registration sets its registration context before the first flush. Platform identity resolution establishes platform context before its first user query. Permission-guarded gym and Super Admin routes establish their respective contexts through dependencies. The manager and receptionist setup scripts call `set_tenant_context()` before database work.

### Strict Docker port validation

`inspect_test_container()` now delegates to `_has_exact_approved_port_binding()`. The helper inspects all port-map entries and accepts only one published binding overall: `5432/tcp` at `127.0.0.1:54329`. It rejects extra published ports, multiple bindings, non-loopback addresses, missing bindings, malformed objects, missing fields, and non-list binding data. Docker’s `null` or empty values for unpublished ports are ignored as non-published entries.

### Identity-boundary test coverage

`test_database_identity_boundaries.py` now includes cases for:

- Runtime and platform engines rejecting `gymos_dev` as an incorrect login.
- Migration engine rejection of both an arbitrary administrator and `gymos_dev`.
- Test identity mapping to `gymos_runtime`, `gymos_platform_runtime`, and `gymos_migrator`.
- Legacy `DB_USER` failing to substitute for APP, PLATFORM, or MIGRATION settings.
- Runtime settings refusing a fallback to the migration login.
- Runtime/platform context exchange rejection.
- Unscoped APP, PLATFORM, and unknown-engine sessions failing before any fake driver call.
- Retention of gym, platform authentication, platform identity, and platform registration context setup.
- Seven pure port-map cases, including malformed data missing `HostPort`.

### Migration engine boundary

Static call-site review found the migration engine used by Alembic (`backend/migrations/env.py`), guarded test setup (`backend/tests/conftest.py` and `backend/app/db/safety.py`), and migration-focused tests. No FastAPI route imports the migration database module or factory. Runtime engine construction uses APP/PLATFORM settings and role pins; no runtime fallback to `gymos_migrator` was found. Migration identity validation remains unchanged.

## Validation performed

- Python AST parsed **21** backend source, route, migration-entrypoint, fixture, and test files successfully.
- **7/7** in-memory port-validator cases passed by extracting and executing only the pure helper and the literal cases from the new parametrized test. No Docker code was executed.
- **9/9** fake-connection simulations passed for unscoped/mismatched/unknown contexts and the four legitimate context modes. Fake driver calls were recorded in memory; no SQL was sent to a database.
- In-memory source-function checks passed for the three test identity mappings, all three pinned engine usernames rejecting `gymos_dev` and accepting their designated role, and legacy-setting fallback rejection for APP/PLATFORM/MIGRATION.
- Static AST inspection found **0** FastAPI route imports of the migration engine factory.
- `git diff --check` reported no whitespace errors. Git emitted informational LF-to-CRLF notices for pre-existing modified files.
- Targeted whitespace scan: **0** trailing-whitespace lines. High-risk secret-pattern scan: **0** matches.

These were static or in-memory checks, **not pytest results**. No pytest test was executed.

## Remaining limitations and blockers

1. The SQLAlchemy callback was exercised as an extracted function with fake connections. The actual SQLAlchemy event lifecycle and PostgreSQL driver behavior were not run or verified.
2. The existing `backend/tests/conftest.py` exposes `db_session` from `SessionLocal()` without setting a default tenant context. `test_tenant_isolation.py` has explicit signed-context helpers, but `test_expense_workflow_security.py`, `test_database_security_integration.py`, `test_member_status_authorization.py`, and `test_rbac_and_staff.py` also consume `db_session`. Their direct database operations must be reviewed and scoped before pytest; the new guard is expected to reject any first SQL call from those sessions without context. No default context was added because that would risk weakening tenant isolation.
3. No Gym A/Gym B RLS behavior, PostgreSQL role behavior, database connection behavior, migration compatibility, or application integration was verified.

The project is **not declared ready for database testing** by this report. Address the unscoped test-fixture consumers and obtain separate approval before any database-backed verification.

## Explicit safety confirmation

No PostgreSQL connection, SQL execution, psql command, Docker command/API operation, Alembic command, migration, pytest run, application/service startup, credential change, deployment, production/Supabase access, or Sony TV Center access occurred.
