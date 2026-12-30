# GymOS PostgreSQL Role and Migration Security Audit

## Scope and evidence labels

This is a read-only source audit. No PostgreSQL connection, SQL, role operation, container operation, Alembic command, migration, or test was run. The facts in **Known environment findings** below are supplied by the user and were not verified against a live database.

- **Source fact** means directly encoded in the inspected repository.
- **Inferred requirement** means a consequence of the source design or PostgreSQL privilege rules.
- **Unresolved** means static inspection cannot establish the live state or runtime outcome.

## Executive summary

The current migration path requires a specifically named `gymos_migrator` login that is a PostgreSQL **SUPERUSER** and has **BYPASSRLS**, `NOINHERIT`, and no role memberships. It also requires the `gymos_runtime` and `gymos_platform_runtime` login roles to be provisioned before revision C3. The supplied environment says all three logins are absent and the available login is `gymos_dev`; therefore the current configured Alembic path cannot run as supplied. Connecting as `gymos_dev`, even if it is a superuser, does not satisfy the source's pinned username checks.

This is a significant privilege-design decision: creating `gymos_migrator` under the current code means creating a second superuser login for migration work. The source does not support a narrower migration login. A less-privileged architecture would require redesigning C3 and moving superuser-only role provisioning into a separately controlled bootstrap step; it must not be improvised by changing environment variables.

The proposed runtime roles are materially narrower. They are dedicated logins with no administrative attributes and no inherited membership; C3 grants only `CONNECT` and one `SET ROLE` path into a no-login group role. That group then receives narrow table, column, function, and schema privileges and is constrained by RLS. The special `gymos_security_definer` role is `NOLOGIN` but has `BYPASSRLS`; C3 grants it tightly scoped ownership and read/function privileges for signed-context and login-verification functions.

**Current status based on supplied facts:** blocked before C3 role preflight because the pinned migration login and two required application logins are absent. The empty schema means the full migration chain from its root is needed; C3 alone expects the preceding twelve public tables, including `alembic_version`.

## 1. Database connection identities

### Application runtime selectors

[backend/app/db/database.py](backend/app/db/database.py:43) reads exactly five process-environment settings per normal identity: `*_DB_HOST`, `*_DB_PORT`, `*_DB_NAME`, `*_DB_USER`, and `*_DB_PASSWORD`. It raises if any are missing and does not fall back between identities. The engine factories enforce:

| Connection | Required variables | Enforced login |
|---|---|---|
| Gym-scoped API | `APP_DB_HOST`, `APP_DB_PORT`, `APP_DB_NAME`, `APP_DB_USER`, `APP_DB_PASSWORD` | `gymos_runtime` |
| Platform authentication/platform API | `PLATFORM_DB_HOST`, `PLATFORM_DB_PORT`, `PLATFORM_DB_NAME`, `PLATFORM_DB_USER`, `PLATFORM_DB_PASSWORD` | `gymos_platform_runtime` |
| Alembic | `MIGRATION_DB_HOST`, `MIGRATION_DB_PORT`, `MIGRATION_DB_NAME`, `MIGRATION_DB_USER`, `MIGRATION_DB_PASSWORD` | `gymos_migrator` |

`get_runtime_engine()` and `get_platform_engine()` reject any other configured username (`database.py:95–112`). `get_migration_engine()` rejects any username other than `gymos_migrator` (`backend/app/db/migration_database.py:63–69`). The online Alembic environment creates a migration engine and verifies its connected role before executing revisions; offline mode is refused (`backend/migrations/env.py:23–51`).

The Alembic identity validator checks the live role record for `LOGIN`, `SUPERUSER`, `BYPASSRLS`, `NOINHERIT`, no `CREATEDB`, no `CREATEROLE`, no replication, and no memberships (`migration_database.py:11–40, 43–60`). C3 independently requires `current_user = gymos_migrator`, superuser status, BYPASSRLS, noinherit, no create-db/role/replication attributes, and no memberships (`c3d4e5e6f6a8_harden_rls_and_grants.py:1110–1144`).

