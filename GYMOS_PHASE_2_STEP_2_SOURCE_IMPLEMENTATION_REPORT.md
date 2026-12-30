# GymOS Phase 2 Step 2 — Source Implementation Report

**Date:** 2026-12-15

**Verdict:** **PASS WITH CORRECTIONS — source architecture implemented. Database testing remains BLOCKED.**

This was source-only work. The migration and tenant test profiles remain disabled. No live database, Docker, migration, or application behavior is asserted.

## Executive summary

The test connection architecture now distinguishes two logical database profiles:

- `tenant` maps only to the APP and PLATFORM identities.
- `migrations` maps only to the MIGRATION identity.

Each profile has a separate target-variable namespace. Test connections must match a source-approved target map, a profile-specific identity, and the exact SQLAlchemy connect-parameter shape. The tenant and migration database names must differ. A process cannot switch profiles after authorization. The approved-target map and provisioned-profile allowlist are both empty, so neither profile can be enabled with environment variables alone.

Alembic now checks its dedicated migration engine and verifies the migration login on the same connection it gives to Alembic. It starts/reuses the transaction with explicit handling for a pre-existing SQLAlchemy transaction, executes `SET LOCAL ROLE gymos_schema_owner` within the migration transaction, verifies both PostgreSQL identities, and only then runs migrations. The test migration fixture passes that same connection through Alembic rather than opening an independent preflight connection.

No database name, credential, or new host was added as an approved target. The loopback host/port and Docker image/container/volume constants are historical source-level safety pins from the prior design; they do not verify current Docker state. Synthetic database labels in the new in-memory tests are test fixtures only and are not configured or provisioned.

## Files inspected

- `GYMOS_PHASE_2_STEP_1_FINAL_SOURCE_REVIEW_REPORT.md`
- `backend/app/db/safety.py`
- `backend/app/db/database.py`
- `backend/app/db/migration_database.py`
- `backend/app/db/context_signing.py`
- `backend/app/core/config.py`
- `backend/conftest.py`
- `backend/tests/conftest.py`
- `backend/migrations/env.py`
- `backend/tests/test_database_identity_boundaries.py`
- `backend/tests/test_migration_compatibility.py`
- `backend/tests/test_database_security_integration.py`
- `backend/tests/test_tenant_isolation.py`

Also inspected the relevant current Git diffs and searched backend source references for test-profile selectors, engine factories, Alembic connections, runtime identities, and schema-owner role handling. No `.env` values or credential values were read.

## Files modified by this task

- `backend/app/db/safety.py`
- `backend/app/db/database.py`
- `backend/migrations/env.py`
- `backend/tests/conftest.py`
- `backend/tests/test_database_identity_boundaries.py`
- `backend/tests/test_migration_compatibility.py`
- `GYMOS_PHASE_2_STEP_2_SOURCE_IMPLEMENTATION_REPORT.md` (this report)

These files already had pre-existing worktree changes or were already untracked. Their broader work was preserved. No migration file, C3, application route, `.env`, or deployment configuration was changed.

## Profile isolation implementation

### Exact logical configuration contract

The profile target selectors are:

| Profile | Target variables | Allowed identities |
| --- | --- | --- |
| `tenant` | `TEST_TENANT_DB_HOST`, `TEST_TENANT_DB_PORT`, `TEST_TENANT_DB_NAME` | APP (`gymos_runtime`) and PLATFORM (`gymos_platform_runtime`) |
| `migrations` | `TEST_MIGRATION_DB_HOST`, `TEST_MIGRATION_DB_PORT`, `TEST_MIGRATION_DB_NAME` | MIGRATION (`gymos_migrator`) |

Credentials remain identity-specific:

- `TEST_RUNTIME_DB_USER`, `TEST_RUNTIME_DB_PASSWORD`
- `TEST_PLATFORM_DB_USER`, `TEST_PLATFORM_DB_PASSWORD`
- `TEST_MIGRATION_DB_USER`, `TEST_MIGRATION_DB_PASSWORD`

Shared safety inputs remain `TEST_DB_CONTAINER_ID` and `TEST_DATABASE_CONTEXT_SIGNING_KEY`. The signing key is required for either profile because Settings and migration configuration consume the database context signing key; its value is never included in error messages.

