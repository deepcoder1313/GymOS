# GymOS — Phase 2 Step 1 Final Source Review

**Review date:** 2026-12-15
**Verdict:** **PASS WITH CORRECTIONS** for default, non-database pytest safety. **Database integration and migration testing remain BLOCKED.** This is a source review; no runtime or PostgreSQL security conclusion is claimed.

## Executive summary

The default test path is fail-closed at the source level. Root pytest hooks register database options and a global SQLAlchemy `Engine.do_connect` guard once. Database fixtures are explicit, lazy, and not autouse. Database-backed test modules carry the `db` marker and are skipped unless a profile is explicitly requested. No profile is currently provisioned, so requesting a database profile fails before Docker inspection or a PostgreSQL connection.

This review found and corrected two issues. First, the global SQLAlchemy hook previously checked only whether a test profile was authorized. It now also checks the dialect, positional arguments, exact connection-parameter names, and exact target credentials against the three approved test identities before allowing a socket connection. Second, the root in-memory gym-auth test did not model the current bootstrap query and commit sequence; its fake session now captures the initial context, reads, commit, and later verified-role staging.

The code has not been executed. The exact connection argument shape produced by the installed SQLAlchemy/psycopg combination remains unverified; a mismatch will fail closed. More importantly, the current profile settings point both profile names at one fixed test database, and Alembic does not switch from `gymos_migrator` to `gymos_schema_owner`. No database profile, migration, or integration test should be enabled until those design blockers are addressed and separately approved.

## Scope and source attribution

The worktree already contained extensive tracked and untracked changes before this review. The changes below are not attributed wholesale to this phase merely because they appear in the diff against `HEAD`. Existing work was preserved; no reset, stash, clean, or discard operation was performed. At `HEAD` (`8617fda`), the tracked diff contained 18 files. Some reviewed source files were already untracked.

### Files reviewed

The requested files were read, with their relevant diffs and imports/references inspected:

- `backend/conftest.py`
- `backend/tests/conftest.py`
- `backend/app/db/safety.py`
- `backend/app/db/database.py`
- `backend/app/core/config.py`
- `backend/app/db/context_signing.py`
- `backend/app/db/migration_database.py`
- `backend/tests/test_database_identity_boundaries.py`
- `backend/tests/test_database_security_integration.py`
- `backend/tests/test_expense_workflow_security.py`
- `backend/tests/test_member_status_authorization.py`
- `backend/tests/test_rbac_and_staff.py`
- `backend/tests/test_tenant_isolation.py`
- `backend/tests/test_migration_compatibility.py`

Additional files inspected to establish import, authentication, migration, and persistence behavior:

- `backend/test_tenant_auth.py`
- `backend/app/core/dependencies.py`
- `backend/app/api/routes/auth.py`
- `backend/migrations/env.py` (review only; not changed)
- `backend/app/models/user.py`
- `backend/app/models/member.py`
- Relevant backend references to SQLAlchemy engine creation, direct drivers, commits, test markers, and fixtures.

No `.env` file contents or credential values were inspected or reported.

### Files modified in this Phase 2 Step 1 review

- `backend/app/db/safety.py`
- `backend/app/db/database.py`
- `backend/app/core/config.py`
- `backend/conftest.py`
- `backend/tests/conftest.py`
- `backend/tests/test_database_identity_boundaries.py`
- `backend/test_tenant_auth.py`

### File created

- `GYMOS_PHASE_2_STEP_1_FINAL_SOURCE_REVIEW_REPORT.md`

No Alembic environment, migration, C3 migration, database permission, or deployment file was changed.

## Findings by severity

### High — database profiles are disabled and do not yet represent separate databases

`PROVISIONED_DATABASE_TEST_PROFILES` is empty (`backend/app/db/safety.py:64`). The authorization path rejects either profile before it runs Docker checks (`backend/app/db/safety.py:122-138`). This is the correct current fail-closed state.