### Supplied `gymos_dev` role conflict

**User-supplied fact:** `gymos_dev` is the current connection login, is a superuser, and has BYPASSRLS.

**Source fact:** none of the three application engine factories accepts `gymos_dev`. The migration engine also rejects it by name before connecting, and the post-connect migration check rejects it because `current_user` is not `gymos_migrator`.

**Security consequence:** `gymos_dev` remains capable of bypassing all privilege and RLS checks if it is used directly. It must not be configured as `APP_DB_USER`, `PLATFORM_DB_USER`, or `MIGRATION_DB_USER`. The migration source does not alter the `gymos_dev` role or make its broad authority safe. Its credential should be treated as bootstrap/administrator access only, outside the FastAPI runtime.

## 2. Migration graph and behavior

The inspected revision files form one linear chain of fourteen revisions:

```text
c6bec6730eb5 (root: gyms)
  -> 25abe27afa76 (users)
  -> 1df81cd4bd5a (gym_users)
  -> fb07c687260c (members)
  -> b4e3c2282069 (membership_plans)
  -> 89eb4e629053 (member_memberships)
  -> 994e3661315d (payments)
  -> f2943746b0eb (attendance)
  -> aec8bda80b37 (expenses)
  -> 70efb18856d0 (notifications)
  -> 533f7c7167df (audit_logs)
  -> a1b2c3d4e5f6 (staff/RBAC columns)
  -> b2c3d4e5f6a7 (expense workflow/audit changes)
  -> c3d4e5e6f6a8 (role, grants, RLS and same-gym hardening)
```

The parent IDs in each source file match this ordering. The supplied database has no application tables and no `public.alembic_version`, so—if those facts describe the selected database—the appropriate source path is the full chain from the root, not a direct jump to C3. C3 checks for all twelve public tables: eleven application tables (three core plus eight operational, including `audit_logs`) and `alembic_version` (`C3:1165–1180`).

| Revision | Upgrade effect | Downgrade/data risk |
|---|---|---|
| Revision / source | Upgrade effect | Downgrade/data risk |
|---|---|---|
| [`c6bec6730eb5`](backend/migrations/versions/c6bec6730eb5_create_gyms_table.py) | Creates `gyms` and its index. | Drops the table and its data. |
| [`25abe27afa76`](backend/migrations/versions/25abe27afa76_create_users_table.py) | Creates `users` and its index. | Drops the table and its data. |
| [`1df81cd4bd5a`](backend/migrations/versions/1df81cd4bd5a_create_gym_users_table.py) | Creates `gym_users`, foreign keys and indexes. | Drops the table and its data. |
| [`fb07c687260c`](backend/migrations/versions/fb07c687260c_create_members_table.py) | Creates `members` and its index. | Drops the table and its data. |
| [`b4e3c2282069`](backend/migrations/versions/b4e3c2282069_create_membership_plans_table.py) | Creates `membership_plans` and its index. | Drops the table and its data. |
| [`89eb4e629053`](backend/migrations/versions/89eb4e629053_create_member_memberships_table.py) | Creates `member_memberships`, foreign keys and indexes. | Drops the table and its data. |
| [`994e3661315d`](backend/migrations/versions/994e3661315d_create_payments_table.py) | Creates `payments`, foreign keys and indexes. | Drops the table and its data. |
| [`f2943746b0eb`](backend/migrations/versions/f2943746b0eb_create_attendance_table.py) | Creates `attendance`, foreign keys and indexes. | Drops the table and its data. |
| [`aec8bda80b37`](backend/migrations/versions/aec8bda80b37_create_expenses_table.py) | Creates `expenses` and its index. | Drops the table and its data. |
| [`70efb18856d0`](backend/migrations/versions/70efb18856d0_create_notifications_table.py) | Creates `notifications`, foreign keys and indexes. | Drops the table and its data. |
| [`533f7c7167df`](backend/migrations/versions/533f7c7167df_create_audit_logs_table.py) | Creates `audit_logs`, foreign keys and indexes. | Drops the table and its data. |
| [`a1b2c3d4e5f6`](backend/migrations/versions/a1b2c3d4e5f6_add_rbac_staff_and_super_admin_columns.py) | Adds `users.is_super_admin`, `gym_users.is_active`, `gym_users.updated_at`; converts legacy `gym_owner` rows to `owner`; adds a role check. | Rewrites `owner` to `gym_owner` and drops the added columns; status/super-admin data in those columns is lost. |
| [`b2c3d4e5f6a7`](backend/migrations/versions/b2c3d4e5f6a7_add_expense_workflow_and_audit_changes.py) | Adds expense workflow, creator/approver/deleter fields and FKs/indexes/check; adds `audit_logs.changes` JSONB. | Drops all of those columns and the audit changes data. |
| [`c3d4e5e6f6a8`](backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py) | Reconciles roles/memberships/ACLs/policies, installs signed context functions, adds same-gym constraints, enables and forces RLS. | Explicitly refuses downgrade because previous state cannot be reconstructed. |