No database names or passwords are supplied in this report. The source requires both profile targets to be explicit, pins their host and port to the existing loopback Docker contract, rejects equal database names, and compares both targets to `APPROVED_TEST_DATABASE_TARGETS`. That immutable source map is currently empty. `PROVISIONED_DATABASE_TEST_PROFILES` also remains empty. Both must receive separate review before any profile can be authorized.

The old shared `TEST_DB_NAME` target is no longer used as a profile target. The historical `gymos_test` database is not selected or approved by this implementation. The migration target is logically required to be a newly reviewed blank disposable database, while the tenant target is a separate disposable database. Blankness and disposability are properties that still require independent target provisioning and verification; they are not inferred from a database name.

### Fail-closed connection checks

- APP and PLATFORM are mapped only to the tenant profile; MIGRATION is mapped only to the migrations profile.
- `get_test_database_settings()` rejects an identity outside the selected profile and requires the identity's dedicated username.
- An authorized pytest process cannot change profiles after its selection is established.
- The SQLAlchemy `do_connect` gate permits only identities in the selected profile, exact host/port/database/user/password parameters, and no extra connection parameters or positional arguments.
- The DBAPI identity check now compares the connected database as well as login, server address, server port, and PostgreSQL major version against the selected profile.
- Target values must exactly match both profile-specific environment selectors and the separately reviewed source pin. Missing target values, an empty/unapproved pin, shared database names, and cross-profile identities fail closed.
- No generic `DATABASE_URL`, `DB_*`, Supabase URL, or other connection-string fallback was introduced. Existing unsupported URL/libpq/Docker override checks remain.
- Test-profile authorization still fails before Docker inspection because the provisioned allowlist is empty.

The old local Docker endpoint, expected container/image/volume, and pinned container-ID checks remain source-level checks. No Docker operation was performed, so current container identity and availability remain unknown.

## Alembic identity and transaction lifecycle

`backend/migrations/env.py` now follows this sequence on one connection:

1. Obtain the separately configured migration engine, which reads `MIGRATION_DB_*` outside pytest or the migration-profile test settings under an authorized test run.
2. If a caller supplies `Config.attributes["connection"]`, require that it belongs to the exact migration engine object. Otherwise, open one connection from that engine.
3. Record whether a SQLAlchemy transaction existed before verification.
4. In test mode, verify the selected migration profile's actual database identity on that same connection. Verify `session_user = current_user = gymos_migrator` and the required role attributes/membership graph on that connection.
5. If verification began a transaction and no caller transaction existed beforehand, roll back that read-only preflight before Alembic configures its transaction context. Do not commit or roll back a caller-owned transaction.
6. Configure Alembic with the same connection and `transactional_ddl=True`.
7. Inside `context.begin_transaction()`, execute `SET LOCAL ROLE gymos_schema_owner`, verify `session_user = gymos_migrator` and `current_user = gymos_schema_owner`, and then run migrations on that same connection.
8. Alembic's transaction context completes the internally owned migration transaction. With a caller-owned transaction, control remains with that caller; the local role remains transaction-local until the caller completes it.

No session-level `SET ROLE`, second migration connection, new PostgreSQL grant, or migration-source change was introduced. Offline mode remains disabled. Alembic's version-table creation and updates occur only after the schema-owner switch because `context.run_migrations()` follows the switch and verification.

The test fixture now creates one connection from `get_migration_engine()`, supplies it through Alembic's config attributes, and closes it in `finally`. It no longer opens a separate test identity connection before `command.upgrade()`.

## Static/in-memory test coverage added

Unexecuted coverage was added or extended in:

- `backend/tests/test_database_identity_boundaries.py`
  - Exact, distinct tenant and migration target pins.
  - Missing, unknown, shared, and unpinned profile targets.
  - Profile-to-identity mapping and cross-profile identity rejection.
  - Global SQLAlchemy guard rejection of a migration identity under the tenant profile.
  - Profile authorization cannot switch after selection.
  - The provisioned-profile allowlist and source target map remain empty.
  - Existing role separation, legacy generic-variable rejection, signed-context behavior, and no-autouse fixture checks remain in place.
