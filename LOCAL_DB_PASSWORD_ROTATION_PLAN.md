# GymOS Local Database Password Rotation Plan

## Status: preparation only

This document prepares a rotation for the isolated local PostgreSQL role `gymos_dev` at `127.0.0.1:54329`, database `gymos_test`, in container `gymos-dev-postgres`.

**No password rotation is authorized or performed by this plan. Explicit user approval is required before connecting to PostgreSQL or changing the role password.** Current Docker metadata and PostgreSQL identity are unverified; historical container IDs and IPs are not current proof. Do not use this procedure with Supabase, production, Sony TV Center, or any other database.

**Execution authorization: NOT GRANTED.** The procedure below is a plan only. Do not treat this document as approval to run its commands.

## Configuration references inspected

Source was inspected for variable names, code paths, and file names only. `.env` values, process environment values, passwords, and connection URLs were not read or printed. The old password was not searched for.

### Database credential variable names

The current SQLAlchemy engine factory constructs these explicit environment-variable sets:

| Connection identity | Environment variables |
|---|---|
| FastAPI application runtime | `APP_DB_HOST`, `APP_DB_PORT`, `APP_DB_NAME`, `APP_DB_USER`, `APP_DB_PASSWORD` |
| FastAPI platform runtime | `PLATFORM_DB_HOST`, `PLATFORM_DB_PORT`, `PLATFORM_DB_NAME`, `PLATFORM_DB_USER`, `PLATFORM_DB_PASSWORD` |
| Alembic migration connection | `MIGRATION_DB_HOST`, `MIGRATION_DB_PORT`, `MIGRATION_DB_NAME`, `MIGRATION_DB_USER`, `MIGRATION_DB_PASSWORD` |

The application database factory reads these from the process environment. The current source expects the separate identities `gymos_runtime`, `gymos_platform_runtime`, and `gymos_migrator`; `gymos_dev` is not an expected application or migration login. Do not put the `gymos_dev` password into any of those three identity-specific password variables.

The test safety configuration uses separate variables:

- Target/container: `TEST_DB_HOST`, `TEST_DB_PORT`, `TEST_DB_NAME`, `TEST_DB_CONTAINER_ID`.
- Runtime login: `TEST_RUNTIME_DB_USER`, `TEST_RUNTIME_DB_PASSWORD`.
- Platform login: `TEST_PLATFORM_DB_USER`, `TEST_PLATFORM_DB_PASSWORD`.
- Migration login: `TEST_MIGRATION_DB_USER`, `TEST_MIGRATION_DB_PASSWORD`.
- Test signing configuration: `TEST_DATABASE_CONTEXT_SIGNING_KEY`.

The test guard maps its test role credentials into the corresponding application/migration identities and rejects conflicting settings. Source does not reference a general `TEST_DB_PASSWORD` variable. The test file `backend/tests/test_database_identity_boundaries.py` references `APP_DB_PASSWORD` and `DB_PASSWORD` names in its configuration-boundary tests; those are source references, not evidence that either variable currently contains the old password.

### Local configuration files

The repository contains these environment files (only file names and selected variable names were checked):

| File | Database-related key names found | Rotation treatment |
|---|---|---|
| `backend/.env` | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | These are legacy keys. The current engine factory does not consume this `DB_*` set. If a local utility still uses them and `DB_USER` is `gymos_dev`, replace `DB_PASSWORD` through a secure editor after rotation. Otherwise remove the stale legacy database keys after confirming no local tool depends on them. Do not copy them into the current runtime or migration identities. |
| `frontend/.env` | No database credential key names found | No database password update indicated. |
| `frontend/.env.example` | No database credential key names found | No database password update indicated. |

No separate repository test `.env` file was found. The test passwords are supplied through process/CI environment variables rather than a discovered test environment file. Their current values and whether any reuse the old password were not inspected. Update a test password only if its matching `*_DB_USER` is intentionally the account being rotated; under the current identity design, these should remain the dedicated runtime, platform, and migration roles rather than `gymos_dev`.

`backend/app/core/config.py` loads `backend/.env` for the Pydantic application settings, while the database factory reads `APP_DB_*` and `PLATFORM_DB_*` directly from the process environment. Thus, editing `backend/.env` alone does not configure the current SQLAlchemy database engines. The current Alembic connection separately uses `MIGRATION_DB_*`.