The environment contract still uses one `TEST_DB_HOST`, `TEST_DB_PORT`, and `TEST_DB_NAME` target for all three identities and both profile names (`backend/app/db/safety.py:161-226`). Consequently, `migrations` and `tenant` are profile labels, not separate database targets. Before either profile is added, define separately reviewed, exact targets for a blank migration database and a disposable tenant integration database, and bind each profile to only its own target. Do not populate the allowlist using the current shared target.

### High — Alembic does not switch to the approved schema owner

`backend/migrations/env.py:30-42` obtains the migration engine and verifies the migration identity, then runs Alembic against that connection. It does not issue the approved `SET LOCAL ROLE gymos_schema_owner` or verify `current_user == gymos_schema_owner` while preserving `session_user == gymos_migrator`. That role-switch lifecycle is a separate migration-architecture blocker. It was explicitly outside this task’s modification scope. Migration compatibility has not been runtime verified.

### Medium — repeat runs leave committed integration data behind

The tenant fixtures close sessions but do not delete or truncate records (`backend/tests/conftest.py:23-63`). API routes commit their changes; registration commits in `backend/app/api/routes/auth.py:67`, and many operational routes also commit. The integration tests use fixed email addresses (`backend/tests/test_rbac_and_staff.py`, `test_expense_workflow_security.py`, `test_member_status_authorization.py`, `test_database_security_integration.py`, and `test_tenant_isolation.py`). `User.email` is unique (`backend/app/models/user.py`), while the inspected `Member.phone` column is not unique (`backend/app/models/member.py`). A successful run can therefore cause duplicate-user failures on a later run against the same database.

Use a newly provisioned disposable tenant database for each complete integration-test invocation, with target identity checked before use. Do not add global truncation or cleanup to pytest. The present shared fixed `gymos_test` target is not yet enough to implement that repeatability strategy safely.

### Medium — external pytest plugin side effects are outside the repository guard

