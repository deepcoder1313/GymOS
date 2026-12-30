# GymOS Database Configuration Source Trace

## Scope and safety

This is a read-only source/configuration inspection. No application code, Uvicorn, database, PostgreSQL, Supabase, SQL, Alembic, migration, or pytest operation was run. Environment files were checked for **key names only**; this report contains no credential values or connection strings. Source references establish what the code can use, not which target a live process currently uses.

## Executive finding

The active database target is **UNKNOWN** from repository source alone. In normal application and migration execution, the engine factories read their respective `*_DB_*` values directly from the process environment. The code does not load those database selectors from `backend/.env`, translate generic `DB_*` variables, or fall back to a generic database URL.

Pydantic Settings does read `backend/.env`, but the settings model declares application signing/configuration fields rather than database fields. The generic database key names found in that dotenv file therefore do not configure the current SQLAlchemy engines.

## Confirmed code findings

### 1. Dotenv loading

- [backend/app/core/config.py](backend/app/core/config.py:12) sets `ENV_FILE` to `backend/.env`.
- Lines 15–33 define `Settings` with `SECRET_KEY`, `DATABASE_CONTEXT_SIGNING_KEY`, `ALGORITHM`, and `ACCESS_TOKEN_EXPIRE_MINUTES`; its Pydantic configuration sets `env_file=ENV_FILE` and `extra="ignore"`.
- The database fields are not declared on `Settings`. Therefore, Pydantic's dotenv loading does not provide database selectors to the engine factories. Process environment takes precedence over dotenv values for the declared Settings fields.
- The test branch at lines 36–43 disables dotenv loading (`_env_file=None`) and supplies its test signing settings through the test safety module.

**Answer:** Some application settings are loaded from dotenv; the normal database selectors are not.

### 2. Normal runtime and platform database configuration

[backend/app/db/database.py](backend/app/db/database.py:43) implements `_engine_settings(identity)`. Outside test mode it constructs these names and reads them with `os.environ.get()` (lines 48–66):

| Identity | Required environment-variable names | Enforced login |
|---|---|---|
| Gym/runtime | `APP_DB_HOST`, `APP_DB_PORT`, `APP_DB_NAME`, `APP_DB_USER`, `APP_DB_PASSWORD` | `gymos_runtime` |
| Platform runtime | `PLATFORM_DB_HOST`, `PLATFORM_DB_PORT`, `PLATFORM_DB_NAME`, `PLATFORM_DB_USER`, `PLATFORM_DB_PASSWORD` | `gymos_platform_runtime` |

`_make_engine()` constructs a SQLAlchemy URL from those selected values (lines 69–91). It does not call Pydantic Settings or read a dotenv file. `get_runtime_engine()` and `get_platform_engine()` enforce their respective login names (lines 95–112).