## Mandatory read-only pre-connection gates

These are connection gates for separately approved Stages 2 and 3, not additional operational stages. Stage 1 remains the first operational step. Complete the applicable gates before any database connection. A failed or uncertain gate is a hard stop. These are planned checks only; none was executed while preparing this revision.

### 1. Detect endpoint and credential overrides by name only

In the PowerShell process that would be used for the later manual operation, check whether any of the following variables are present. Read only their names/presence; never retrieve or print their values:

```powershell
$relevantOverrides = @(
    'PGHOST', 'PGHOSTADDR', 'PGPORT', 'PGDATABASE', 'PGUSER', 'PGPASSWORD',
    'PGPASSFILE', 'PGSERVICE', 'PGSERVICEFILE', 'PGOPTIONS', 'PGTARGETSESSIONATTRS',
    'PGSSLMODE', 'PGSSLROOTCERT', 'PGSSLCERT', 'PGSSLKEY', 'PGSSLCRL',
    'PGSSLCRLDIR', 'PGCHANNELBINDING', 'PGCONNECT_TIMEOUT', 'PGREQUIREAUTH',
    'PGGSSENCMODE', 'PGAPPNAME',
    'DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_TLS_VERIFY', 'DOCKER_CERT_PATH',
    'DOCKER_CONFIG'
)
$presentOverrides = @($relevantOverrides | Where-Object { Test-Path "Env:$_" })
if ($presentOverrides.Count -gt 0) {
    $namesOnly = $presentOverrides -join ', '
    throw "STOP — endpoint/credential override variable names are present: $namesOnly. Do not connect, and do not clear them silently."
}
```

If the check stops, report the variable **names only** and end the procedure. Do not print values, unset or modify variables, or continue using an assumed endpoint. Any remediation requires a separately reviewed and explicitly approved environment change; after that change, restart all applicable target and connection gates before the separately approved stage. This plan does not authorize that remediation.

### 2. Resolve and record the psql client before connecting

Before any database connection, resolve exactly one `psql.exe` application, save its fully resolved path as `$psqlExe`, invoke that exact path with only its `--version` option, and record the returned client version. Use the same fully resolved, version-verified path for both the initial connection and fresh-password verification. This is a local executable version check and must not include connection arguments. Do not install or download a client. Stop if the executable is missing, ambiguous, returns an error, or is not the approved PostgreSQL 16 client. Never fall back to a generic executable name or another `psql.exe`.

The version check must happen before the fixed-host psql connection in the rotation procedure. Do not invoke psql with `-h`, `-U`, or `-d` until this gate and the Docker metadata gate have passed.

### 3. Review possible local consumers of `gymos_dev`

Perform a read-only dependency inventory before rotation:

- Search repository scripts, utilities, launch/task configuration, and local operator documentation for the role name `gymos_dev` and database-user setting names such as `DB_USER`, `APP_DB_USER`, `PLATFORM_DB_USER`, `MIGRATION_DB_USER`, and their test equivalents. Produce file paths and matched identifier names only; do not print matching source lines, `.env` contents, password values, or connection strings.
- Inventory running GymOS-related processes using only process name, PID, and executable path. Do not inspect command-line arguments, process environment blocks, memory, or open connection strings; these can contain secrets.
- Compare safe source/config references to the active process inventory. A process name or executable path alone cannot establish which PostgreSQL identity it uses. Do not infer that a running service is independent of `gymos_dev` unless its configured identity is established without viewing secret values.
- Report any confirmed local scripts/utilities/processes that use `gymos_dev`, and separately list unresolved possible consumers. If identity cannot be established safely, report **UNKNOWN** and do not rotate while an active or consequential consumer remains unresolved; obtain an explicit operational decision first.

