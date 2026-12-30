# GymOS — Phase 2 Least-Privilege Migration Implementation Plan

**Date:** 2026-12-14  
**Status:** Planning only; no implementation or database operation was performed.  
**Verdict:** **READY FOR IMPLEMENTATION REVIEW** — this is approval to review the plan only, not authorization to change code, connect to PostgreSQL, run tests, or migrate a database.

## 1. Executive summary

The approved three-identity architecture is coherent as a target, but the checked-in migration path does not implement it yet. The current migration validator pins `MIGRATION_DB_USER` to `gymos_migrator`, and correctly models the intended nonprivileged role attributes and membership graph. However, `backend/migrations/env.py` only performs a pre-switch identity check and then runs Alembic without changing the effective role. C3 still requires `gymos_migrator` to be a superuser with `BYPASSRLS`, rejects the intended migrator-to-schema-owner membership, performs role/database-wide privilege changes, installs helper objects twice, and enables RLS on `public.alembic_version`.

The test suite is also not safe for ordinary unit-test execution: the backend conftests have autouse database verification, migration, and cleanup fixtures. Test-mode configuration can inspect Docker during imports, and the test conftest applies Alembic and truncates data. This must be redesigned before running pytest.

The plan keeps all 14 revisions and assigns revisions 1–13 to `gymos_schema_owner`. C3 must be split into privileged bootstrap, a controlled post-b2 helper/key provisioning step, and routine C3 DDL performed as `gymos_schema_owner`. Runtime identities never receive membership in the owner role or privileges on Alembic metadata. PostgreSQL 16 tests remain a separate, explicitly approved phase; source assertions are not evidence of RLS behavior.

## 2. Evidence and current source findings

### Evidence labels

- **Source finding:** inspected in the current worktree; describes code, not live database state.
- **PostgreSQL/Alembic documented behavior:** linked to the PostgreSQL 16 or installed Alembic documentation/source; still requires integration verification for GymOS's exact connection flow.
- **Unknown:** cannot be resolved without an explicitly approved database inspection.

No `.env` contents or credential values were inspected. The actual database endpoint, Docker state, current Alembic revision, existing role attributes, object ownership, grants, policies, extension state, and live RLS behavior remain **UNKNOWN**.

### Connection and migration path