The base revisions create schema objects; no seed-data creation was identified in those table-creation migrations. `a1` and `b2` have schema/data transformations as shown above. C3 inserts the supplied `DATABASE_CONTEXT_SIGNING_KEY` into its private security-key table; it also creates `pgcrypto` if absent (`C3:159–213`). No migration was run to confirm behavior on the supplied database.

## 3. Exact role design encoded by C3

The role and membership constants are in [C3](backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py:63). Login roles must be provisioned before C3; C3 creates the three no-login groups/helper roles if missing (`C3:1146–1205`).

| Role | Source-required role attributes and memberships | Database/object privileges C3 intends |
|---|---|---|
| `gymos_runtime` | `LOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`, `NOINHERIT`, no `CREATEDB`/`CREATEROLE`/replication. No pre-existing memberships except the exact intended pair. | `CONNECT` on the current database. C3 grants membership in `gymos_app` with `INHERIT FALSE`, `SET TRUE`, `ADMIN FALSE`; no direct table grants. API sets `SET LOCAL ROLE gymos_app`. |
| `gymos_app` | `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`, `NOINHERIT`, no create-db/role/replication. | `USAGE` on `public` and `gymos_private`; execute only `tenant_claim(text)` among private functions. Table privileges: `SELECT` gyms; `SELECT (id, full_name, email, is_active, is_super_admin, created_at)` on users, excluding `hashed_password`; `INSERT (id, full_name, email, hashed_password, is_active, is_super_admin, created_at)` on users; `SELECT/INSERT/UPDATE` gym_users and operational tables `attendance`, `expenses`, `member_memberships`, `members`, `membership_plans`, `notifications`, `payments`; `SELECT/INSERT` audit_logs. No table `DELETE`, `TRUNCATE`, `REFERENCES`, or `TRIGGER`. |
| `gymos_platform_runtime` | `LOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`, `NOINHERIT`, no create-db/role/replication. No unexpected memberships. | `CONNECT` on the current database. C3 grants membership in `gymos_platform_admin` with `INHERIT FALSE`, `SET TRUE`, `ADMIN FALSE`; no direct table grants. |
| `gymos_platform_admin` | `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`, `NOINHERIT`, no create-db/role/replication. | `USAGE` on `public` and `gymos_private`; execute `platform_claim`, `registration_claim`, and the signed single-account `lookup_login_account` function. Table privileges: `SELECT/INSERT/UPDATE` gyms; `SELECT (id, full_name, email, is_active, is_super_admin, created_at)` and `INSERT (id, full_name, email, hashed_password, is_active, is_super_admin, created_at)` on users; `SELECT/INSERT` gym_users. No direct SELECT on password hashes and no broad tenant-table grants. |
| `gymos_security_definer` | `NOLOGIN`, `NOSUPERUSER`, `BYPASSRLS`, `NOINHERIT`, no create-db/role/replication. No runtime/platform membership. | Owns `gymos_private` and security functions/table. Gets `USAGE` on public and the discovered pgcrypto schema, execute on pgcrypto `hmac`, and `SELECT` on `users`, `gyms`, `gym_users`, and `gymos_private.security_keys`. This is an intentionally privileged no-login function-owner role. |
| `gymos_migrator` | `LOGIN`, `SUPERUSER`, `BYPASSRLS`, `NOINHERIT`, no create-db/role/replication attributes, no memberships in either direction. Must be the connected/current user. | Superuser authority, not a granular application grant set. Used only by Alembic/migration setup; it must never be the FastAPI APP or PLATFORM login. |