The root conftest registers the guard after pytest has loaded its plugins. Repository tests are statically checked for direct database drivers and independent engine construction (`backend/app/db/safety.py:291-366`), but an unrelated third-party plugin or a dynamically imported external module could perform work before the repository hook is active or bypass the SQLAlchemy event through a custom connection creator. For a future in-memory pytest run, use `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and only explicitly approved plugins. No plugin inventory or plugin execution was performed.

### Low — runtime identity verification does not pin the host endpoint

Every newly created non-test GymOS engine connection checks actual `current_database()`, `current_user`, and `session_user` against the configured engine identity, then rolls back the read-only check (`backend/app/db/safety.py:687-726`; listener in `backend/app/db/database.py:74-109`). This catches a configured username/database mismatch. It does not independently verify the server host, TLS certificate, or PostgreSQL version for ordinary runtime connections. The test-profile path has stronger Docker/server checks. No connection was made, so neither path has live evidence.

## Corrections made and rationale

1. **Target-aware global pytest connection gate.** The global `Engine.do_connect` listener now delegates to `validate_test_sqlalchemy_connect_target()` (`backend/conftest.py:99-107`; `backend/app/db/safety.py:90-120`). After the explicit profile authorization check, it permits only PostgreSQL connections with no positional connect arguments and exactly the reviewed `host`, `port`, `dbname`, `user`, and `password` parameters matching one of the configured APP, PLATFORM, or MIGRATION test identities. Any extra parameter, including an alternate host selector, is rejected before the driver opens a socket. The only exception remains private SQLite `:memory:` databases. Values are compared internally and are not included in error messages.

2. **In-memory test coverage for the global target gate.** `backend/tests/test_database_identity_boundaries.py:143-238` now has pure cases for each approved identity and rejects host, port, database, user, password, added host-address parameter, positional arguments, and non-PostgreSQL dialects. These tests were added but not executed. Because the production dialect argument shape was not exercised, a future authorized test connection may fail closed if SQLAlchemy/psycopg supplies an additional connection option.

3. **Actual server identity verification.** The reviewed runtime/platform/migration engine factory uses a per-engine `connect` listener (`backend/app/db/database.py:74-109`) to query database and login identity on each newly created physical connection. Test-mode engines instead perform the pinned Docker and PostgreSQL identity validation in `safety.py`. The global `do_connect` target gate and these per-engine `connect` listeners have different purposes and do not duplicate each other.

4. **Config error redaction.** `backend/app/core/config.py:31-38` sets Pydantic `hide_input_in_errors=True`; the signing-key validator and database errors use generic messages. Test signing values are process-local when pytest is present and `_env_file=None` is passed (`config.py` test branch). Database settings are read from their explicit named environment groups in `database.py`; generic `DB_*` and `DATABASE_URL` are not connection fallbacks.

5. **Migration fixture cleanup.** `backend/tests/conftest.py:66-85` places identity verification, Alembic upgrade, and fixture yield inside `try/finally`, so the cached migration engine is disposed if verification, upgrade, or the test fails. The fixture remains explicit and requires the migration profile. No migration was run.

6. **Root authentication test corrected.** `backend/test_tenant_auth.py:20-76` now uses an in-memory fake with `scalar()` and `commit()` support. Its first test captures context staging and verifies that the bootstrap user/membership/gym reads and commit occur before the verified role is staged (`test_tenant_auth.py:78-145`). It no longer queries the database at import or test time. The stronger fake-session test in `backend/tests/test_database_identity_boundaries.py` independently models the same ordering (`test_database_identity_boundaries.py:1190-1270`). Neither was executed.

## Pytest default safety assessment

- `pytest_addoption`, `pytest_configure`, and `pytest_collection_modifyitems` each appear once in `backend/conftest.py:18-96`; the nested conftest defines fixtures only.
- There are no autouse or session-scoped database fixtures. `db_session`, `platform_db_session`, `client`, and `apply_test_migrations` are explicit and import their application/database modules lazily.
- Default collection does import test modules. In the reviewed modules, imports are model/dependency/test helpers; no module-level engine creation, connection, query, migration, Docker command, or cleanup was found. The former root-level database query in `backend/test_tenant_auth.py` is absent.
- The five database-backed modules (`test_database_security_integration.py`, `test_expense_workflow_security.py`, `test_member_status_authorization.py`, `test_rbac_and_staff.py`, and `test_tenant_isolation.py`) have module-level `pytest.mark.db`. The root authentication tests, identity-boundary tests, and source-only migration compatibility tests are unmarked.
- The collection hook skips `db`/`migration` markers and tests requesting database fixtures by default. The SQLAlchemy hook remains a second line of defense for any attempted non-memory connection.
- With no provisioned profile, `--run-db-tests --db-profile=tenant` or `migrations` is statically expected to fail in pytest configuration before Docker/database checks. This was not executed.
- No pytest collection count or test result is reported because pytest was not run.

## Global versus per-engine guard

The global `Engine.do_connect` listener is necessary to cover SQLAlchemy engines beyond the two FastAPI engines. It intentionally affects unrelated SQLAlchemy engines created inside pytest: only SQLite `:memory:` or the exact approved test connection argument set can proceed. That broad effect is a deliberate fail-closed property, not an accidental duplicate.

The per-engine `connect` event in `database.py` verifies the actual server-returned identity after the physical connection is created. The former duplicate per-engine `do_connect` guard is absent. Neither hook covers a raw driver connection or an external custom creator that bypasses SQLAlchemy’s normal `do_connect` event; repository test-source scanning blocks common direct-driver patterns but is not a universal sandbox.

## Fixture cleanup and integration persistence

There is no global `TRUNCATE`, delete-all, or automatic test-database reset. `db_session` and `platform_db_session` close their sessions; `client` exits its TestClient context. These actions roll back uncommitted session work but do not undo API commits. The migration fixture always disposes its engine in `finally` and performs its identity check before `command.upgrade()`.

Current integration tests should be treated as single-use against a newly provisioned disposable database until unique per-run identities or another reviewed isolation design is implemented. Even then, records will accumulate if tests commit and no fresh database is supplied. No database provisioning or cleanup is authorized here.

## Identity, transaction, and signing review

- APP and PLATFORM engines are separate and require their respective exact usernames; the migration engine is separate and reads only `MIGRATION_DB_*` (`backend/app/db/database.py:44-129`; `backend/app/db/migration_database.py:224-229`). Route-source inspection found no route import of the migration engine. Alembic and explicit test setup are its current call sites.
- `after_begin` rejects unscoped or wrong-engine sessions before issuing `SET LOCAL ROLE`; a bound context is immutable until the outer transaction ends. Context release occurs on outer transaction end, while clearing an active session context is rejected (`backend/app/db/database.py:148-263`, `364-521`).
- The signed tenant/platform helpers bind claims to the PostgreSQL backend and transaction identifiers (`backend/app/db/context_signing.py`). Platform authentication stores a canonical keyed digest in session metadata rather than a raw email (`database.py` platform-auth setters and `context_signing.py:26-43`).
- Test imports do not read `backend/.env`; test `Settings` is initialized from process-local signing values with dotenv disabled. Database-test keys are available only after test-profile authorization. Ordinary application settings still require the configured signing keys; missing required settings fail during Settings construction.
- The actual PostgreSQL identity validators and signing behavior have only source-level and mocked coverage in this review. They do not prove RLS behavior, role attributes, or tenant isolation.

## Test repeatability and migration boundaries

- Fixed registration emails recur across database-backed test modules. API commits persist beyond fixture teardown; no test ordering or shared cleanup hook was found in the reviewed suite.
- `test_migration_compatibility.py` is now source/AST compatibility coverage. One test imports a migration module to call a pure membership helper; it does not call `upgrade()` or connect to PostgreSQL. Static assertions cannot prove migration runtime compatibility.
- No test is currently marked `migration` or requests `apply_test_migrations`; the migration fixture is present but unused by the current suite. There is no real migration integration result.
- `backend/migrations/env.py` disables offline migration and checks the migration login, but does not perform the approved schema-owner role switch. C3 and Alembic environment changes were explicitly excluded and must be completed/reviewed in a separate authorized phase before migration testing.
- Future migration verification needs a separate blank migration database, target-specific profile/connection guard, completed `gymos_migrator` → `gymos_schema_owner` lifecycle, controlled signing-key delivery, and live PostgreSQL 16 integration tests. Those tests must remain against disposable local databases only.

## Remaining risks and required next evidence

1. **Do not provision either profile yet.** First create separately pinned migration and tenant-test target definitions and ensure the global hook binds every connection to the correct profile, not just a shared database. This requires source review and explicit approval before any environment or database operation.
2. **Complete the Alembic identity switch.** Implement and statically review the `session_user`/`current_user` lifecycle in a separately authorized migration task. Do not run Alembic until that change and the C3 preflight have been reviewed.
3. **Confirm the connection-argument shape.** Review the pinned SQLAlchemy/psycopg dialect source or, in a later approved isolated phase, exercise only a harmless preflight. The current exact-parameter allowlist intentionally fails closed if the driver argument shape differs.
4. **Establish repeatability.** Use newly provisioned disposable databases or a separately reviewed unique-test-identity strategy; do not add automatic destructive cleanup.
5. **Constrain test plugins.** Disable plugin auto-loading and explicitly select reviewed plugins for any future pytest command.
6. **Host trust remains configuration-based for non-test runtime.** Actual db/user identity is verified, but endpoint/TLS identity is not. Any future endpoint guarantee requires an approved host/certificate contract and separate validation.

No evidence here verifies Docker metadata, a PostgreSQL connection, migrations, or Gym A/Gym B isolation.

## Git status and preservation record

At review start, the worktree had **18 modified tracked files and 38 untracked entries**. The report is the one new untracked file, so the expected post-report count is **18 modified tracked files and 39 untracked entries**. All previously present paths were preserved. The review did not stage, revert, reset, stash, or clean anything.

The 18 tracked modified paths at the pre-report status check were:

`backend/app/api/routes/admin.py`, `backend/app/api/routes/auth.py`, `backend/app/api/routes/staff.py`, `backend/app/core/config.py`, `backend/app/core/dependencies.py`, `backend/app/core/permissions.py`, `backend/app/db/database.py`, `backend/create_manager.py`, `backend/create_receptionist.py`, `backend/migrations/env.py`, `backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py`, `backend/test_tenant_auth.py`, `backend/tests/conftest.py`, `backend/tests/test_expense_workflow_security.py`, `backend/tests/test_member_status_authorization.py`, `backend/tests/test_migration_compatibility.py`, `backend/tests/test_rbac_and_staff.py`, and `backend/tests/test_tenant_isolation.py`.

The 38 pre-existing untracked entries were:

`DOCKER_DAEMON_DIAGNOSTIC_REPORT.md`, `GYMOS_BACKEND_LAUNCH_DISCOVERY.md`, `GYMOS_COMPLETE_PROJECT_AUDIT.md`, `GYMOS_DATABASE_CONFIGURATION_SOURCE_TRACE.md`, `GYMOS_DATABASE_ENVIRONMENT_DISCOVERY.md`, `GYMOS_EXISTING_DATABASE_INVENTORY.md`, `GYMOS_LEAST_PRIVILEGE_IMPLEMENTATION_BLUEPRINT.md`, `GYMOS_PHASE_1_FINAL_REVIEW_REPORT.md`, `GYMOS_PHASE_2_IMPLEMENTATION_PLAN.md`, `GYMOS_PHASE_2_STEP_1_IMPLEMENTATION_REPORT.md`, `GYMOS_POSTGRES_ROLE_SECURITY_AUDIT.md`, `GYMOS_RUNTIME_ENVIRONMENT_AUDIT.md`, `GymOS_Local_DB_Workflow_Sequence_Audit_2026-12-11.zip`, `LOCAL_DB_EFFECTIVE_IDENTITY_MAPPING.md`, `LOCAL_DB_PASSWORD_ROTATION_AUDIT_REPORT.md`, `LOCAL_DB_PASSWORD_ROTATION_AUDIT_SUMMARY.md`, `LOCAL_DB_PASSWORD_ROTATION_PLAN.md`, `LOCAL_DB_WORKFLOW_SEQUENCE_AUDIT.md`, `LOCAL_DOCKER_VERIFICATION_REPORT.md`, `LOCAL_GYMOS_DEV_CONSUMER_INVENTORY.md`, `LOCAL_SECURITY_PREFLIGHT_REPORT.md`, `PHASE_2_2_IDENTITY_HARDENING_REPORT.md`, `PHASE_2_3_1_AUTH_CONTEXT_AUDIT.md`, `PHASE_2_3_2_PLATFORM_AUTH_BINDING_REPORT.md`, `PHASE_2_3_3_REPOSITORY_AUTH_CALLER_AUDIT.md`, `PHASE_2_3_CONTEXT_IMMUTABILITY_REPORT.md`, `SECURITY_REMEDIATION_REPORT.md`, `SECURITY_REVIEW_FIX_REPORT.md`, `backend/app/db/context_signing.py`, `backend/app/db/migration_database.py`, `backend/app/db/safety.py`, `backend/conftest.py`, `backend/scripts/`, `backend/tests/test_database_identity_boundaries.py`, `backend/tests/test_database_security_integration.py`, `backups/`, `review_packages/`, and `supabase/`.

The pre-report tracked diff summary was **18 files changed, 3,696 insertions, 597 deletions**. It includes earlier work and should not be interpreted as this review’s isolated change size. `git diff --check` reported no whitespace errors; Git emitted line-ending conversion warnings for existing modified files.

## Operation ledger

| Operation | Count/result |
|---|---:|
| Source files modified in this review | 7 |
| Report files created | 1 |
| Pytest/tests executed | 0 |
| Python execution, syntax checks, or runtime imports performed | 0 |
| SQL statements executed | 0 |
| PostgreSQL/Supabase connections | 0 |
| Alembic commands or migrations | 0 |
| Docker commands or API operations | 0 |
| Application/service startup | 0 |
| Git commits, pushes, resets, stashes, cleans, or deployments | 0 |

Read-only operations performed: source reads, `rg` source searches, `git status`, `git diff`, `git diff --stat`, `git log`, and `git diff --check`. The only validation result is the whitespace check noted above; no test or runtime result is claimed.

**Stop condition:** Phase 2 Step 1 source review is complete. No Phase 2 Step 2 work, database profile provisioning, runtime verification, or database operation was started.
