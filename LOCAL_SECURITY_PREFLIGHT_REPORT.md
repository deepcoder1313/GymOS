# GymOS local PostgreSQL security preflight preparation

## Status

**BLOCKED — DO NOT CONNECT.** The current Docker metadata and PostgreSQL identity are unverified. Historical container IDs and IPs are not current proof. No live database state was inspected in this documentation update.

## Required workflow order and approvals

This report follows the same proposed sequence as the rotation plan and command guide:

1. **Stage 1 — Fresh Docker metadata verification:** read-only Docker metadata only; no PostgreSQL connection. Stop unless current container identity, local context, loopback port mapping, IP, `PGDATA`, volume, and mounts are freshly verified and reviewed.
2. **Stage 2 — Identity-only password rotation:** a separate explicit approval is required. This is the sole permitted use of the previously exposed credential, and only to run the identity query and rotate `gymos_dev` via interactive `\password`. Do not run catalog inspection or the full preflight in this session. The same verified PostgreSQL 16 `psql.exe` path must be used for initial and fresh-password connections.
3. **Stage 3 — Full read-only security preflight:** only after Stage 2 succeeds, using the new password only, and after separate explicit approval. The existing SQL starts a read-only transaction and rolls it back.
4. **Stage 4 — Independent human review:** every preflight result must be reviewed. Successful psql exit is not proof of correct RLS or Gym A/Gym B isolation.
5. **Stage 5 — Later operations:** migrations, pytest, application startup, configuration updates, and deployment each require separate approval.

Approval for documentation review does not authorize Docker operations. Stage 1 does not authorize a database connection. Approval for Stage 2 does not authorize Stage 3; Stage 3 approval does not authorize Stage 5.

## Scope and files inspected

Inspected:

- `backend/scripts/local_security_preflight.sql`
- `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS.md`
- `backend/app/db/safety.py`
- `backend/app/db/database.py`
- `backend/app/db/migration_database.py`
- `backend/app/db/context_signing.py`
- `backend/app/core/config.py`
- `backend/app/api/routes/auth.py`
- `backend/app/api/routes/admin.py`
- `backend/migrations/env.py`
- `backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py`
- Relevant base and prior migration files that define the reviewed revision chain and `gym_users` unique key.

The underlying SQL preflight and database security design were not changed by this sequence correction. The PowerShell guide and documentation now identify the full preflight as Stage 3, after successful Stage 2 rotation, with the new password only. No application source, authentication behavior, migration, or database object was changed.

## Source-derived C3 security contract

The C3 migration source was reviewed before writing expected properties. It requires the approved migration session to be `gymos_migrator`, a LOGIN, SUPERUSER, BYPASSRLS, NOINHERIT role with no CREATEDB, CREATEROLE, REPLICATION attributes or role memberships. C3 does not define this as an application identity. The new preflight uses `gymos_dev` only and refuses to silently escalate if its catalog visibility is insufficient.

Expected application role attributes are:

| Role | LOGIN | SUPERUSER | BYPASSRLS | INHERIT | CREATE DB/ROLE, REPLICATION |
|---|---:|---:|---:|---:|---:|
| `gymos_runtime` | yes | no | no | no | no |
| `gymos_platform_runtime` | yes | no | no | no | no |
| `gymos_app` | no | no | no | no | no |
| `gymos_platform_admin` | no | no | no | no | no |
| `gymos_security_definer` | no | no | yes | no | no |
| `gymos_migrator` | yes | yes | yes | no | no |

The only allowed memberships are `gymos_runtime` in `gymos_app` and `gymos_platform_runtime` in `gymos_platform_admin`, each with `INHERIT FALSE`, `SET TRUE`, and `ADMIN FALSE`. The preflight reports both membership directions/options and unexpected pairs. The helper role is expected to have no memberships; it has BYPASSRLS only because the narrowly controlled C3 SECURITY DEFINER functions need it. Its no-login state, lack of memberships, ownership, function settings, ACLs, and source-shape indicators are checked. None of these facts is verified against a live database here.

C3 enables and forces RLS on the 12 listed public tables, including `alembic_version`, and installs a defined policy set on gyms, users, gym_users, and the eight tenant tables. The SQL compares policy name, command, mode, target roles and key expression features, and returns missing, unexpected, or mismatching policy rows. The checks inspect `pg_policies`; they do not prove runtime Gym A/Gym B isolation.

C3 explicitly grants CONNECT to `gymos_runtime` and `gymos_platform_runtime`; it does not normalize all effective database CREATE/TEMPORARY privileges, database ownership, the public schema owner, or legacy table/sequence owners. The preflight reports ACL entries and effective privileges but labels source-undefined ownership/access as unknown instead of inventing an expected owner. It marks any tenant table owned by `gymos_app`, either runtime login, `gymos_platform_admin`, or `gymos_security_definer` as violating C3's ownership guard. `gymos_private`, `security_keys`, and the four signed-context/login lookup functions are expected to be owned by `gymos_security_definer`; additional helper-owned objects are surfaced for review.