No normal-path mapping from generic `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, or `DB_PASSWORD` to either group was found. An existing static test expresses this boundary in [backend/tests/test_database_identity_boundaries.py](backend/tests/test_database_identity_boundaries.py:213), but tests were not run for this investigation.

### 3. Migration database configuration

[backend/app/db/migration_database.py](backend/app/db/migration_database.py:63) obtains its engine through `_engine_settings("MIGRATION")`; it requires `MIGRATION_DB_HOST`, `MIGRATION_DB_PORT`, `MIGRATION_DB_NAME`, `MIGRATION_DB_USER`, and `MIGRATION_DB_PASSWORD`, with `MIGRATION_DB_USER` pinned to `gymos_migrator` (lines 64–69).

[backend/migrations/env.py](backend/migrations/env.py:30) uses that engine for online Alembic execution and verifies the connected migration identity (lines 35–45). Offline migration is explicitly refused (lines 23–27). `backend/alembic.ini:89` contains a generic placeholder `sqlalchemy.url`; the online migration path shown in `env.py` does not use it to create the connection.

### 4. Test-only database configuration

When the safety module recognizes test mode, `database.py` delegates to `get_test_database_settings()` rather than the normal selectors. [backend/app/db/safety.py](backend/app/db/safety.py:19) requires the exact test target names `TEST_DB_HOST`, `TEST_DB_PORT`, and `TEST_DB_NAME`, plus `TEST_DB_CONTAINER_ID`; it also requires:

- `TEST_RUNTIME_DB_USER`, `TEST_RUNTIME_DB_PASSWORD`
- `TEST_PLATFORM_DB_USER`, `TEST_PLATFORM_DB_PASSWORD`
- `TEST_MIGRATION_DB_USER`, `TEST_MIGRATION_DB_PASSWORD`
- `TEST_DATABASE_CONTEXT_SIGNING_KEY`

The guard checks the expected local test target and role names, rejects conflicting corresponding `APP_DB_*`, `PLATFORM_DB_*`, or `MIGRATION_DB_*` values, and rejects alternate URL/libpq connection overrides (safety.py:88–170). It maps the test target and identity-specific test login/password names into the three engine groups (lines 123–138 and 180–196). This is an explicit test-only mapping; it is not a mapping from generic `DB_*` values.

### 5. Missing values and startup timing

- `SECRET_KEY` and `DATABASE_CONTEXT_SIGNING_KEY` are required `Settings` fields. If unavailable from the process environment or the configured dotenv file, Pydantic Settings fails while `app.core.config` is imported. `DATABASE_CONTEXT_SIGNING_KEY` must have at least 32 UTF-8 bytes (`config.py:17–27`).
- A missing or empty selector in a database identity group causes `_engine_settings()` to raise `RuntimeError` naming the missing variable(s) (`database.py:56–65`). An invalid port also raises `RuntimeError`.
- The engine factories are called by database dependencies; the source does not create a database engine in `app/main.py` during FastAPI object construction. As a result, absence of a DB group may not prevent the FastAPI module from importing, but database-backed requests using that identity will fail when they first request its engine.
- A database-backed functional service needs the APP group for gym-scoped operations and the PLATFORM group for platform login/registration and platform APIs. Alembic additionally needs the MIGRATION group. Which endpoints are exercised determines which groups are first required at runtime.

### 6. Fallbacks and other configuration sources

- No normal runtime fallback to generic `DB_*`, `DATABASE_URL`, Supabase URL variables, or another engine identity was found. `database.py` raises on missing explicit settings; it does not fall back from APP or PLATFORM to MIGRATION.
- The test guard explicitly rejects `DATABASE_URL`, `SQLALCHEMY_DATABASE_URL`, `SQLALCHEMY_DATABASE_URI`, `SUPABASE_DB_URL`, `POSTGRES_URL`, `POSTGRESQL_URL`, `DB_URL`, and `DATABASE_URI` when test configuration is active (`safety.py:140–153`).
- No Python `load_dotenv()` or `dotenv_values()` database-selector loader was found. The only active dotenv configuration found is the Pydantic `env_file` in `config.py`.
- Repository filename searches found no PowerShell, batch, shell, Docker Compose, or IDE launch configuration that supplies the three normal selector groups. No backend `.env.example` was found. The inspected `backend/.env` key names are `DB_HOST`, `DB_NAME`, `DB_PASSWORD`, `DB_PORT`, `DB_USER`, and `SECRET_KEY`; values were not read. The frontend dotenv files contain only `VITE_API_BASE_URL`, which configures the browser API origin rather than PostgreSQL.
- The frontend configuration therefore does not establish the backend database target. The FastAPI process inherits whatever environment its parent launcher supplies; the repository does not establish that launcher's effective environment.

## Direct answers

1. **Does code load database selectors from dotenv?** No. Pydantic loads `backend/.env` for declared Settings fields, which exclude database selectors.
2. **Does code translate generic `DB_*` into the three groups?** No on normal application or migration paths. Test mode has an explicit `TEST_*` mapping only.
3. **Are selectors loaded from another configuration file?** No active source was found. The test guard uses explicit test process variables. The Alembic URL entry is a placeholder and the online path uses the migration engine factory.
4. **Are normal database URLs built from `os.environ`?** Yes. Each normal engine factory uses only its named group from `os.environ`; the SQLAlchemy URL is constructed from those values. Test mode uses the separately validated `TEST_*` mapping.
5. **What if variables are missing?** Missing application signing settings fail during configuration import. Missing database identity values fail when that identity's engine is first requested; no implicit fallback occurs.
6. **Is there a hidden Supabase, Docker PostgreSQL, or `DATABASE_URL` fallback?** None was found in normal connection code. Docker is inspected only by the guarded test-safety workflow. A legacy generic DB key set exists in `backend/.env`, but its values were not inspected here and it is not consumed by the current engine factories.
7. **What exact configuration is required?** Supply `SECRET_KEY` and a `DATABASE_CONTEXT_SIGNING_KEY` of at least 32 bytes through the process environment or `backend/.env`. Supply all five APP variables with `APP_DB_USER=gymos_runtime` for gym-scoped APIs; all five PLATFORM variables with `PLATFORM_DB_USER=gymos_platform_runtime` for platform flows. Supply all five MIGRATION variables with `MIGRATION_DB_USER=gymos_migrator` only for Alembic. Use the separate explicit `TEST_*` set only under the guarded test workflow. No values are recorded in this report.

## Configuration-file and documentation inventory

| Inspected source | Result |
|---|---|
| `backend/app/core/config.py` | Pydantic dotenv source for application Settings; no DB selector fields. |
| `backend/app/db/database.py` | Direct APP/PLATFORM process environment selectors; no normal fallback. |
| `backend/app/db/migration_database.py` | Direct MIGRATION group via shared selector loader; pinned migration login. |
| `backend/app/db/safety.py` | Explicit TEST-only mapping, target checks, and alternate connection override rejection. |
| `backend/migrations/env.py`, `backend/alembic.ini` | Online migration engine is explicit; offline mode is rejected; ini URL is a placeholder. |
| `backend/.env` | Key names only: legacy generic DB names and `SECRET_KEY`; values not inspected. |
| `frontend/.env`, `frontend/.env.example` | Key name only: `VITE_API_BASE_URL`; unrelated to PostgreSQL. |
| Launch/config filename search | No backend launcher, compose file, or IDE launch configuration found in the searched repository paths. |
| Repository configuration documentation | Reviewed existing database/runtime/launch documentation; it describes selector names but does not provide an active process environment or database target. |

## Confirmed findings versus unknowns

**Confirmed from source:** connection identity groups, variable names, required login names, dotenv scope, failure behavior, test-only mapping, and Alembic's online connection path.

**Unknown:** which environment variables are present in the process that would actually run FastAPI or Alembic; the values and provider class of those process targets; whether an external IDE, Windows service, shell profile, deployment system, or operator script supplies them; and whether any live database is reachable. The legacy `backend/.env` database values were not disclosed or used to infer the active target.

**Conclusion:** configuration source behavior is established, but the actual active database cannot be determined from repository source. It remains **UNKNOWN** until the intended launch process's effective variable names and sanitized host classifications are independently verified. No live connection verification was performed.
