# GymOS — Phase 2, Step 1 Safe Pytest Architecture Report

**Date:** 2026-12-15  
**Scope:** Step 1 only; source changes and static review.  
**Runtime verification:** Not performed.  
**Status:** Default pytest is source-level fail-closed; database profiles remain unprovisioned and blocked.

## Summary

The previous test setup performed database and Docker work before test bodies: the backend root `conftest.py` forced test configuration and had an autouse database identity fixture; `backend/tests/conftest.py` imported the application and Alembic at collection, migrated automatically, and truncated all application tables after every test. `database.py` and `config.py` also invoked test configuration while importing, which could inspect Docker and require test database variables during collection.

Step 1 removes those implicit paths. Default pytest now has a static test-source scan, marks database integration modules for skipping, and installs a SQLAlchemy `do_connect` guard that rejects a connection before the DBAPI opens a socket unless an explicitly approved profile is authorized. Application database engines also reject use from pytest without that authorization. Unit-test settings use process-local signing values with dotenv disabled. Database fixtures are lazy and non-autouse; there is no automatic migration, truncation, deletion, or sequence reset.

The migration and tenant profiles are intentionally **not configured**. The current source has only one historical `gymos_test` target; it does not establish two separately disposable targets in the required states (blank migration database and C3-ready tenant database). Neither profile silently maps to that target. Both explicit profile commands are designed to stop during pytest configuration before test collection, Docker inspection, or database access until a separately reviewed target configuration is added.

## Files changed

Twelve source/test files were changed for this step:

1. `backend/conftest.py`
2. `backend/tests/conftest.py`
3. `backend/app/db/safety.py`
4. `backend/app/db/database.py`
5. `backend/app/core/config.py`
6. `backend/tests/test_database_identity_boundaries.py`
7. `backend/tests/test_database_security_integration.py`
8. `backend/tests/test_expense_workflow_security.py`
9. `backend/tests/test_member_status_authorization.py`
10. `backend/tests/test_rbac_and_staff.py`
11. `backend/tests/test_tenant_isolation.py`
12. `backend/tests/test_migration_compatibility.py`

One report was created: `GYMOS_PHASE_2_STEP_1_IMPLEMENTATION_REPORT.md`.

Several of these files already contained unrelated worktree changes before this phase. Those changes were preserved. The existing edits in authentication, permissions, migration/C3, routes, and other project files were not changed as part of this step.

## Before and after behavior

| Area | Before | After, by source inspection |
|---|---|---|
| Root conftest | Forced test DB configuration and autouse DB identity verification | Adds `--run-db-tests` and `--db-profile`; performs an AST-only safety scan; no autouse DB fixture |
| Nested test conftest | Imported app/Alembic on collection, autouse migration, autouse global `TRUNCATE ... RESTART IDENTITY CASCADE` | Imports application/Alembic only inside explicitly requested fixtures; no autouse fixtures or cleanup path |
| Application settings import | Called test DB configuration; test setup could require DB variables and inspect Docker | Under pytest, uses process-local signing values and `_env_file=None`; authorized DB tests use validated test keys; neither path loads `backend/.env` |
| Database module import | Called `configure_test_environment()` at import | No test configuration, Docker inspection, engine construction, or connection during import |
| Engine settings in pytest | Could use automatic test-mode settings and proceed to connection | Requires explicit profile authorization; otherwise raises before reading application DB selectors or creating an engine |
| SQLAlchemy connection | No single guard covered arbitrary SQLAlchemy engines | A global `Engine.do_connect` hook rejects unapproved pytest connections before DBAPI connect; GymOS engines also enforce the profile before construction |
| Integration tests | Executed as part of ordinary pytest and inherited automatic setup/cleanup | Database-backed modules carry the `db` marker and are skipped by default; direct use of a DB fixture is also gated |
| Cleanup | Global migration-identity table truncation and sequence reset | Removed. No destructive cleanup fixture remains |

The static source scanner rejects direct database-driver and Docker/process-control imports in test modules, direct SQLAlchemy engine construction, and common process-launch calls. It is source-level protection, not a sandbox against deliberately obfuscated dynamic calls.

## Pytest interface and profile status

The implemented interface is:

```text
python -m pytest
python -m pytest --run-db-tests --db-profile=migrations -m migration
python -m pytest --run-db-tests --db-profile=tenant -m db
```

- The default command is intended to execute only unit and static tests. Tests marked `db` or `migration`, and tests requesting known DB fixtures, are skipped.
- A selected DB profile requires both `--run-db-tests` and one of the two named profiles. Supplying a profile without the opt-in, or the opt-in without a profile, is rejected.
- `backend/app/db/safety.py` currently has an empty `PROVISIONED_DATABASE_TEST_PROFILES` allowlist. The two profile commands therefore raise a clear pytest usage error before Docker inspection or DB access. This is deliberate fail-closed behavior, not a working integration target.
- Do not add both profile names to the allowlist or map them to `gymos_test` until separate exact targets are approved and source-configured. Migration tests need a blank disposable database; tenant/RLS tests need a separately prepared database at the intended schema state.
- `backend/tests/conftest.py` retains explicitly requested `db_session`, `platform_db_session`, `client`, and `apply_test_migrations` fixtures. Each checks the required profile. The migration fixture is the only fixture that invokes Alembic, and it is not autouse.