Source-only dependency findings: `backend/scripts/local_security_preflight.sql` and its command guide name `gymos_dev` as the planned inspection login. This is a documented future preflight consumer, not evidence of an active connection. The FastAPI and migration source uses separate runtime/platform/migration roles and does not identify `gymos_dev` as one of those identities. A legacy `DB_USER` key name was previously observed in `backend/.env`, but its value was not read, so its configured identity is **UNKNOWN**. A read-only process-name/path inventory found no visible `python`, `pythonw`, `uvicorn`, `gymos`, `node`, `psql`, or `postgres` process names in this session. Because process arguments and environment values were not inspected, and services may use other process names or be outside this session's visibility, any other active consumer remains **UNKNOWN**. Do not treat these findings as a complete consumer inventory.

## Stage 1 — Fresh Docker metadata verification (no PostgreSQL connection)

This stage is read-only Docker metadata inspection only and does not authorize a PostgreSQL connection. Confirm the active Docker context is an approved local Windows named pipe; never inspect a remote context. Inspect `gymos-dev-postgres` and confirm its full current container ID, exact name, `postgres:16` image, expected PostgreSQL entrypoint/command, running state, configured healthy status, and current network address. Confirm the only PostgreSQL mapping is container `5432/tcp` to host `127.0.0.1:54329`, with no other host binding. Read only filtered `PGDATA`; confirm `gymos-dev-pgdata` exists with local volume scope and is mounted read/write at exactly that path, with no overlapping mount. Record the current full ID and IP and have them reviewed before proceeding. Historical IDs and IPs are references only, not current proof. Stop if any metadata is absent, differs, or cannot be reviewed.

## Stage 2 — Identity-only password rotation (separate explicit approval)

Stage 2 may begin only after Stage 1 passes, local consumers have been reviewed or their uncertainty explicitly accepted, and you separately approve this identity-only session. The previously exposed credential may be used only to establish this session and rotate `gymos_dev`; it must not be used for ordinary catalog inspection. Stage 2 is not the full security preflight.

1. Apply the mandatory environment override gate above in the PowerShell session for Stage 2. If any listed libpq or Docker override is present, stop and report its variable name only. Do not clear or modify variables or continue under an assumed endpoint.
2. Before connecting, resolve exactly one `psql.exe`, save its fully resolved path as `$psqlExe`, invoke that exact path with only `--version`, and confirm PostgreSQL 16. Use this same path for both Stage 2 connections. Do not install/download a client, use a generic executable name, or fall back to another executable. Do not put credentials in commands, command arguments, SQL files, environment variables, shell history, or reports.
3. Connect only to the freshly verified local target using these fixed arguments. Enter the previously exposed credential only at the hidden prompt:

   ```powershell
   & $psqlExe -X -W -h 127.0.0.1 -p 54329 -U gymos_dev -d gymos_test
   ```

4. Before changing anything, run only this identity query in the initial session. Verify database `gymos_test`, `current_user` and `session_user` as `gymos_dev`, server IP matching the freshly reviewed Stage 1 container IP, server port `5432`, and PostgreSQL major version 16. If any field differs, exit without rotating. Do not run the full preflight, catalog inspection, or application query in Stage 2:

   ```sql
   SELECT current_database(), current_user, session_user,
          inet_server_addr(), inet_server_port(), version();
   ```

5. If and only if identity matches, rotate only `gymos_dev` using psql's interactive password command. Enter the new password only at the hidden prompts; do not use a typed `ALTER ROLE ... PASSWORD` statement:

   ```text
   \password gymos_dev
   ```

   If the operation is denied or reports an unexpected target, stop; do not switch to the migration identity as a workaround.
6. Exit psql with `\q`. Start a **new** process by invoking the same exact `$psqlExe` path resolved and version-verified before the initial connection, with the same fixed endpoint and `-W` arguments. Never use a generic executable name or fall back to another `psql.exe`. Enter the new password at the hidden prompt and repeat the identity-only query. A new connection is required to verify the new credential; the session that performed the rotation was authenticated before the password changed.
7. Close the verification session. Do not run the full preflight, catalog inspection, migrations, pytest, or application startup during Stage 2. Never use `gymos_migrator` or another privileged identity as a fallback.

The identity query displays only database/user/network/version metadata, not credentials or application rows. Successful authentication in the fresh session confirms the new password without printing it. If the password command reports an error, or the fresh connection or identity check fails after the rotation, stop. Do not retry, attempt an automatic rollback, or switch to `gymos_migrator` or another privileged identity. Record only the non-secret error and target metadata, close any remaining session, and request a separately approved local recovery decision.