C3 intentionally leaves the Supabase-managed `service_role` grants untouched. Its ACLs are reported for review and are not assigned a C3-derived expected state. `PUBLIC`, `anon`, and `authenticated` table ACLs on managed tables are included in the raw ACL/column ACL results; C3 explicitly removes those table privileges. Direct privileges granted to other unmodeled roles are reported as observations, because C3 does not establish a universal expected state for every database role.

The legacy `gym_users` unique constraint `uq_gym_user(gym_id, user_id)` is included because C3's expense actor foreign keys reference that key. The new same-gym constraints are checked by schema, table, exact name, constraint type, ordered local/target columns, referenced table, `pg_get_constraintdef`, validation state, unique-index validity/readiness, deferrability, and FK trigger count/enabled state. Unexpected constraints on inspected GymOS tables are listed separately.

The migration chain in source has the head `c3d4e5e6f6a8`. The SQL reports the current revision, whether it appears at C3, whether it is behind/at/ahead, and ambiguous/unknown states. If `public.alembic_version` is absent, a psql guard emits an explicit blocked message and continues to the rollback instead of querying a missing relation. It does not run Alembic or repair revisions.

## Checks included in the preflight SQL

`backend/scripts/local_security_preflight.sql` now contains:

- A psql target gate inside `BEGIN TRANSACTION READ ONLY`, with a five-second statement timeout. Before any other catalog inspection it checks database `gymos_test`, current and session identity `gymos_dev`, the container-reported IPv4 address, server port 5432, PostgreSQL 16, transaction read-only state, low-privilege login attributes, and absence of any membership involving the inspection login. Mismatch rolls back and exits psql nonzero.
- Role existence and attributes; membership pairs in both directions and membership options.
- Database owner, explicit database ACL entries, effective CONNECT/CREATE/TEMPORARY access, and source-derived checks for C3's direct CONNECT grants.
- Schema owners/ACLs, effective USAGE/CREATE access, and C3-derived expected schema access for the two group roles, two login roles, and helper.
- Table, column, sequence, function, database, schema, and migration metadata ownership/ACL information, with unknown ownership called out explicitly. The inspection identity is rejected if it owns the current database or a protected GymOS table.
- Effective table privileges including DELETE, TRUNCATE, REFERENCES, and TRIGGER; a source-derived table-privilege matrix compares app, platform, both login roles, security helper, anon, and authenticated against C3's expected grants. A separate check flags any effective sequence privilege for those roles.
- A complete effective `users` column-privilege matrix for SELECT, INSERT, UPDATE, and REFERENCES across the application groups, runtime logins, security helper, anon, authenticated, and `service_role`. It compares the exact app/platform selected-column grants and reports the service-role expectation as UNKNOWN because C3 leaves those grants unchanged.
- PUBLIC, anon, authenticated, service_role and other role ACLs are visible in raw ACL results where the catalog exposes them. `service_role` and unrelated-role expectations are not guessed where C3 does not normalize them.
- Sensitive-column privilege flags for `users.hashed_password`; values are never selected. C3 expects no hash SELECT for application/platform roles; its one-account SECURITY DEFINER lookup function is checked via safe source-shape booleans without outputting function source or returned account data.
- RLS enabled/FORCE state for the expected tables, all existing policy metadata/expressions for the inspected relations, and source-derived expected-policy comparisons that reveal unexpected policies.
- pgcrypto HMAC function catalog presence only; it does not call HMAC.
- Exact C3 same-gym FK/check/unique definitions and validation state, plus the supporting base `uq_gym_user` definition.
- Required RBAC/expense columns and current Alembic revision compared to the source chain.

The catalog query results are observations, not automatic pass criteria. A successful psql exit code means only that the target guard passed and statements completed; it does **not** mean every observed policy, grant, owner, function, or constraint is acceptable. Review every result set.

## PowerShell/Docker gate

The command guide now:

- Rejects process-level libpq connection/credential/session override variables by name without reading or printing their values.
- Rejects Docker endpoint override variables, resolves exactly one `docker.exe`, requires the active Docker context endpoint to be one of the approved local Windows named pipes, and then pins inspection to that context.
- Requires current full container ID and IP from freshly reviewed Stage 1 metadata to be entered for the Stage 3 gate; historical IDs/IPs are not treated as proof.
- Uses selective Docker inspection templates that omit container environment and raw process arguments; a separate template returns only `PGDATA`.
- Verifies exact container ID/name, `postgres:16` image tag, running and healthy state, the official entrypoint and default `postgres` command, exact `127.0.0.1:54329`-only host binding, and the current container IP supplied from freshly reviewed Stage 1 evidence. The historical `172.17.0.3` value is not proof and is no longer hardcoded as the expected current IP.
- Reads only the `PGDATA` setting from container environment metadata in memory, then requires exactly one writable `gymos-dev-pgdata` named volume mounted at that exact data directory. Any other mount overlapping the data path fails the gate.
- Runs the Stage 3 preflight only after successful Stage 2 rotation, separate Stage 3 approval, and fresh target checks. It uses only the new password with fixed host/database/user arguments, `-X`, `ON_ERROR_STOP`, an interactive password prompt, and the SQL read-only transaction.
- Resolves exactly one `psql.exe` application, checks its PostgreSQL 16 client version without connecting, and invokes that executable directly rather than a PowerShell alias/function.

