# GymOS — Database and Environment Discovery

**Review type:** Read-only repository and configuration inspection
**Result:** The active PostgreSQL target is **UNKNOWN**.
**Database connection:** None made.

## A. Database provider indicated by source configuration

The application is written for PostgreSQL and connects through SQLAlchemy's `postgresql+psycopg` driver. The backend source does not identify a live provider or select a provider by itself; its SQLAlchemy engines are built from process environment variables.

The legacy `backend/.env` contains generic `DB_*` keys. Its `DB_HOST` was classified internally as a Supabase hostname, but the hostname and all credential values are withheld. The active engine code does not read those generic `DB_*` values. Therefore this is evidence of a legacy Supabase configuration reference, **not evidence that a running GymOS backend uses Supabase**.

## B. Local versus remote database configuration

- **Effective application target:** **UNKNOWN.** `database.py` reads the separate `APP_DB_*` and `PLATFORM_DB_*` process variables. No such backend database selectors were present in the environment of this inspection process. This environment may differ from the environment of a running service.
- **Migration target:** **UNKNOWN.** Alembic's online path uses `MIGRATION_DB_*`; those variables were not present in the inspection process.
- **Legacy file:** `backend/.env` includes `DB_HOST`, classified as Supabase, plus generic DB keys that the active engine factory ignores.
- **Frontend:** `frontend/.env` has a `VITE_API_BASE_URL` key classified as relative/same-origin. Vite's development proxy sends `/api` to the local FastAPI origin `http://localhost:8000`; that is an API development route, not a PostgreSQL target.
- **Local PostgreSQL:** Historical local database and Docker workflow documents exist, but they are not current proof that the container, port, volume, or database is available or configured for the running backend.

## C. Required environment variables (names only)

The normal backend settings require `SECRET_KEY` and `DATABASE_CONTEXT_SIGNING_KEY`. `ALGORITHM` and `ACCESS_TOKEN_EXPIRE_MINUTES` have source defaults.

Each database identity uses a separate five-variable set:

| Identity | Required names | Enforced role name in source |
|---|---|---|
| FastAPI gym/runtime | `APP_DB_HOST`, `APP_DB_PORT`, `APP_DB_NAME`, `APP_DB_USER`, `APP_DB_PASSWORD` | `gymos_runtime` |
| FastAPI platform | `PLATFORM_DB_HOST`, `PLATFORM_DB_PORT`, `PLATFORM_DB_NAME`, `PLATFORM_DB_USER`, `PLATFORM_DB_PASSWORD` | `gymos_platform_runtime` |
| Alembic/migration | `MIGRATION_DB_HOST`, `MIGRATION_DB_PORT`, `MIGRATION_DB_NAME`, `MIGRATION_DB_USER`, `MIGRATION_DB_PASSWORD` | `gymos_migrator` |

The test-only safety configuration requires `TEST_DB_HOST`, `TEST_DB_PORT`, `TEST_DB_NAME`, `TEST_DB_CONTAINER_ID`, `TEST_RUNTIME_DB_USER`, `TEST_RUNTIME_DB_PASSWORD`, `TEST_PLATFORM_DB_USER`, `TEST_PLATFORM_DB_PASSWORD`, `TEST_MIGRATION_DB_USER`, `TEST_MIGRATION_DB_PASSWORD`, and `TEST_DATABASE_CONTEXT_SIGNING_KEY`. The test code maps these to the three dedicated database identities and enforces a pinned local test target.

`frontend/.env.example` is present and documents `VITE_API_BASE_URL`; no `backend/.env.example` was found.

`backend/.env` key-name inspection showed generic `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME`, and `SECRET_KEY`. Its `DATABASE_CONTEXT_SIGNING_KEY` key was not present in the inspected key-name list; the required setting could still be supplied to a backend process through its environment. No secret values are reported.

## D. Separate runtime, platform and migration identities

**Yes.** Source enforces three distinct connections:

- `get_runtime_engine()` uses `APP_DB_*` and requires the `gymos_runtime` login.
- `get_platform_engine()` uses `PLATFORM_DB_*` and requires `gymos_platform_runtime`.
- `get_migration_engine()` uses `MIGRATION_DB_*` and requires `gymos_migrator`.

The FastAPI database dependency exposes runtime/platform sessions. The migration engine is separate and documented for Alembic and explicitly guarded test setup. No fallback from one identity's settings to another is present in the inspected connection factory. Migration identity checks also validate PostgreSQL role attributes when Alembic connects; those attributes were not checked against a live database here.

## E. Database Alembic would target (without connecting)