## Stage 3 — Read-only PostgreSQL security preflight (separate explicit approval)

Stage 3 is permitted only after Stage 2 succeeds and the new password is verified. Obtain separate explicit approval for the full preflight and use the new password only; the previously exposed credential is not allowed for catalog inspection. Re-run the Docker and environment override gates for this session, then run the existing `backend/scripts/local_security_preflight.sql` using the documented PowerShell guide and the exact local target. The SQL must start its read-only transaction and roll it back. Do not modify it, add writes, or substitute a privileged login. Missing catalog visibility means stop, not escalate.

## Stage 4 — Independent human review of preflight results

An independent human must review every result set, including unknowns, mismatches, missing/unexpected catalog objects, grants, owners, policies, constraints, and migration revision. A successful psql exit means only that the target guard passed and read-only statements completed; it does not prove RLS correctness or Gym A/Gym B isolation.

## Stage 5 — Later work requires separate approval

Migrations, pytest, application startup, configuration updates, and deployment each require separate explicit approval and a safety review. Approval for any earlier stage does not authorize these later actions.

## Possible configuration updates — separate approval required

Password rotation does not authorize any configuration update. Each `.env`, test credential, process/service setting, or external secret-store change is a separate activity requiring your explicit approval. Do not perform configuration updates as part of the rotation session.

- `gymos_dev` is the local inspection/development account, not the FastAPI runtime, platform runtime, or Alembic migration identity in the current source. Keep its password separate from `APP_DB_PASSWORD`, `PLATFORM_DB_PASSWORD`, and `MIGRATION_DB_PASSWORD`.
- If a local utility is confirmed to use the legacy `backend/.env` `DB_*` keys and its `DB_USER` is confirmed to be `gymos_dev`, propose updating only its `DB_PASSWORD` with the new value using a secure editor that does not echo the value; make that edit only after separate explicit approval. If no utility uses those obsolete keys, propose their removal in a separate file-change task; do not remove them as part of password rotation.
- Do not place the new password in frontend configuration, source files, a command line, `PGPASSWORD`, test variables for other roles, or a report.
- If a dedicated, approved local inspection client stores a `gymos_dev` credential outside the repository, propose updating it through its secure secret-entry mechanism only after separate explicit approval. The storage location cannot be identified from source without inspecting secret stores or process values, which this task forbids.
- Do not edit role-specific test credentials under this plan. If a test login appears configured as `gymos_dev`, stop and obtain a separate security decision; the current test architecture expects dedicated runtime, platform, and migration roles. Do not inspect or print credential values to compare them.

## Separate authorization boundaries

Each item below is a distinct activity. Authorization for one does not authorize another:

| Activity | Authorization boundary |
|---|---|
| Documentation/source review | Read-only review only; no system or database operation. |
| Fresh Docker metadata verification | Separate read-only step; no container or volume changes. |
| Stage 1 Docker metadata verification | Read-only metadata only; does not authorize PostgreSQL access. |
| Stage 2 identity-only `gymos_dev` rotation | Requires separate explicit approval after Stage 1 and consumer review; permits only the identity query and interactive password change. |
| Stage 3 full read-only PostgreSQL preflight | Requires separate explicit approval after Stage 2; use the new password only and roll back the read-only transaction. |
| Stage 4 result review | Independent human review; a successful psql exit does not prove RLS or tenant isolation. |
| Stage 5 later work | Migrations, pytest, application startup, configuration updates, and deployment each require separate explicit approval and safety review. |
| Production deployment or any production/Supabase access | Not authorized by this plan; requires a separate explicit decision and procedure. |

## Preparation/execution boundary

Preparation completed: source environment-variable names and repository environment-file names were inventoried without exposing values; the five-stage local-only workflow and target guards are documented here. Override, psql-version, dependency, Docker, and PostgreSQL identity checks have **not** been performed for this workflow. Current Docker metadata and PostgreSQL identity remain unverified; current process dependencies remain unknown.

Execution remains unauthorized and requires your explicit approval. No PostgreSQL connection, SQL command, psql invocation, password change, environment-file edit, environment-variable value inspection, migration, pytest run, application startup, Docker command or modification, Supabase/production access, or deployment occurred during this update.