The app table/column grants are issued at C3 lines 1519–1547; role memberships and database `CONNECT` are issued at lines 1330–1355. C3 also revokes broad existing schema, table, sequence, and column privileges before granting the allowlist (`C3:1357–1517`). It intentionally leaves Supabase's managed `service_role` unchanged (`C3:1397–1418`).

## 4. RLS, ownership, and context requirements

### Policy reconciliation and FORCE RLS

C3 drops all existing policies on the managed twelve public tables before adding its canonical set (`C3:133–156, 2070–2094`). This matters because permissive PostgreSQL policies can combine by OR. Tenant tables receive a restrictive `FOR ALL TO PUBLIC` fence requiring a validated `gym_id` claim, then permissive `gymos_app` operation policies (`C3:505–539`). Core tables have separate gym and platform policies. C3 checks policy name, command, mode, role, and key expression shapes and rejects unexpected policies (`C3:764–1023`).

C3 enables and forces RLS on all eight tenant tables, the three core tables, and `alembic_version` (`C3:30–51, 2080–2094`). The platform group is not given permissive access to ordinary tenant tables. Platform access to gyms/users/gym_users is controlled by separate platform policies and signed platform identity checks.

The `gym_users` RLS policies add database-level role restrictions: an app-scoped actor must have a validated `owner` claim to insert or update staff, and the target role must remain `manager` or `receptionist`. The platform-side insert policy permits `owner` only for the signed platform-registration flow (`C3:603–646, 731–760`). These checks supplement application permissions; they rely on valid signed context.

### Same-gym constraints

C3 adds composite uniqueness and foreign-key constraints tying memberships to a member and plan with the same `gym_id`, payments to the same-gym member/membership, attendance to a same-gym member, and expense actor references (`created_by`, `approved_by`, `deleted_by`) to a `gym_users(gym_id,user_id)` pair (`C3:1025–1085`). These constraints can fail if existing rows violate the new relationships; the supplied statement that the database has no app tables implies no existing application rows, but that is not independently verified.

### Signed transaction context

`Session.after_begin` selects the group role based on the bound engine/context and uses `SET LOCAL ROLE gymos_app` or `gymos_platform_admin` before data queries (`backend/app/db/database.py:212–236`). Login/group membership options must therefore allow `SET ROLE` while keeping `NOINHERIT`. The application sets signed transaction-local context values; the private SECURITY DEFINER functions validate HMAC, backend PID, transaction ID, and claims before RLS accepts them (`database.py:251–289`; `C3:218–385`). Platform login lookup is an explicit signed function that returns one matching account's hash to the caller; `gymos_platform_admin` does not receive direct hash SELECT (`C3:387–501, 1915–1929`).

### Ownership and special roles

C3 refuses to proceed if the app/runtime/platform roles already own managed tables or schema/database objects that its checks cover, and it strips direct grants from those app roles. New base tables are normally owned by the role executing those table-creation revisions; C3 does not explicitly transfer all public-table ownership to a separate no-login owner. Under the supplied empty-schema facts, the current migration login would create the tables. In any non-empty database, existing ownership and default ACL state need live preflight review.

The migration login is a superuser, so FORCE RLS does not constrain it. The supplied `gymos_dev` superuser also bypasses RLS regardless of FORCE. RLS is meaningful for the non-superuser application roles; it does not protect data from superuser credentials.

## 5. Does migration technically require SUPERUSER?

### Current source requirement