- `backend/tests/test_migration_compatibility.py`
  - Static source ordering for test-target and migrator checks, transaction handling, `context.configure` connection reuse, transaction-local role switch, owner verification, and migration execution.
  - Static checks for an externally supplied connection, exact migration-engine use, fixture connection injection, and exception propagation.

These are source-level or in-memory pytest tests. They were **not run**. The real PostgreSQL integration modules `test_database_security_integration.py` and `test_tenant_isolation.py` remain database-backed and were not executed.

## Verified facts versus assumptions

### Source-verified

- `get_migration_engine()` remains separate from FastAPI APP and PLATFORM engine factories.
- Route/database separation and runtime signed-context code were not changed.
- Migration identity validation already checks the expected nonprivileged login/schema-owner attributes and protected-role memberships before and after the switch.
- Alembic now uses one checked migration-engine connection and `SET LOCAL ROLE` in its migration transaction.
- Default pytest collection remains opt-in for database work; the explicit migration fixture remains non-autouse and performs no global cleanup.
- C3 and all migration files were left unchanged.

### Not verified at runtime

- PostgreSQL 16 catalog visibility and the exact role-membership behavior for the approved `SET LOCAL ROLE` path.
- SQLAlchemy transaction state and Alembic `begin_transaction()` behavior with the installed runtime versions, including externally managed transactions.
- That the future migration database is actually blank and disposable, or the tenant database is isolated from it.
- Current Docker endpoint, container ID, published port, image health, volume, PostgreSQL server identity, RLS, or Gym A/Gym B isolation.
- C3 compatibility with the proposed target databases or schema-owner ownership.

The source lifecycle is designed around PostgreSQL transactional DDL and SQLAlchemy's tracked `Connection.in_transaction()` state. The Alembic implementation/version-specific behavior remains unverified because no Python or runtime inspection was permitted.

## Remaining blockers and security risks

1. **No profiles are enabled.** The provisioned-profile allowlist and approved target map are empty by design.
2. **No actual target is identified.** A separate review must provide and pin distinct database names for a blank migration database and a disposable tenant test database. The existing historical `gymos_test` target is not accepted as either new target.
3. **Blankness is not established by source.** A target name does not prove a database is empty; provisioning must verify that property before it is pinned or used.
4. **Docker metadata is historical only.** The expected local endpoint/container constants do not verify present Docker state.
5. **Alembic semantics are source-reviewed only.** An approved local PostgreSQL 16 test must verify actual `session_user`, `current_user`, role switch, transaction rollback, version-table owner, and completion behavior.
6. **No RLS result is claimed.** Only isolated Gym A/Gym B database-layer tests can establish tenant isolation.
7. **External transaction ownership remains with the caller.** A caller that injects an already-active transaction must commit or roll it back after Alembic returns or raises. The environment does not silently take ownership.

## Git status preservation

- Before this task: **18 modified tracked paths and 39 untracked entries**. This was the pre-existing worktree; no cleanup or reset was performed.
- After the source edits and this report: **18 modified tracked paths and 40 untracked entries** (confirmed). The additional untracked item is this report. The same existing tracked/untracked paths remain; the six source files listed above were already modified or untracked before this task.
- No staging, commit, push, reset, stash, clean, or discard operation occurred.

## Operation ledger

| Operation | Count/result |
| --- | ---: |
| Source files modified | 6 |
| Report files created | 1 |
| Tests executed | 0 |
| Python execution or runtime imports | 0 |
| Syntax checks | 0 |
| SQL executed | 0 |
| Database connections | 0 |
| Alembic commands or migrations | 0 |
| Docker commands or API operations | 0 |
| Application/service startup | 0 |
| Commits, pushes, or deployments | 0 |

Read-only source, diff, and repository-status inspection was performed. `git diff --check` passed with no whitespace errors; Git emitted existing LF-to-CRLF working-copy notices. No test result or PostgreSQL behavior is claimed.

## Exact next recommended step

Review this source diff and approve a separate target-definition review that identifies a new blank disposable migration database and a separate disposable tenant integration database. Only after those targets, Docker metadata, and secret-delivery boundaries are independently reviewed should a later authorized source change pin them and populate the provisioned-profile allowlist. Database provisioning, migrations, pytest, application startup, and tenant isolation verification each require their own authorization.