The previous Docker lookup could not retrieve daemon metadata and returned no current container ID. No fresh Docker metadata was obtained for this documentation update. The PowerShell gate has not been executed and must fail closed if Docker is unavailable or any metadata differs. The old IP and full ID are historical references only, not current proof.

## Read-only and secret-handling guarantees

The SQL uses psql control commands for the guard and transaction plus `SELECT`/`WITH` catalog queries. It contains no DML, DDL, role/grant/policy changes, temp-table creation, dynamic SQL, Alembic commands, or migration execution. Catalog helper calls are limited to inspection operations such as privilege checks, ACL expansion, constraint-definition rendering, safe function source-shape predicates, and identity/version reporting. The HMAC extension is checked by catalog metadata without invoking it. The SQL does not output function source or select member/payment/financial rows, password-hash values, signing-key values, tokens, or connection strings.

The Stage 3 transaction is read-only and explicitly rolled back. It must use the new password only. A rejected identity performs a rollback and exits before catalog queries. The documented connection uses `gymos_dev` and never falls back to `gymos_migrator`. If `gymos_dev` cannot read a required catalog, stop; do not grant it privileges or use a more privileged identity for this preflight. The earlier Stage 2 identity-only session is the only permitted use of the previously exposed credential and is not an ordinary catalog inspection.

## Limitations and unresolved blockers

1. **Live target unavailable:** Docker daemon metadata was unavailable; no current container identity or volume mapping is confirmed. Status remains **BLOCKED — DO NOT CONNECT**.
2. **No database checks were executed:** actual PostgreSQL roles, grants, policies, owners, function definitions, RLS flags, constraints, and Alembic revision remain unknown.
3. **Inspection catalog visibility is untested:** `gymos_dev` may lack access to some catalogs; no escalation is permitted by these instructions.
4. **Data compatibility is unverified:** no data rows or aggregates were scanned. Existing data may prevent same-gym constraints from applying. A separate, reviewed aggregate compatibility check is required if migration readiness depends on legacy rows.
5. **Constraint state vs source:** catalog definition matching does not test application behavior or prove tenant isolation.
6. **Database ACLs/ownership beyond C3:** where C3 does not define exact owner or effective database-wide privilege, the report marks the property unknown/source-not-normalized; a human must assess the observed state.
7. **Signing-key rotation:** C3 stores the signing material in private database storage, but source does not document a coordinated rotation workflow. This preflight does not inspect key values.
8. **Previously disclosed local credential:** only Stage 2's separately approved identity-only session may use it, solely to run the identity query and rotate `gymos_dev`. Stage 3 catalog inspection must use the new password only. No value is repeated here.

## Static validation and actual actions

Static validation completed:

- Earlier SQL lexical/structural validation recorded 41 SQL statements, a read-only transaction, and a final `ROLLBACK`. The SQL was not modified by this sequence correction, and no PostgreSQL parser or execution was run now.
- Earlier PowerShell static parsing covered prior command text. The current command guide was source-reviewed only; neither PowerShell block was executed or newly parsed in this documentation update.
- The current documentation-only consistency, Markdown structure, whitespace, and secret-pattern check results are recorded in `LOCAL_DB_WORKFLOW_SEQUENCE_AUDIT.md`.
- `git diff --check` was run for this documentation update. It cannot inspect the untracked workflow documents; they receive separate direct whitespace checks.
- The six-document workflow ZIP was assembled and its integrity and secret scan were checked after assembly; details are in the review-package section below.

These checks do not parse or execute SQL on PostgreSQL and do not validate actual PostgreSQL behavior.

No PostgreSQL connection, SQL execution, Alembic command, migration, pytest run, Docker command/API call or state change, Supabase/production/Sony TV Center access, database modification, deployment, commit, or push occurred in this documentation update.

## Review package

The earlier package `review_packages/GymOS_Local_Security_Preflight_Review_2026-12-10.zip` is historical and does not contain this sequence correction. The current bundle `GymOS_Local_DB_Workflow_Sequence_Audit_2026-12-11.zip` contains exactly six entries: the five workflow documents and `LOCAL_DB_WORKFLOW_SEQUENCE_AUDIT.md`. All six decompressed archive entries matched their source documents by SHA-256, and the archive secret-pattern scan returned zero hits. No environment files, application records, or database exports are included.

## Final readiness

**BLOCKED — DO NOT CONNECT.** The prepared SQL is explicitly read-only and targets a low-privilege local login, but the Docker identity and mapping are not currently verified. The package is not production-readiness evidence and does not establish live database security or Gym A/Gym B isolation.