**Yes.** This is an explicit current-code requirement, not an inference: `validate_migration_identity()` rejects `is_superuser != true`, and C3 checks `current_user = gymos_migrator` plus `rolsuper` before security DDL (`migration_database.py:26–40`; C3:1110–1119). C3 also creates `gymos_security_definer` with `BYPASSRLS`; PostgreSQL 16 requires a superuser to create a role with `BYPASSRLS` unless the creating role itself has `BYPASSRLS`. PostgreSQL 16 documents that a non-superuser cannot create a SUPERUSER role and cannot grant the BYPASSRLS attribute without superuser/BYPASSRLS authority ([Role Attributes](https://www.postgresql.org/docs/16/role-attributes.html), [CREATE ROLE](https://www.postgresql.org/docs/16/sql-createrole.html), [ALTER ROLE](https://www.postgresql.org/docs/16/sql-alterrole.html)).

### Could a narrower design exist?

**Yes, but it is not the current migration design.** Ordinary table/index/constraint creation can be performed by object owners with schema `CREATE`; object-owner changes require appropriate ownership/role-setting and schema rights ([PostgreSQL 16 privileges](https://www.postgresql.org/docs/16/ddl-priv.html), [ALTER TABLE](https://www.postgresql.org/docs/16/sql-altertable.html)). A safer future architecture could provision cluster-level roles, the BYPASSRLS helper, extension, ownership, and memberships in a narrowly controlled bootstrap phase, then run ordinary schema revisions under a non-superuser migration owner with only needed ownership/DDL rights. C3's current explicit superuser gate and role-provisioning work would have to be redesigned and reviewed for that approach; do not substitute `gymos_dev` or guess a grant list.

This audit does not certify a complete least-privilege alternative for this exact C3 SQL. That needs a separately reviewed migration design and isolated PostgreSQL 16 validation.

## 6. Conflicts and findings

### Critical: migration identity is missing and its required authority is broad

The supplied database lacks `gymos_migrator`, while the migration path insists on this name and on superuser/BYPASSRLS. `gymos_dev` being a superuser is insufficient because it fails the pinned username. Provisioning `gymos_migrator` under the present design requires creating another superuser login. This should be an explicit security decision before any migration.

### High: required app login roles are missing

C3 explicitly requires `gymos_runtime` and `gymos_platform_runtime` to exist with non-privileged login attributes before it starts; it does not create those login roles (`C3:1146–1163`). They must be provisioned independently. C3 creates the group/helper roles if absent and then validates them.

### High: existing superuser credentials bypass every RLS policy

The supplied `gymos_dev` role can bypass RLS and ordinary ACLs. Current engine username pins prevent it from serving as the FastAPI or migration connection, but out-of-band clients or manual tools can still use it. Keep it out of application/test runtime configuration and tightly control its credential.

### Medium: C3 does not reconcile every cluster/database access path

C3 explicitly grants database `CONNECT` to the two application login roles, but the inspected source does not revoke database-level `CONNECT` from `PUBLIC`. It removes relevant schema/table/sequence/column ACLs and public-schema CREATE, but intentionally does not alter Supabase `service_role`. Database-level access and provider-managed service credentials therefore require a separate review; absence of table grants is not the same as inability to connect.

### Medium: RLS depends on matching application signing configuration

C3 requires `DATABASE_CONTEXT_SIGNING_KEY` to be supplied through Alembic configuration, stores it in the private security-key table, and uses it to validate signed transaction context. The application must use the matching key. Missing/incorrect key prevents valid signed claims; the key value was not inspected.

### Medium: migration assumptions require full-chain and extension compatibility

C3 assumes all twelve managed tables already exist and requires `pgcrypto.hmac(bytea,bytea,text)` to be discoverable after `CREATE EXTENSION IF NOT EXISTS pgcrypto` (`C3:159–184, 1165–1180`). On the supplied no-table/no-version state, C3 cannot be applied alone. Availability and schema placement of pgcrypto are unverified.

### Medium: some permissive policies are not backed by table grants

C3 creates a permissive `gyms_app_update` policy, but the listed `gymos_app` table grants include only `SELECT` on `gyms`, not `UPDATE` (`C3:553–562, 1519–1547`). It also creates an app user UPDATE policy while granting `users` SELECT and INSERT columns only (`C3:680–684, 1519–1527`). Policies do not themselves confer SQL privileges, so those operations remain denied to `gymos_app`. The inspected Super Admin gym-status route uses `get_platform_db` and the platform-admin path, so it is not evidence of a missing grant there (`backend/app/api/routes/admin.py:34–76`). No owner gym-settings or user-profile update route was established in this audit; confirm intended API behavior before treating the unused policies as a defect.

## 7. Recommended role provisioning and grants plan (not executed)

1. **Confirm the exact isolated PostgreSQL 16 target** and that the supplied role/table state is accurate. This audit did not verify it.
2. **Make the migration-authority decision first.** Under current source, either explicitly accept a separate `gymos_migrator` superuser login used only by Alembic, or redesign C3 and split privileged bootstrap from routine migrations. Do not point `MIGRATION_DB_USER` at `gymos_dev`; source rejects it. Do not grant superuser/BYPASSRLS to the FastAPI identities.
3. If current C3 is retained, use the already-authorized local bootstrap administrator to create `gymos_migrator` with the exact source-required attributes: `LOGIN SUPERUSER BYPASSRLS NOINHERIT NOCREATEDB NOCREATEROLE NOREPLICATION`, no memberships. Store its credential only in the separately controlled `MIGRATION_DB_*` environment. PostgreSQL roles are cluster-wide, so the login must be created on the target cluster.
4. Separately provision `gymos_runtime` and `gymos_platform_runtime` as `LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT NOCREATEDB NOCREATEROLE NOREPLICATION`, without memberships. C3 grants each its one group membership with `SET TRUE`, `INHERIT FALSE`, and no admin option, plus database `CONNECT`.
5. Let the reviewed C3 create/harden `gymos_app`, `gymos_platform_admin`, and `gymos_security_definer` if missing. If any already exist, inspect their attributes, ownership, default ACLs, and every membership first; C3 fails closed on unexpected states rather than reconciling memberships silently.
6. Keep runtime/platform logins away from direct table/schema grants. Let C3 apply its allowlist and signed-context function grants. Reconcile `PUBLIC`, `anon`, `authenticated`, and provider-managed `service_role` access in a separately reviewed provider-aware plan; do not revoke managed grants blindly.
7. Configure `APP_DB_*`, `PLATFORM_DB_*`, and `MIGRATION_DB_*` as separate identities; verify only names/target classification in reports. Ensure the runtime and Alembic processes receive the matching `DATABASE_CONTEXT_SIGNING_KEY` without exposing it.
8. Before applying migrations, review the extension state, existing owners/default ACLs, role membership directions/options, database CONNECT ACL, and the exact pending migration plan. Then use an isolated backup/disposable target and a separately approved execution step. This audit authorizes no database action.

## 8. Unresolved questions

- Are the user-supplied role/table facts current and for the exact database that the environment variables will select?
- Is a second local superuser credential for migrations an accepted design decision, or should migration execution be redesigned to be non-superuser?
- Are `gymos_app` and `gymos_platform_admin` absent too, or does only the user-specified login-role set lack entries?
- Who owns `public`, the database, extension objects, and default ACLs in the actual target?
- Which existing memberships and membership options are present, including those involving provider-managed roles?
- Does the target PostgreSQL installation have pgcrypto available, and in what schema is `hmac` installed?
- Should owner APIs be able to update `gyms`, and should any route update `users`? The current C3 table grants do not enable those updates under `gymos_app` despite corresponding policy definitions.
- Does the provider grant CONNECT to `PUBLIC` or retain any managed service login with bypass privileges? C3 does not establish the full provider-level state.
- No runtime RLS, migration, or tenant-isolation behavior has been tested in this audit.

## Final assessment

The source separates application, platform, and migration identities, but the migration identity is a superuser by design. The supplied local role state does not satisfy that design, and the app login roles required by C3 are also absent. The safest next action is a human decision on the superuser migration requirement, followed by target-identity and ACL review. **Do not run Alembic or create roles based solely on this source audit.**