The existing test safety checks remain in `safety.py`: explicit test identities, exact expected database endpoint/name, Docker endpoint/container/image/health/port/volume/PGDATA checks, and actual PostgreSQL identity/version validation. Those checks now run only after explicit profile authorization. They were not executed in this task.

## Coverage preserved

These real database/API integration modules remain present and are marked `db`:

- `backend/tests/test_database_security_integration.py` — platform lookup, migration identity, and platform-context SQL security.
- `backend/tests/test_expense_workflow_security.py` — expense authorization, transitions, audit records, and cross-gym references.
- `backend/tests/test_member_status_authorization.py` — member status permissions, audit, and tenant scope.
- `backend/tests/test_rbac_and_staff.py` — staff, RBAC, Super Admin, operational and financial access.
- `backend/tests/test_tenant_isolation.py` — API isolation and direct PostgreSQL RLS checks in both directions.

The source-only `backend/tests/test_migration_compatibility.py` remains in the default unit/static collection; its module description now accurately says it inspects source only. It is not a database migration test. No migration-marked integration test module currently exists, so the migration-chain test coverage still needs a separately reviewed implementation.

`backend/tests/test_database_identity_boundaries.py` and root `backend/test_tenant_auth.py` remain unmarked in-memory/mocked coverage. The identity module adds source-level checks for the no-profile engine refusal, rejection of unprovisioned profiles before any Docker check, and absence of autouse setup. Test definitions were not executed.

## Cleanup and future test safety

No automatic cleanup mechanism is implemented. The former global `TRUNCATE` statement and sequence reset are removed. Before enabling tenant integration tests, choose and separately review either:

1. A disposable tenant database that is recreated/reset out of band under its own target verification and approval; or
2. A transaction-rollback fixture with explicit FastAPI dependency overrides, proving request commits remain inside the outer test transaction.

The blank migration database must remain separate from the tenant test database. No cleanup privileges were added. Do not run the current integration suite against a shared or non-disposable database.

## Source-level review and remaining risks

- `backend/conftest.py`, `backend/tests/conftest.py`, safety/config/database imports, the five marked integration modules, static compatibility tests, identity tests, root tenant-auth tests, the Step 2 plan, and the listed prior safety reports were inspected.
- The application source search found no direct `psycopg`, `psycopg2`, `asyncpg`, or `pg8000` connection call outside the SQLAlchemy engine path. The pytest source scan rejects direct driver imports in test code and common external-process calls.
- Module imports no longer call Docker verification, database verification, Alembic, or SQL. Static checks cannot prove behavior of dynamic imports, runtime plugin ordering, SQLAlchemy event dispatch, or a third-party module that opens an untracked connection.
- `pytest_configure`, marker skipping, and the `Engine.do_connect` callback have not been runtime-validated because pytest execution was expressly prohibited.
- The database profiles are blocked. The current migration path/C3 still has the separate Phase 2A/2B issues in `GYMOS_PHASE_2_IMPLEMENTATION_PLAN.md`; this step does not implement `SET LOCAL ROLE`, refactor C3, or make migrations runnable.
- No PostgreSQL, RLS, tenant-isolation, migration, or Docker behavior is verified by this report.

## Git status summary

Before this step, the worktree already contained 17 modified tracked files and 37 untracked entries. This work did not reset, stash, clean, stage, or revert any of them. After this step, the scoped changes add one tracked-file modification relative to that initial status (`backend/tests/test_member_status_authorization.py`) and one report artifact; previously untracked source files such as `backend/conftest.py` and `backend/app/db/safety.py` remain untracked. Other pre-existing changes remain in place.

The inspected `git diff` includes prior changes in shared files such as `database.py`, auth/RBAC tests, and `C3`; it is not a task-isolated patch. Review the file list above against the working tree diff before staging. No files were staged.

## Operation ledger

| Operation | Count/result |
|---|---:|
| Source/test files modified in this step | 12 |
| Report files created | 1 |
| Tests executed | 0 |
| Python execution or syntax checks | 0 |
| Database connections | 0 |
| SQL statements executed | 0 |
| Alembic operations | 0 |
| Docker commands/API operations | 0 |
| Application/service starts | 0 |
| Git commits, pushes, or deployments | 0 |

**Completion boundary:** Step 1 only. No database profile was provisioned. Step 2 and all database, Docker, pytest, migration, application-start, and deployment work remain unauthorized.
