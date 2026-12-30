# Local GymOS Database Identity Mapping

**Inspection date:** 2026-12-11

**Project:** `C:\Users\Sandeep\Desktop\GymOS`

**Mode:** Read-only source and local configuration inspection.

## Summary

No currently configured value was found for any of the six role-specific username variables in the inspected process, user, machine, or project `.env` sources. The backend requires these variables explicitly and pins each connection path to a dedicated role. A successful application, platform, migration, or guarded test connection cannot use `gymos_dev` under the inspected source checks.

The legacy `backend/.env` contains a `DB_USER` key, but its value was not a valid plain username token and did not exactly equal `gymos_dev`; the value is withheld. The current connection modules do not consume generic `DB_USER`, so this legacy key does not configure their effective database identity.

The only confirmed repository workflow that targets `gymos_dev` is the manually invoked local Stage 3 security preflight. No matching GymOS-related scheduled-task or Windows service definition was found, and no likely GymOS/database process name was present in the process snapshot. Environment blocks of other processes and service-specific environment settings were not inspected.

**Recommendation: BLOCKED — MORE INFORMATION REQUIRED.** The role-specific connections are not configured in the inspected scopes, and process-specific or external consumers cannot be ruled out. This report does not authorize password rotation.

## Effective role mapping

The source reads connection settings from the process environment using `os.environ`; it does not fall back to generic `DB_USER`. Missing required settings raise an error. The observed process, user, and machine scopes had no values for the six variables below. No project `.env` file contained those role-specific keys.

| Connection | Username variable | Effective username in inspected configuration | Equals `gymos_dev`? | Value source / source constraint | Classification |
|---|---|---|---|---|---|
| Application runtime | `APP_DB_USER` | Not configured | No effective username to compare | No process/user/machine or project `.env` value. `backend/app/db/database.py` requires this setting and accepts only `gymos_runtime`. | **NOT_CONFIGURED** |
| Platform runtime | `PLATFORM_DB_USER` | Not configured | No effective username to compare | No process/user/machine or project `.env` value. `backend/app/db/database.py` accepts only `gymos_platform_runtime`. | **NOT_CONFIGURED** |
| Migration connection | `MIGRATION_DB_USER` | Not configured | No effective username to compare | No process/user/machine or project `.env` value. `backend/app/db/migration_database.py` pins the connection to `gymos_migrator`. | **NOT_CONFIGURED** |
| Test runtime | `TEST_RUNTIME_DB_USER` | Not configured | No effective username to compare | No process/user/machine or project `.env` value. `backend/app/db/safety.py` maps this test identity to `gymos_runtime`. | **NOT_CONFIGURED** |
| Test platform | `TEST_PLATFORM_DB_USER` | Not configured | No effective username to compare | No process/user/machine or project `.env` value. `backend/app/db/safety.py` maps this test identity to `gymos_platform_runtime`. | **NOT_CONFIGURED** |
| Test migration | `TEST_MIGRATION_DB_USER` | Not configured | No effective username to compare | No process/user/machine or project `.env` value. `backend/app/db/safety.py` maps this test identity to `gymos_migrator`. | **NOT_CONFIGURED** |

The inspected code would reject `gymos_dev` for each role-pinned path if it were supplied: application, platform, and migration code check the configured username, and test safety maps each test identity to its approved role. This is a source-level constraint, not proof of a running process's environment or of database behavior.

## Legacy `backend/.env` `DB_USER`

`backend/.env` has the generic key name `DB_USER`. Its value was examined only to determine whether it was a plain username and whether it exactly matched `gymos_dev`; the value itself is not included here. It did not exactly match `gymos_dev` and did not have the form of a simple username, so its identity is **UNKNOWN**. The current database engine reads `APP_DB_USER` and `PLATFORM_DB_USER`; the migration path reads `MIGRATION_DB_USER`. The test guard reads the `TEST_*_DB_USER` variables. No active connection path referencing generic `DB_USER` was found. `backend/app/core/config.py` loads `backend/.env` for its declared signing-key setting, but does not define a database username setting.

Therefore, the legacy key does not appear to set an active connection username in the current repository architecture. A separate legacy script or consumer outside the inspected scope could still read it.

## Repository references and local consumers

The exact `gymos_dev` literal was found in documentation and the manual preflight materials, not in backend application or connection source:

- `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS.md`
- `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS_Malformed_Binding_Test.md`
- `backend/scripts/local_security_preflight.sql`
- `LOCAL_SECURITY_PREFLIGHT_REPORT.md`
- `LOCAL_DOCKER_VERIFICATION_REPORT.md`
- `LOCAL_DB_WORKFLOW_SEQUENCE_AUDIT.md`
- `LOCAL_DB_PASSWORD_ROTATION_PLAN.md`
- `LOCAL_DB_PASSWORD_ROTATION_AUDIT_SUMMARY.md`
- `LOCAL_DB_PASSWORD_ROTATION_AUDIT_REPORT.md`
- This report, `LOCAL_DB_EFFECTIVE_IDENTITY_MAPPING.md`

The preflight guide is a manual, separately approved workflow; its mention does not mean a process is currently connected. The source-level identity variables and role pins are in:

- `backend/app/db/database.py`
- `backend/app/db/migration_database.py`
- `backend/app/db/safety.py`
- `backend/app/core/config.py`
- `backend/migrations/env.py`
- `backend/conftest.py`
- `backend/tests/test_database_identity_boundaries.py`

No relevant username assignment or `gymos_dev` reference was found in the scheduled-task definitions or Windows service command definitions available to this inspection. No process with a likely Python, Uvicorn, Gunicorn, Hypercorn, PostgreSQL, psql, Node, or GymOS process name was present at the time of the snapshot. The process check did not inspect arguments or process environments.

## Sources checked and limitations

- Project `.env` files: `backend/.env`, `frontend/.env`, and `frontend/.env.example`. Only the six requested username keys and legacy `DB_USER` were examined; password and other secret values were not read or reported.
- Current PowerShell process, user-level, and machine-level environment scopes: queried only for the six requested username variables and `DB_USER`. All were unset in those scopes.
- Source configuration: inspected the database engine, migration engine, test safety guard, settings loader, Alembic environment, test conftest, and database identity boundary tests. No tests or application modules were executed.
- Scheduled tasks: definitions were searched for the approved username variable names and `gymos_dev`; task arguments were not printed.
- Windows services: service command definitions were searched for the approved username variable names and `gymos_dev`; full command definitions were not printed.
- Local process snapshot: only process names, PIDs, and executable paths were eligible for inspection; no likely matching processes were found. No process arguments, environment blocks, or memory were inspected.

The inspected environment scopes do not reveal environment variables of an already running or differently launched process. Windows service-specific environment data, other local projects, user-profile scripts outside this repository, and custom-named or embedded processes remain outside the verified scope. The earlier user-reported connection using `gymos_dev` is historical evidence and does not establish the current configuration after the role separation changes.

## Final classification and recommendation

All six role-specific username variables are **NOT_CONFIGURED** in the inspected local configuration scopes. The legacy `backend/.env` `DB_USER` identity is **UNKNOWN** and is not consumed by the current repository connection paths. The manual Stage 3 preflight is a **CONFIRMED_GYMOS_DEV** workflow reference, but it is not an active connection.

**BLOCKED — MORE INFORMATION REQUIRED.** Do not infer that password rotation is safe until any process-specific or external configuration that might use `gymos_dev` has been reviewed through an approved, secret-safe procedure.

No database, SQL, psql, Docker, service-start, application-start, test, migration, or password operation was performed. No configuration was changed.
