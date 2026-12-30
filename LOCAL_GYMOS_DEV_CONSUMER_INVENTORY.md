# Local `gymos_dev` Consumer Inventory

**Inspection date:** 2026-12-11

**Scope:** Read-only source, configuration-key-name, and limited process-metadata inspection for `C:\Users\Sandeep\Desktop\GymOS`.

## Executive summary

The current backend source uses separate database-identity configuration namespaces: `APP_DB_*` for the application engine, `PLATFORM_DB_*` for the platform engine, `MIGRATION_DB_*` for migrations, and `TEST_*` variables for guarded tests. The executable backend source does not contain a literal `gymos_dev` reference. The values of these settings were not inspected, so it is unknown whether any of them resolve to `gymos_dev`.

The legacy `backend/.env` exists and contains the key names `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, and `DB_NAME`. Its values were not read. The current connection modules reference the dedicated namespaces above rather than generic `DB_USER`; the legacy file therefore appears unrelated to the current explicit database-connection paths, but an older or external consumer cannot be ruled out.

The local Stage 3 preflight guide and SQL file explicitly target the `gymos_dev` identity for a manually approved read-only workflow. No matching Python, PostgreSQL, psql, Node, Uvicorn, Gunicorn, Hypercorn, or GymOS-named process was found in the limited process snapshot. This does not establish that other projects, Windows services, scheduled tasks, or custom-named processes do not use the identity.

**Recommendation: BLOCKED.** The effective values of the application/test/migration variables and consumers outside this repository remain unknown. This inventory does not establish that rotating the password is safe.

## Inventory

| Finding | File or scope | Variable/key or evidence | Consumer and status |
|---|---|---|---|
| Application and platform database engines | `backend/app/db/database.py` | `APP_DB_*`, including `APP_DB_USER`; `PLATFORM_DB_USER` | **POSSIBLE** — the source explicitly builds separate application and platform connection paths. No inspected value establishes either login as `gymos_dev`. |
| Migration database connection | `backend/app/db/migration_database.py`; `backend/migrations/env.py` | `MIGRATION_DB_*`, including `MIGRATION_DB_USER` | **POSSIBLE** — migrations use a separately configured identity. Whether its effective login is `gymos_dev` is unknown. No migration was run. |
| Test database configuration | `backend/app/db/safety.py`; `backend/conftest.py`; `backend/tests/test_database_identity_boundaries.py` | `TEST_DB_*`, `TEST_RUNTIME_DB_USER`, `TEST_PLATFORM_DB_USER`, `TEST_MIGRATION_DB_USER` | **POSSIBLE** — the guarded test setup can depend on the configured test runtime login. Its effective value was not inspected, so a mapping to `gymos_dev` cannot be ruled out. Tests were not run. |
| Legacy backend environment file | `backend/.env` | Key names only: `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME` | **POSSIBLE** — the file exists, but its values were not read. Current connection modules do not reference generic `DB_USER`. `backend/app/core/config.py` points Pydantic settings at `backend/.env`, but the declared setting there is the database-context signing key; this inspection found no active database-engine consumer of the generic `DB_*` keys. Legacy or external loading remains uncertain. |
| Manual local security preflight | `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS.md`; `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS_Malformed_Binding_Test.md`; `backend/scripts/local_security_preflight.sql` | Explicit `gymos_dev` target references | **CONFIRMED** — these materials describe a manually invoked Stage 3 preflight using the local identity. They do not run automatically. A future approved run must authenticate with the rotated password. |
| Literal identity in application source | Backend application modules under `backend/app` | No literal `gymos_dev` match | **NOT FOUND** — no hardcoded use of this login was found in the scanned application source. Environment-based assignment remains possible. |
| Frontend database configuration | `frontend/.env`; `frontend/.env.example` | Relevant DB identity/configuration key names | **NOT FOUND** — no PostgreSQL identity/configuration keys from the searched set were found in these files. Only key names were inspected. |
| Compose and other repository configuration | GymOS repository text/configuration scan | `gymos_dev`, `DB_USER`, `POSTGRES_USER`, and the listed application/test/migration variable names | **NOT FOUND** — no additional repository configuration consumer was found beyond the files listed here. This does not cover ignored files other than the separately enumerated `.env` files or material outside the repository. |
| Process snapshot | Local process metadata at inspection time; names checked: Python/Pythonw, Uvicorn, Gunicorn, Hypercorn, PostgreSQL/PostgreSQL, psql, Node, and GymOS | Process name, PID, executable path only | **NOT FOUND** — no matching process names were present in the snapshot. Command lines, environment blocks, memory, Windows services, and scheduled tasks were not inspected. |
| Consumers outside the inspected project/process scope | Other local projects, user-profile scripts, Windows services, scheduled tasks, custom-named processes | Not inspected | **UNKNOWN** — their existence and use of `gymos_dev` cannot be determined from this review. |

## Rotation impact

Changing the password for `gymos_dev` would prevent new connections using its old password from authenticating. Any configured `APP_DB_*`, `PLATFORM_DB_*`, `MIGRATION_DB_*`, or `TEST_*` connection that resolves to this login would need its corresponding credential updated through its separately approved configuration workflow. This review did not inspect environment-variable values, password values, or process environments, so it cannot identify such a mapping.

The manual Stage 3 preflight is the only confirmed workflow in the inspected scope that explicitly targets `gymos_dev`; its future interactive connection would need the new password. The preflight must remain separately approved under the existing workflow.

### Legacy `backend/.env` relevance

`backend/.env` contains generic database key names, but its values were not inspected. Current database modules use dedicated role namespaces, and a source scan found no active backend database-engine reference to generic `DB_USER`. The settings module does load `backend/.env` for its declared database-context signing setting. Based on source references, the generic DB fields appear legacy for the current connection architecture; their actual identity and any legacy consumer remain **UNKNOWN**.

### Separate application configuration update

No application configuration update can be confirmed from source alone. If any effective dedicated connection variable maps its user to `gymos_dev`, the matching password configuration would need a separately approved update after rotation. The current `.env` values and process environment were intentionally not inspected. No configuration was changed.

## Inspection scope and limitations

The repository-wide text scan covered non-ignored text/source/configuration files while excluding `.git`, dependency environments, build outputs, and caches. A separate no-ignore pass enumerated project `.env` files and inspected only relevant key names. The exact files with relevant references, plus targeted configuration files, were:

- `backend/app/core/config.py`
- `backend/app/db/database.py`
- `backend/app/db/migration_database.py`
- `backend/app/db/safety.py`
- `backend/conftest.py`
- `backend/migrations/env.py`
- `backend/tests/test_database_identity_boundaries.py`
- `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS.md`
- `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS_Malformed_Binding_Test.md`
- `backend/scripts/local_security_preflight.sql`
- `backend/.env` — key names only
- `frontend/.env` — key names only
- `frontend/.env.example` — key names only
- `LOCAL_SECURITY_PREFLIGHT_REPORT.md`
- `LOCAL_DOCKER_VERIFICATION_REPORT.md`
- `LOCAL_DB_WORKFLOW_SEQUENCE_AUDIT.md`
- `LOCAL_DB_PASSWORD_ROTATION_PLAN.md`
- `LOCAL_DB_PASSWORD_ROTATION_AUDIT_SUMMARY.md`
- `LOCAL_DB_PASSWORD_ROTATION_AUDIT_REPORT.md`

The process check reported only process name, PID, and executable path. No command-line arguments, environment variables, process memory, Windows services, scheduled tasks, Docker metadata, or other user-profile projects were inspected. No database connection, SQL, psql, Docker operation, application startup, test, migration, or password operation was performed.

## Final recommendation

**BLOCKED** — retain this as an inventory for human review. The actual configured database usernames and consumers outside the inspected scope remain unknown. Do not treat this report as approval to rotate the password or as evidence that rotation will not interrupt another local workflow.