- `backend/app/db/database.py` builds separate `APP_DB_*` and `PLATFORM_DB_*` engines and pins their login names to `gymos_runtime` and `gymos_platform_runtime`. Its `after_begin` hook chooses `gymos_app` or `gymos_platform_admin` and binds signed transaction context (approximately lines 43–123, 213–249).
- `backend/app/db/migration_database.py` builds a separate engine only from `MIGRATION_DB_*`, pins `MIGRATION_DB_USER` to `gymos_migrator`, and validates pre- and post-switch identity and role attributes (lines 17–26, 29–84, 129–229). It does not perform `SET ROLE`.
- `backend/migrations/env.py` verifies the migration login and calls `context.configure()`/`run_migrations()` without a role switch or a post-switch identity check (lines 30–45). Offline mode is rejected. `backend/alembic.ini:89` has a placeholder URL; online `env.py` uses the explicit migration engine instead.
- `backend/migrations/env.py` currently passes `DATABASE_CONTEXT_SIGNING_KEY` through `Config.attributes` (lines 10–15). C3 reads that attribute and stores the key in its private table. The signing key must leave Alembic's configuration channel.
- The inspected Alembic 1.20.1 runtime source detects an already active external SQLAlchemy transaction and makes its `begin_transaction()` context a no-op. This supports an externally owned transaction around the migration; the selected lifecycle still requires real PostgreSQL verification. See the local `backend/venv/Lib/site-packages/alembic/runtime/migration.py` (`MigrationContext.__init__`, `begin_transaction`). Alembic documents `version_table_schema`, external connections, transactional DDL, and transaction boundaries in [Runtime Objects](https://alembic.sqlalchemy.org/en/latest/api/runtime.html).

### Migration graph and intended executor

The current source has 14 linear revisions and one head:

| Order | Revision | Current upgrade summary | Planned execution |
|---:|---|---|---|
| 1 | `c6bec6730eb5` | Create `gyms` and email index | `gymos_schema_owner` |
| 2 | `25abe27afa76` | Create `users` and email index | `gymos_schema_owner` |
| 3 | `1df81cd4bd5a` | Create `gym_users`, its FKs/indexes, and unique `(gym_id, user_id)` | `gymos_schema_owner` |
| 4 | `fb07c687260c` | Create `members` | `gymos_schema_owner` |
| 5 | `b4e3c2282069` | Create `membership_plans` | `gymos_schema_owner` |
| 6 | `89eb4e629053` | Create `member_memberships` | `gymos_schema_owner` |
| 7 | `994e3661315d` | Create `payments` | `gymos_schema_owner` |
| 8 | `f2943746b0eb` | Create `attendance` | `gymos_schema_owner` |
| 9 | `aec8bda80b37` | Create `expenses` | `gymos_schema_owner` |
| 10 | `70efb18856d0` | Create `notifications` | `gymos_schema_owner` |
| 11 | `533f7c7167df` | Create `audit_logs` | `gymos_schema_owner` |
| 12 | `a1b2c3d4e5f6` | Add RBAC fields, normalize `gym_owner` to `owner`, add role check | `gymos_schema_owner` |
| 13 | `b2c3d4e5f6a7` | Add expense workflow/audit fields, FKs, indexes, and check | `gymos_schema_owner` |
| 14 | `c3d4e5e6f6a8` | Add same-gym constraints, grants, RLS/policies, and security-helper integration | Refactored ordinary object DDL as `gymos_schema_owner`; prerequisites outside Alembic |

Parent IDs are recorded in the migration files under `backend/migrations/versions/`; C3's parent is b2. Revisions 1–13 contain table creation/alteration, indexes, FKs/checks, and one data normalization update in a1. Their normal upgrades fit a non-superuser table owner if `public` is the trusted creation schema and required object types/extensions are available. Their downgrades drop tables or columns and may lose application data; the implementation plan does not use downgrade as recovery.

### Test and configuration findings

- `backend/conftest.py:30–34` has a session autouse fixture that verifies a database. `backend/tests/conftest.py:37–96` has session autouse verification and migrations, per-test autouse cleanup with `TRUNCATE ... RESTART IDENTITY CASCADE`, plus database session/client fixtures.
- `backend/app/db/database.py` and `backend/app/core/config.py` call test configuration at import. In pytest mode, `configure_test_environment()` requires explicit test settings and runs Docker inspection; importing app modules can therefore invoke Docker checks during collection. The root conftest also forces configuration. Collection/import is not currently a clean, side-effect-free unit-test boundary.
- `backend/app/db/safety.py` has a strong *database target* gate when invoked: exact loopback/database settings, dedicated usernames, pinned container ID, Docker endpoint/name/image/health/port/volume/PGDATA checks, and actual PostgreSQL identity/version verification. It currently only supports the configured `gymos_test` profile. This is source configuration, not current Docker or database verification.
- No `pytest_addoption`, database-test marker, or `--run-db-tests` gate was found. `test_database_identity_boundaries.py` contains in-memory/mocked test definitions; `test_migration_compatibility.py` contains AST/source contracts; `test_database_security_integration.py` and `test_tenant_isolation.py` contain real PostgreSQL/API integration tests. All remain behind the autouse fixtures today.
- The current tracked migration compatibility test was rewritten from a database-backed legacy migration test. Preserve that coverage in a separate disposable migration profile; do not restore its former arbitrary downgrade/ambient-database behavior.

## 3. Phase 2A — Alembic transaction-local identity lifecycle

### Proposed lifecycle

1. Open one connection from `get_migration_engine()`, which must continue to use only explicit `MIGRATION_DB_*` and pin the login to `gymos_migrator`.
2. Begin one explicit SQLAlchemy transaction on that same connection. Before any Alembic `MigrationContext`, version-table access, or revision operation, verify `session_user = gymos_migrator`, `current_user = gymos_migrator`, migration role attributes, schema-owner attributes, and the complete approved membership graph.
3. Verify the migration connection is not the database owner, owns no application object, and has no direct application-table or metadata grant. The only role membership available to this login is the approved schema-owner edge; separate runtime memberships remain the two approved application edges.
4. Issue `SET LOCAL ROLE gymos_schema_owner` on the active transaction. This is the first migration-authority change. Immediately verify `session_user` is still `gymos_migrator` and `current_user = gymos_schema_owner`. Abort before `context.configure()` or migration work on any mismatch.
5. Set a transaction-local trusted `search_path` for the historical unqualified table operations. Require bootstrap to remove untrusted `CREATE` on `public` first, confirm no untrusted shadow objects can affect resolution, and verify on PostgreSQL 16 that the chosen setting creates revisions 1–13 objects in `public` while resolving built-ins safely. Alembic's version table is explicitly configured with `version_table_schema="public"` regardless of `search_path`.
6. Configure Alembic only after role and search-path checks: online `connection`, `version_table_schema="public"`, transactional DDL on, and `transaction_per_migration=False` for one outer transaction. Call `context.begin_transaction()` and `context.run_migrations()` within the externally owned SQLAlchemy transaction. Alembic must not open another connection or perform work before the role switch.
7. On successful migration, commit the outer transaction. On any exception, roll back the outer transaction and propagate the failure; `SET LOCAL ROLE` and its local GUC/search-path state end with that transaction. After commit, on the same still-open connection, verify the effective role reset to `gymos_migrator`; close/roll back the read-only verification transaction.
8. If the connection is invalidated or reconnects, fail the migration. A new physical connection must repeat identity and membership preflight and the full role-switch sequence. Never reuse a preflight result for a different DBAPI connection.

PostgreSQL 16 requires a valid `SET` membership path to switch roles. With the approved direct membership, `INHERIT FALSE`, `SET TRUE`, `ADMIN FALSE`, the login does not inherit owner privileges but can explicitly switch. `SET LOCAL ROLE` changes `current_user` for the transaction while `session_user` remains the login; transaction end resets it. See [PostgreSQL 16 role membership](https://www.postgresql.org/docs/16/role-membership.html) and [`SET ROLE`](https://www.postgresql.org/docs/16/sql-set-role.html).

### Implementation constraints and failure behavior

- The migration role may not have `SUPERUSER`, `BYPASSRLS`, `CREATEDB`, `CREATEROLE`, replication, or database/table ownership. Its only membership is owner with the approved options.
- Alembic's `context.begin_transaction()` must be treated as a logical boundary. The outer SQLAlchemy transaction owns commit/rollback after `SET LOCAL ROLE`; validate the installed Alembic version's external-transaction handling in a controlled integration test before depending on it.
- No revision may use an autocommit block or commit the shared connection. An autocommit block can commit preceding migration work; adding one requires a separately reviewed transaction/recovery design. No such block was found in current revisions.
- Use one serialized migration runner. If an advisory lock is selected, document its fixed lock key and acquire it on the same migration connection before reading/altering version state; test concurrent invocations.
- Do not pass `DATABASE_CONTEXT_SIGNING_KEY`, bootstrap credentials, or runtime credentials via Alembic `Config.attributes`, command-line arguments, migration literals, or logs. Remove the key forwarding from `env.py` once C3 no longer consumes it.
- `public.alembic_version` must be created/updated by `gymos_schema_owner`, owned by that role, have RLS disabled, and have no grants to `PUBLIC`, `anon`, `authenticated`, `gymos_runtime`, `gymos_app`, `gymos_platform_runtime`, or `gymos_platform_admin`.

**PG16 verification required:** external transaction behavior, DDL rollback, ownership of the version table, role reset on commit/rollback, role reset after failed DDL, and connection invalidation/retry must be tested against the approved local disposable PG16 target. Source inspection cannot establish these runtime outcomes.

## 4. Phase 2B — C3 redesign and operation classification

The C3 source is `backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py`. It is forward-only. It currently executes a superuser preflight, creates/alters roles, changes database/schema/table ACLs, installs signed functions and a key, adds same-gym constraints, drops all policies on its managed table list, installs policies, and enables/forces RLS on application tables and `alembic_version`.

| Current operation | Correct boundary | Phase 2 treatment |
|---|---|---|
| Create or alter `gymos_app`, `gymos_platform_admin`, `gymos_security_definer`; enforce role flags | Bootstrap administrator | Create/validate exact identities before migrations. C3 checks attributes and fails on drift; it does not create or alter roles. PostgreSQL 16 documents `BYPASSRLS` creation as superuser-only. Keep that capability confined to a controlled bootstrap identity. |
| Enforce login roles and exact membership options | Bootstrap administrator | Establish only `gymos_migrator → gymos_schema_owner`, `gymos_runtime → gymos_app`, and `gymos_platform_runtime → gymos_platform_admin`, each `INHERIT FALSE`, `SET TRUE`, `ADMIN FALSE`. C3 validates both pg_auth_members directions/options; never silently revoke unexpected edges. |
| Grant database CONNECT, schema `USAGE`/`CREATE`, public-schema baseline | Bootstrap administrator | Preserve `public`; give `gymos_schema_owner` only required creation rights and runtime groups `USAGE` without `CREATE`. Assess any `PUBLIC CREATE` grant explicitly before revoking; upgraded databases may retain it. Do not sweep or rewrite unrelated schemas. PostgreSQL 16 schema docs explain `USAGE`/`CREATE` and the historical `public` default: [Schemas and Privileges](https://www.postgresql.org/docs/16/ddl-schemas.html). |
| Install/validate `pgcrypto` and its `hmac` function/schema | Controlled bootstrap prerequisite | Verify extension name, version, namespace, owner, and function signature. Do not depend on `CREATE EXTENSION IF NOT EXISTS` as a proof that an existing extension is correct; PostgreSQL notes it does not guarantee the existing extension matches the requested one. `pgcrypto` is listed as trusted in default PG16 builds, but provider packaging and schema/owner grants still require verification. See [CREATE EXTENSION](https://www.postgresql.org/docs/16/sql-createextension.html) and [supplied extensions](https://www.postgresql.org/docs/16/contrib.html). |
| Create `gymos_private`, `security_keys`, security-definer functions and grants | Separate post-b2 security-helper provisioning | Provision after revisions 1–13 and before C3. Use a distinct, audited bootstrap/provisioning session; create helper-owned objects and exact ACLs in one transaction. C3 only verifies the required helper state. |
| Deliver the HMAC key and insert `application_signing_v1` | Separate secret-management boundary | Use the same secret version as FastAPI, delivered from a secret manager/secure prompt as a parameter; never put it in Alembic config, SQL source, shell arguments, reports, or logs. Provision exactly one expected version; a missing/mismatched row aborts C3. No silent overwrite or key generation in migration code. |
| Add composite uniqueness/FKs for same-gym relationships | Routine C3 as `gymos_schema_owner` | Keep only after preflight confirms all existing rows satisfy them. Current C3 covers member↔membership, plan↔membership, payment↔member/membership, attendance↔member, and expense actors↔`gym_users`. `gym_users(gym_id,user_id)` already has `uq_gym_user` in revision 3. Unknown/cross-gym legacy rows must stop the migration; do not delete or rewrite them automatically. Review notification/audit user references separately before expanding constraints. |
| Reconcile grants on GymOS-owned public tables/columns | Routine C3 as table owner | Restrict to the named GymOS objects. Keep separate app/platform grants, no direct password-hash SELECT, no migration metadata grants, and no `DELETE`, `TRUNCATE`, `REFERENCES`, or `TRIGGER` for runtime unless a separately approved need exists. PostgreSQL RLS does not control whole-table `TRUNCATE` or `REFERENCES`; test privilege absence independently. |
| Configure default privileges for future owner-created objects | Bootstrap/controlled owner provisioning | Make future schema-owner objects default-deny for runtime roles and revoke default `PUBLIC EXECUTE` for future functions. Reconcile global defaults because per-schema revokes cannot undo global defaults. See [ALTER DEFAULT PRIVILEGES](https://www.postgresql.org/docs/16/sql-alterdefaultprivileges.html). |
| Enable/force RLS and install canonical policies on application tables | Routine C3 as table owner | Enable and `FORCE ROW LEVEL SECURITY` on all 11 application tables. The schema owner can alter its tables but is subject to `FORCE` RLS for DML. Platform and gym paths remain on separate group roles. |
| Apply RLS to `public.alembic_version` | Remove from C3 | Metadata is not tenant data. Keep RLS disabled and no runtime ACLs. The schema owner/migrator role switch controls migration access. |
| Drop all existing policies on the managed tables | Replace with explicit reconciliation | Current `_drop_existing_policies()` deletes every existing policy for the table list (lines 133–156); the list includes `alembic_version`. Do not delete unknown policies. Preflight the whole catalog definition (table, name, command, target roles, permissive/restrictive mode, `USING`, `WITH CHECK`). An unknown policy stops before DDL and requires a reviewed resolution. For a known, approved prior state, replace only named/verified policies and assert the final complete canonical set. |
| Revoke privileges across every non-system schema | Remove from routine C3 | Current loops sweep all non-system schemas for several roles (around lines 1360–1392). This can alter unrelated/provider-owned schemas. Preflight effective access; reconcile only explicit GymOS objects. Any unrelated access found becomes a separate, scoped change with impact review. |
| Revoke `CREATE` from `PUBLIC` on `public` | Bootstrap only, after ACL review | This is a global permission change within the preserved shared schema and can affect non-GymOS objects/tooling. Perform only if required by the verified target ACL; record prior state and expected impact. Do not bury it in routine C3. |
| Refuse C3 downgrade | Preserve | Current downgrade refuses because the prior role, grants, and policy state are not reconstructable. Keep forward-only; recovery is backup restore or a reviewed forward corrective migration, never manual `stamp` or a pretend rollback. |

### Policy reconciliation rules

PostgreSQL combines applicable permissive policy expressions with **OR** and restrictive expressions with **AND**; normal access requires at least one applicable permissive policy and every applicable restrictive policy to pass. A restrictive fence can constrain permissive alternatives only for roles to which that fence applies. Therefore a broad permissive platform policy cannot be considered safe merely because a gym-only restrictive policy exists. See [PostgreSQL 16 Row Security Policies](https://www.postgresql.org/docs/16/ddl-rowsecurity.html) and [`CREATE POLICY`](https://www.postgresql.org/docs/16/sql-createpolicy.html).

For the redesigned C3:

1. Enumerate policy state on all managed tables before any drop/create statement.
2. Fail on unrecognized policies, roles, commands, modes, or expressions. Never automatically remove an unknown restrictive or permissive policy.
3. On a blank database, assert the expected policy set is empty before creating it. On any existing database, require a reviewed, explicit allowlist of prior policies and definitions.
4. Create tenant fences and operation-specific policies for the correct group roles. Keep platform policies separate and require validated signed platform/registration context.
5. Validate the resulting complete policy catalog, including definitions, and run actual SELECT/INSERT/UPDATE/DELETE tests under the intended runtime roles. Substring checks in a source test or `pg_policies` name-only checks are not proof of policy semantics.

### Grants, ownership, and metadata

- Revisions 1–13 and Alembic's version table must be created while `current_user` is `gymos_schema_owner`; then the owner naturally owns them. The bootstrap identity owns the database and remains separate. Do not make runtime or migration login the owner.
- The schema owner must have `USAGE` and `CREATE` on `public` to run the existing unqualified revisions. Historical migrations use unqualified table names, so `env.py` must set a trusted transaction-local search path and bootstrap must prevent untrusted creation in `public`. Test that the first 13 migrations create in `public` on PG16.
- C3 should revoke/regrant only the named GymOS table/column ACLs as owner. Verify effective privileges through direct roles, inherited memberships, `PUBLIC`, `anon`, and `authenticated`; do not alter provider-managed `service_role` without a separate decision.
- Runtime and platform identities must have zero direct or inherited privilege on `public.alembic_version` and no membership path to its owner. `alembic_version` has no RLS and no policy.
- Audit every table/sequence/function owner and grant. Current schemas use UUID keys; do not blanket-revoke all public sequences. Reconcile only named application objects and verify any sequence-based defaults before deciding privileges.
- C3 must not grant runtime `TRUNCATE`; RLS does not protect it. Current tests must stop using migration-identity `TRUNCATE` as universal cleanup.

## 5. Bootstrap and post-b2 helper provisioning boundaries

### Bootstrap before any revision

1. Require an explicitly selected disposable/local target and human verification of its identity. Historical Docker/container/IP values are not current proof.
2. Inspect current database, role, schema, extension, ownership, ACL, default ACL, and `public` policy state. Unknown or conflicting state stops; bootstrap does not “repair” by broad revoke/drop.
3. Establish `gymos_schema_owner` as NOLOGIN, NOINHERIT, NOSUPERUSER, NOBYPASSRLS, NOCREATEDB, NOCREATEROLE, NOREPLICATION; it owns all application tables and `public.alembic_version` after they are created.
4. Establish `gymos_migrator` as LOGIN, NOINHERIT, NOSUPERUSER, NOBYPASSRLS, NOCREATEDB, NOCREATEROLE, NOREPLICATION. Give only database CONNECT and the one direct schema-owner membership with `INHERIT FALSE`, `SET TRUE`, `ADMIN FALSE`. It is not database owner and has no table grants/ownership.
5. Establish `gymos_runtime`/`gymos_app` and `gymos_platform_runtime`/`gymos_platform_admin` with only the two approved SET-enabled memberships. Ensure no direct or indirect path to owner, helper, or other privileged roles.
6. Establish `gymos_security_definer` as NOLOGIN, NOINHERIT, NOSUPERUSER, BYPASSRLS, with no membership and no administrative attributes. PostgreSQL 16 requires superuser authority to assign BYPASSRLS; this is a bootstrap-only capability, never a migration/runtime capability. If the target provider cannot provision this exact design, stop and review a different helper design.
7. Preserve the `public` schema. Grant owner creation rights and runtime group USAGE only as designed. Review `PUBLIC CREATE` before revoking. Establish exact default privileges for objects created as `gymos_schema_owner`.
8. Install/validate the extension prerequisite and record its schema and owner. Do not assume an existing `pgcrypto` is compatible merely because `IF NOT EXISTS` would emit no error.

### After revision b2, before C3

1. Stop Alembic after b2 has committed; do not run C3 in the same `upgrade head` command until helper provisioning exists.
2. In a separate, explicitly invoked provisioning path, validate the bootstrap identity and exact b2 revision. Provision `gymos_private`, `security_keys`, and the four helper functions used by current C3: `tenant_claim`, `platform_claim`, `registration_claim`, and `lookup_login_account`.
3. Ensure the helper owns only its private key table and those narrow functions. Set `SECURITY DEFINER`, a fixed safe `search_path` (`pg_catalog, pg_temp` with all application/private/extension objects schema-qualified), revoke default `PUBLIC EXECUTE`, and grant `EXECUTE` only to the intended app group(s).
4. Grant the helper only required reads of `users`, `gyms`, `gym_users`, its private key table, and the qualified HMAC function. Verify it has no access to unrelated tenant tables and no memberships. It must not receive a general login credential.
5. Deliver the exact signing-key version from a secret manager/secure prompt through a parameterized bind. Compare presence/match without printing the key. A missing or mismatched key blocks C3 and application test startup.
6. Commit all helper DDL, ACLs, and key provisioning atomically. On retry, exact existing state is a no-op only after verification; partial or mismatched objects stop for human repair. C3 checks owner, signature, search path, function identity, extension dependency, and ACLs but never recreates or overwrites them.
7. Resume Alembic at C3 only after helper preflight passes. Any schema/ownership change at this point is an explicit review item, not a silent migration action.

## 6. Phase 2C — Safe automated test architecture

### Required behavior before tests run

- Replace both autouse database fixtures. No default `pytest` collection or unit test may connect to PostgreSQL, execute Docker CLI calls, run Alembic, truncate, or import a module that triggers those operations.
- Decouple “pytest/unit-test settings” from “DB integration authorization.” Pure unit tests may use generated in-process test signing values and no dotenv credentials, Docker lookup, engine connection, or database configuration. An engine connect attempted in pytest without explicit DB-test authorization must fail before network access.
- Add a pytest option and markers only after the import behavior is safe. Proposed interface: default `python -m pytest` runs unit/static tests only; `python -m pytest --run-db-tests --db-profile=migrations -m migration` runs the separate empty-database migration suite; `python -m pytest --run-db-tests --db-profile=tenant -m db` runs the already-migrated tenant/RBAC suite. Profiles must map to source-controlled exact local targets, not arbitrary client-supplied hosts. The profile name and target list require approval before implementation.
- Without `--run-db-tests`, marked database tests are skipped or rejected during collection, while test module imports remain side-effect-free. With the option, fail closed unless all explicit test identities, Docker metadata, target database identity, PostgreSQL 16 version, port, volume, and role graph are verified.
- Run migration-chain and tenant-isolation tests in separate invocations against separate disposable databases/profiles. The migration profile starts blank and is disposable; the tenant profile is provisioned at C3 head. No target profile may use production `.env`, `DATABASE_URL`, Supabase, or a generic fallback.
- Remove global table truncation. For API/RLS tests, use a per-test external transaction and explicit dependency overrides so request sessions join via savepoints and the outer transaction rolls back, or use a separately reviewed disposable-database reset mechanism. Verify request `commit()` remains inside the test transaction. Do not grant `TRUNCATE` to runtime roles to satisfy test cleanup.
- Migration tests require a fresh disposable database because they change schema/revision state. Dispose/recreate that entire target outside ordinary pytest under a separate approval and strict target check. Never downgrade a non-disposable target or manually stamp a revision.
- Mark and separate: static/source contracts; pure identity/context unit tests; migration-chain integration; platform/helper integration; and tenant/RLS integration. Preserve previous legacy behavior coverage by upgrading a fresh database to revision 11 (`533f7c7167df`), inserting legacy `gym_owner`/expense state within the migration test, then upgrading forward through a1, b2, and C3 and asserting normalization/defaults. Do not downgrade an ambient database.

### Existing coverage to preserve

- `test_database_identity_boundaries.py`: many pure/mocked contracts for engine separation, role attributes, membership options and direction, signed transaction context, and context immutability. Current module imports app/database modules and is affected by conftest/import side effects.
- `test_database_security_integration.py`: currently defines platform single-account signed login lookup, no direct password-hash SELECT, invalid custom GUC handling, and migration identity rejection.
- `test_tenant_isolation.py`: currently defines API bidirectional Gym A/Gym B checks, direct RLS checks, tampered signed context, and runtime staff promotion restrictions. DELETE should verify absent DELETE privilege, not add a grant.
- `test_migration_compatibility.py`: current static contracts cover migration ordering, C3 target state, same-gym constraints, and forward-only downgrade; several C3 assertions conflict with the current C3 source and are future target-state assertions, not current passes.
- RBAC/expense/member-status tests are database/API integration tests and must be marked/gated as such.

## 7. Phase 2D — PostgreSQL 16 verification matrix

Every row below requires a disposable PostgreSQL 16 target and explicit test approval. Record PostgreSQL version, actual identities, container/database target, and test result without recording credentials or key contents.

| Stage | Verification | Evidence required |
|---:|---|---|
| 0 | Test target safety | Docker endpoint/context, pinned full container ID, image/health, exact loopback-only port, PGDATA/volume, actual database/user/server-IP/port/version. If any field differs or is unknown: stop. |
| 1 | Role and memberships | Catalog assertions for LOGIN/NOLOGIN, NOINHERIT, SUPERUSER/BYPASSRLS/admin attrs; exact three approved membership edges and INHERIT/SET/ADMIN options; no unexpected paths. Test direct and indirect `SET ROLE gymos_schema_owner` denial for runtime/platform and success only for migrator. |
| 2 | Alembic lifecycle | Pre-check identities; `SET LOCAL ROLE`; `session_user` stays migrator; `current_user` becomes schema owner; object and version table creation under owner; commit and rollback reset role; failed DDL leaves revision/schema unchanged; concurrent runner behavior. |
| 3 | Full migration chain | From blank DB apply all 14 revisions without skip/stamp, with b2/helper boundary. Verify final head and retain old role normalization/expense defaults. Ensure failure and retry do not create a falsely stamped revision. |
| 4 | Ownership and metadata | All 11 app tables and `public.alembic_version` owned by `gymos_schema_owner`; metadata RLS false; runtime/platform/PUBLIC/provider client roles have no metadata grants; indexes, FKs, constraints, and schema placement verified. |
| 5 | Grants and sequences | Effective table, column, sequence, function, schema, and database privileges for login and group roles. Verify no runtime DELETE/TRUNCATE/REFERENCES/TRIGGER, no direct hash SELECT, and no unmodeled object privileges. |
| 6 | RLS/policy catalog | RLS enabled and FORCE on all 11 app tables; `alembic_version` exempt; complete expected policy catalog including commands, roles, permissive/restrictive, `USING`, `WITH CHECK`; unknown policy preflight aborts without dropping it. |
| 7 | Helper/key boundary | Function ownership, `SECURITY DEFINER`, fixed search paths, PUBLIC EXECUTE absent, exact grants, helper BYPASSRLS/no-login/no-membership, private table ACL, matching/mismatched/missing key behavior. Keep key values out of output. |
| 8 | Gym A/Gym B | For both directions, test cross-tenant SELECT returns no rows; INSERT/UPDATE denied or filtered; DELETE denied because no privilege; composite FKs reject cross-gym member/plan/membership/expense actor references. Test direct SQL under correct runtime credentials and signed context. |
| 9 | Forged/replayed context | Arbitrary GUCs, stale signature, wrong backend PID, wrong transaction ID, altered nonce/claims, reused context after commit, platform/gym context swaps all fail closed. Confirm a stolen DB credential alone cannot compute the HMAC; app process/key compromise remains a separate threat. |
| 10 | Auth/platform/RBAC | Login function returns only the selected signed account; platform token and gym token contexts remain disjoint; normal owner/manager/receptionist permissions, staff role guard, expenses, audit logs, and platform registration remain functional. |
| 11 | Recovery/backup | Backup fresh disposable DB before migration, encrypt/access-control backup containing `security_keys`, restore to another isolated target, compare revision/schema/roles/ACLs/policies, and repeat migration/tenant smoke tests. Record restore evidence. |

Source tests can assert SQL construction, Python call order, migration metadata, and test gates. They cannot prove PostgreSQL role options, transactional DDL, catalog ACLs, RLS evaluation, policy interaction, search path, or Gym A/Gym B isolation. No database-backed results exist yet.

## 8. File-by-file implementation map

All paths below are **future expected changes**, not changed in this planning task.

| Phase | Expected files | Objective |
|---|---|---|
| 2C-1: safe pytest default | `backend/conftest.py`, `backend/tests/conftest.py`, `backend/app/db/safety.py`, `backend/app/db/database.py`, `backend/app/core/config.py` | Remove import-time Docker/DB side effects and autouse migrations/truncation; add explicit DB-test option/profile and fail-closed engine guard. |
| 2A: Alembic role switch | `backend/migrations/env.py`, `backend/app/db/migration_database.py`, `backend/tests/test_database_identity_boundaries.py`, `backend/tests/test_migration_compatibility.py` | Validate identities/memberships, external transaction lifecycle, local role/search path, version schema/ownership, and key non-propagation. |
| 2B-1: bootstrap roles | Proposed separate `backend/scripts/` provisioning component (name/API to be reviewed) plus focused static tests/docs | Create/validate approved roles, memberships, DB/schema grants, default privileges, extension baseline, and public-schema ACL under separately approved bootstrap access. No FastAPI/Alembic fallback. |
| 2B-2: post-b2 helper setup | Proposed separate helper-provisioning component plus security integration tests | Securely establish helper schema/table/functions/key and exact ownership/grants after revision 13; no secret in Alembic config or code. |
| 2B-3: C3 refactor | `backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py`, `backend/tests/test_migration_compatibility.py` | Remove superuser/role/bootstrap/global-sweep/key-install work; correct metadata RLS/ACL; retain scoped table-owner constraints/grants/RLS/policy work and fail-closed catalog checks. |
| 2D-1: migration integration | `backend/tests/conftest.py`, `backend/tests/test_migration_compatibility.py`, proposed migration-lifecycle test module | Fresh target migration from blank, legacy state coverage, migration rollback/retry, exact version/object owners. |
| 2D-2: RLS/RBAC integration | `backend/tests/test_tenant_isolation.py`, `backend/tests/test_database_security_integration.py`, RBAC/expense/member-status test modules | Run separate actual-role tests for all relevant CRUD/permissions and bidirectional tenant isolation. |
| 2D-3: operations evidence | New review report and approved backup/restore runbook after implementation review | Capture actual PG16 evidence, open issues, and restore results without secrets. |

Do not edit revisions 1–13. Do not begin C3 or fixture edits in the same patch as the Alembic lifecycle; review each phase independently.

## 9. Failure and recovery analysis

| Scenario | Planned handling |
|---|---|
| Interrupted bootstrap | Provision roles/grants in explicit stages with preflight and transaction where supported. Record a non-secret manifest. Resume only if the state exactly matches an approved checkpoint; otherwise stop for DBA review. Never silently `ALTER ROLE`, revoke memberships, transfer ownership, or drop objects. |
| Bootstrap repeated | Exact approved state may be verified and treated as no-op. Any changed attributes, membership edge/options, owner, extension, public ACL, or existing helper object aborts. No generic repair mode. |
| Interrupted migration | One outer PostgreSQL transaction contains all current transactional DDL and version updates. On exception/disconnect, rollback; verify revision and schema before retry. This is a hypothesis to prove with PG16/Alembic integration, not a result. |
| Retry after failure | Use normal Alembic upgrade from the actual stored revision after identity and schema checks. Never `stamp` to skip incomplete work. If a nontransactional operation is later introduced, require a separately designed recovery path. |
| Partial helper provisioning | Provision helper objects, ACLs, and key atomically. C3 does not run until exact postcondition checks pass. A mismatched or partially present function/table/key blocks; repair through reviewed provisioning, not `IF NOT EXISTS` masking. |
| Missing/mismatched signing key | Fail before C3 and before app integration tests. Do not generate or replace key inside Alembic. Compare values internally through secure provisioning, never display them. Coordinate key rotation as a separate design/change. |
| Already migrated environment | Current target/revision is unknown. Do not run bootstrap/C3 based on source history. First obtain separately approved identity/schema review. Since C3 is forward-only, an already-applied incompatible state needs a reviewed forward corrective migration or isolated restore, never a guessed downgrade/stamp. |
| Future cross-tenant data migration | The schema owner has no BYPASSRLS and `FORCE RLS` makes its DML subject to policies. Prefer per-gym signed-context batches. If cross-tenant access is unavoidable, design a narrow audited one-purpose helper/process with explicit review; never grant BYPASSRLS to `gymos_migrator` or widen routine policies. |
| Dirty existing data prevents same-gym constraints | Preflight detects offending rows and aborts before DDL. Produce a non-secret row-count/report; resolve with an explicitly reviewed data remediation plan, backup, and forward migration. Do not delete or relink records automatically. |
| Backup restore | Restore only into a second isolated disposable target; protect the backup as secret-bearing because `security_keys` is included. Verify roles/ownership/ACLs and key-version matching before any app/test connection. |

## 10. Risks and unresolved questions

1. **Current target is unknown.** No evidence in this plan identifies the active server or whether it is blank, local, or managed. Current/historical container IDs and project references are not current proof.
2. **Bootstrap capability/provider support.** The approved helper design requires a NOLOGIN `BYPASSRLS` role. PG16 requires superuser authority to assign this attribute. A provider that cannot give controlled bootstrap superuser access cannot implement this design unchanged.
3. **Existing data and policy state.** Composite constraints can fail on cross-gym rows; policy replacement can remove custom protections. Preflight must stop on unknown state and preserve data.
4. **Shared `public` privileges.** Revoking `CREATE` from `PUBLIC` may affect unrelated objects or tools. Public schema ownership/default ACLs and actual role grants need a catalog review before any change.
5. **Extension deployment.** The extension's exact installed version, schema and owner are unknown. Trusted-extension installability does not establish provider-specific ownership/grants or the HMAC namespace.
6. **Signing-key lifecycle.** App and DB helper must use the same key version. Current C3 transmits the key through Alembic configuration; removal and secure provisioning must be reviewed before running either path.
7. **Test profile naming and provisioning.** `safety.py` currently supports one exact database profile (`gymos_test`) and a pinned local container. Separate migration and tenant profiles need approved, source-controlled exact targets; no extra target is assumed to exist.
8. **Migration lock and concurrent deploys.** Choose either a single-runner operational lock or a tested transaction advisory lock before rollout. No concurrency mechanism was found in `env.py`.
9. **RLS expression coverage.** Current C3's postflight uses catalog fragments for some policy expressions. The next design must validate complete policy definitions and then test policy outcomes; string searches alone are insufficient.
10. **`gym_users`, audit, and notification integrity.** `uq_gym_user` supports composite expense-actor FKs. Current C3 does not add same-gym composite constraints to audit or notification user references; product semantics need review before extending constraints.
11. **Recovery is restore/forward-fix.** C3 explicitly refuses downgrade. Keep verified backups and a tested restore path before any development migration; no manual stamping fallback.
12. **No PostgreSQL claim.** PostgreSQL 16 docs and local Alembic source inform this plan. Actual transaction, role, ACL, extension, and RLS outcomes remain unverified.

## 11. Ordered implementation sequence and approval gates

| Step | Scope and objective | Static verification | Disposable PG16 verification | Gate before next step |
|---:|---|---|---|---|
| 0 | Review/freeze this plan; approve profile naming, bootstrap boundary, policy reconciliation rules, and helper/key delivery. | Review source references and unresolved decisions only. | None. | Written approval of design; not implied by this plan. |
| 1 | Make default pytest/import path unit-only and side-effect-free; remove autouse DB actions. | Static import/conftest audit, AST, diff review; no pytest yet. | None. | Review the safe test harness before adding DB tests. |
| 2 | Implement Alembic transaction-local role switch and post-switch/reset checks. | Fake-connection order tests, AST/call-path review, no secret propagation. | After separate approval: verify role/session/owner/transaction reset on one disposable PG16 target. | Review exact migration diff and PG lifecycle evidence. |
| 3 | Implement separately controlled bootstrap identity/role/public/extension provisioning. | Check manifest, exact allowlists, idempotent no-op vs fail-closed behavior, secret scan. | After separate approval: verify roles, memberships, ownership, grants and extension state. | Human review of catalog results before helper provisioning. |
| 4 | Implement post-b2 helper/key provisioning. | Verify one execution path, fixed search paths, exact owner/grants, key not in args/logs/Alembic. | After separate approval: positive/negative lookup, tamper, key-mismatch tests. | Human review of helper catalog and secret-handling evidence. |
| 5 | Refactor C3 only; preserve revision ID/order and forward-only downgrade. | Static migration operation inventory; test target policy manifest, no broad sweeps/roles/metadata RLS; `git diff --check`. | After separate approval: run C3 only on prepared disposable database and verify rollback failure case. | Review C3 exact diff plus catalog output before full-chain run. |
| 6 | Restore migration compatibility coverage using the migration test profile. | No unsafe downgrade or ambient connection path; ensure migration tests require explicit option/profile. | After separate approval: blank-to-head chain, b2/helper boundary, legacy normalization/defaults, failure/retry. | Review complete migration report. |
| 7 | Run tenant/RBAC/security integration against the separate tenant profile. | Confirm tests map to actual roles and do not use superuser cleanup. | After separate approval: role/ACL/RLS matrix and Gym A↔Gym B all supported operations. | Review test evidence and any failures; no production-readiness claim from tests alone. |
| 8 | Backup/restore and recovery review. | Document secure artifact handling, no key disclosure. | After separate approval: encrypted backup, isolated restore, repeat identity and tenant checks. | Written recovery acceptance before any deployment discussion. |

No step automatically authorizes the next. Approval to inspect/plan is not approval for code, Docker, database connection, SQL, pytest, Alembic, migration, application startup, or deployment.

## 12. Final recommendation

**READY FOR IMPLEMENTATION REVIEW.** The recommended sequence has clear boundaries: default tests become non-database first; Alembic then switches transaction-locally to the schema owner; privileged bootstrap and post-b2 helper/key provisioning remain separate; routine C3 only manages schema-owner-owned GymOS objects; and PostgreSQL verification is split into migration and tenant profiles.

This verdict does not mean implementation is complete or that a database is ready. The current source remains blocked from migration execution until env.py/C3/test fixtures are refactored and the local target is freshly identified and explicitly approved.

### Recommended references

- [PostgreSQL 16 `SET ROLE`](https://www.postgresql.org/docs/16/sql-set-role.html)
- [PostgreSQL 16 role membership](https://www.postgresql.org/docs/16/role-membership.html)
- [PostgreSQL 16 role attributes](https://www.postgresql.org/docs/16/role-attributes.html)
- [PostgreSQL 16 row security](https://www.postgresql.org/docs/16/ddl-rowsecurity.html)
- [PostgreSQL 16 `CREATE POLICY`](https://www.postgresql.org/docs/16/sql-createpolicy.html)
- [PostgreSQL 16 `CREATE ROLE`](https://www.postgresql.org/docs/16/sql-createrole.html)
- [PostgreSQL 16 security-definer functions](https://www.postgresql.org/docs/16/sql-createfunction.html)
- [PostgreSQL 16 `CREATE EXTENSION`](https://www.postgresql.org/docs/16/sql-createextension.html)
- [PostgreSQL 16 `ALTER DEFAULT PRIVILEGES`](https://www.postgresql.org/docs/16/sql-alterdefaultprivileges.html)
- [PostgreSQL 16 schemas and privileges](https://www.postgresql.org/docs/16/ddl-schemas.html)
- [Alembic 1.20 runtime transaction/version-table API](https://alembic.sqlalchemy.org/en/latest/api/runtime.html)

## 13. Operation ledger

- Files inspected: `backend/app/db/migration_database.py`, `backend/app/db/database.py`, `backend/app/db/safety.py`, `backend/app/db/context_signing.py`, `backend/app/core/config.py` (source only), `backend/migrations/env.py`, `backend/alembic.ini`, all 14 migration files, `backend/conftest.py`, `backend/tests/conftest.py`, `backend/tests/test_database_identity_boundaries.py`, `backend/tests/test_database_security_integration.py`, `backend/tests/test_migration_compatibility.py`, `backend/tests/test_tenant_isolation.py`, relevant RBAC/expense/member-status tests, `backend/scripts/` file inventory, `GYMOS_LEAST_PRIVILEGE_IMPLEMENTATION_BLUEPRINT.md`, `GYMOS_POSTGRES_ROLE_SECURITY_AUDIT.md`, `GYMOS_COMPLETE_PROJECT_AUDIT.md`, Phase 1/2.2/2.3 reports, and local Alembic 1.20.1 runtime source.
- Files modified: **0**.
- Files created: **1** — `GYMOS_PHASE_2_IMPLEMENTATION_PLAN.md`.
- Tests executed: **0**.
- Python execution/syntax checks: **0**.
- Database connections: **0**.
- SQL executed: **0**.
- Alembic operations: **0**.
- Docker operations: **0**.
- Application starts: **0**.
- Git commits/pushes: **0**.
- Phase 2 implementation started: **No**.