`backend/alembic.ini` has an active generic `sqlalchemy.url` entry that classifies as a local placeholder-style driver URL. Its value is withheld. It is **not the online migration target in the current source**: `backend/migrations/env.py` calls `get_migration_engine()`, verifies the migration login, and passes that connection to Alembic. The offline migration path raises an error instead of generating/running offline migrations.

Accordingly, the intended online target is the database named by `MIGRATION_DB_HOST`, `MIGRATION_DB_PORT`, `MIGRATION_DB_NAME`, and `MIGRATION_DB_USER` in the Alembic process environment. Those effective values are unavailable here, so the actual target is **UNKNOWN**. No migration or Alembic command was run.

## F. Docker PostgreSQL configuration

No Dockerfile or Docker Compose file was found at the repository root or in the inspected backend/frontend paths. The backend test safety module and local preflight documentation refer to a Docker-managed local PostgreSQL test target and Docker metadata checks; they do not define or start the container. Historical Docker verification/diagnostic documents are present, but current Docker daemon/container/volume state was not checked.

Relevant repository documents include `LOCAL_DOCKER_VERIFICATION_REPORT.md`, `DOCKER_DAEMON_DIAGNOSTIC_REPORT.md`, `LOCAL_DB_EFFECTIVE_IDENTITY_MAPPING.md`, `LOCAL_DB_PASSWORD_ROTATION_PLAN.md`, `LOCAL_DB_WORKFLOW_SEQUENCE_AUDIT.md`, `LOCAL_SECURITY_PREFLIGHT_REPORT.md`, `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS.md`, and `backend/migrations/README`. They describe historical or staged local database workflows; none proves the current runtime target.

## G. Supabase configuration and metadata

- `supabase/` exists and contains a `.temp` directory with Supabase CLI metadata filenames, including linked-project and pooler metadata. Their contents were not printed or used to select a runtime connection.
- No `supabase/config.toml` or `supabase/migrations/` directory was found.
- No Supabase SDK/client integration was found in the inspected FastAPI database path; it uses direct psycopg connections.
- The legacy `backend/.env` `DB_HOST` is Supabase-classified, but the active database engine does not use that generic variable.

## H. Conflicting or ambiguous configurations

1. `backend/.env` suggests a Supabase PostgreSQL host under the legacy `DB_*` names, while application runtime code requires `APP_DB_*` and `PLATFORM_DB_*` process variables. These are not equivalent configuration paths.
2. Alembic's ini URL is a placeholder-style entry, while online migrations use the independent `MIGRATION_DB_*` connection. The placeholder does not establish a usable migration target.
3. Historical local Docker documents describe a local test setup, while the legacy backend `.env` points to a Supabase-classified host. Neither is proof of the environment used by an active process.
4. The current inspection process contained none of the checked runtime/platform/migration database selector variables. A deployed service, IDE, terminal, or already-running process can have a different environment.
5. `frontend/.env` uses a relative API base, and Vite has a localhost backend proxy for development. Neither reveals which database the backend process behind that API uses.

## I. Information still needed

To identify the configured target without exposing credentials, provide or inspect the **effective process/service configuration** for the backend and migration runner, limited to:

- Whether `APP_DB_HOST`, `PLATFORM_DB_HOST`, and `MIGRATION_DB_HOST` are present, and their coarse classification (local, Supabase, or other managed PostgreSQL).
- Whether their corresponding port and database-name settings are present; values can be withheld if not needed for target identification.
- Which launcher or host supplies those variables (local shell, IDE, Windows service, container, or deployment platform).
- Which environment is intended: local development, Supabase development, or production.

Do not send passwords, tokens, signing keys, connection strings, or full `.env` contents. The live PostgreSQL identity and current Alembic revision remain unknown unless separately verified through an approved database session.

## J. Safest next steps

1. Confirm the intended environment and inspect the backend launcher's effective variable **names** and safe host classifications. Do not infer active settings from `backend/.env` or historical reports.
2. If local Docker PostgreSQL is intended, freshly verify Docker metadata and the exact local target before considering a connection. Historical container IDs, IPs, or reports are not current evidence.
3. If a database identity check is later authorized, use the application's intended engine and a single read-only identity query to confirm database, user, server address, port, and PostgreSQL version. Do not test by printing URLs or credential-bearing settings.
4. Verify runtime, platform, and migration identities separately. Do not run Alembic, pytest, or application startup until the target is known and the required approval is given.

### Actions not performed

No source or configuration files were changed. No database connection, SQL, psql, Docker command, migration, Alembic command, pytest run, application startup, Supabase access, or deployment occurred. No passwords, signing keys, tokens, or full connection strings were printed.
