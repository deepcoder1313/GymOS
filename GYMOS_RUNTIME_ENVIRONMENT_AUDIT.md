# GymOS — Runtime Environment Configuration Audit

**Audit type:** Read-only source, file-name, safe environment-name, and process-metadata review
**Active database target:** **UNKNOWN**
**No database connection was made.**

## Summary

The code does not obtain database endpoints from the legacy generic `DB_*` entries in `backend/.env`. Runtime database engines read `APP_DB_*` and `PLATFORM_DB_*` directly from the operating-system process environment; the migration engine reads `MIGRATION_DB_*` the same way. Pydantic Settings loads `backend/.env` for application settings, but the engine configuration is separate and does not consume that dotenv file for database URLs.

The legacy `backend/.env` has the keys `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME`, and `SECRET_KEY`. Its `DB_HOST` was classified internally as **Supabase**; the hostname and all credential values are omitted. This is a legacy configuration reference, not proof of the active target.

No FastAPI process, `python`/`pythonw`/`uvicorn` process, or listener on the Vite proxy's configured TCP port 8000 was visible in this inspection. No environment block was read from another process. Windows service enumeration through CIM was unavailable to the inspection client, so an independently hosted service cannot be ruled out. The current inspector shell contained none of the checked database selector variable names; that is not evidence about an application process started elsewhere.

## 1. Settings loading and precedence

`backend/app/core/config.py` defines a Pydantic `BaseSettings` model with `env_file` set to `backend/.env`. The local backend environment has `pydantic-settings` 2.16.3 and `python-dotenv` 1.2.4 installed. Pydantic Settings therefore loads the configured dotenv file for declared settings. Process environment variables take precedence over dotenv-file values. The model declares `SECRET_KEY` and `DATABASE_CONTEXT_SIGNING_KEY`; `ALGORITHM` and `ACCESS_TOKEN_EXPIRE_MINUTES` have defaults. The current `.env` key-name scan found `SECRET_KEY`, but did not find `DATABASE_CONTEXT_SIGNING_KEY`; the latter could be supplied to the actual application process from its environment.

`database.py` does not use `Settings` to get DB host/user/password. `_engine_settings()` explicitly reads `os.environ` for a named identity and fails if required values are missing. Consequently, having `DB_HOST` or another generic `DB_*` key in `backend/.env` does not populate the active engines. A generic `DATABASE_URL` is not an active engine fallback. The test safety module also rejects alternate URL variables during test configuration.

The application code constructs SQLAlchemy URLs in memory with `URL.create()` and the `postgresql+psycopg` driver. It does not print or persist the assembled URL.

## 2. Database variable presence and source

“Inspector process” below means only the PowerShell process used for this read-only audit. It is not the backend runtime. Presence means the variable name/key exists; no credential value is shown.

| Configuration group | Variable name(s) | Present/absent | Source / provider classification |
|---|---|---|---|
| Legacy database settings | `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME` | Present as key names in `backend/.env`; absent from the inspector process | Dotenv file only. `DB_HOST` is classified **Supabase**. Current SQLAlchemy engine code does not consume these names. |
| Gym/runtime engine | `APP_DB_HOST`, `APP_DB_PORT`, `APP_DB_NAME`, `APP_DB_USER`, `APP_DB_PASSWORD` | Absent from `backend/.env`, `frontend/.env`, and the inspector process | Required from the backend process environment at launch. Provider **unknown**. |
| Platform engine | `PLATFORM_DB_HOST`, `PLATFORM_DB_PORT`, `PLATFORM_DB_NAME`, `PLATFORM_DB_USER`, `PLATFORM_DB_PASSWORD` | Absent from inspected dotenv files and the inspector process | Required from the backend process environment at launch. Provider **unknown**. |
| Migration engine | `MIGRATION_DB_HOST`, `MIGRATION_DB_PORT`, `MIGRATION_DB_NAME`, `MIGRATION_DB_USER`, `MIGRATION_DB_PASSWORD` | Absent from inspected dotenv files and the inspector process | Required from the Alembic/migration process environment. Provider **unknown**. |
| Test database safety | `TEST_DB_HOST`, `TEST_DB_PORT`, `TEST_DB_NAME`, `TEST_DB_CONTAINER_ID`, `TEST_RUNTIME_DB_USER`, `TEST_RUNTIME_DB_PASSWORD`, `TEST_PLATFORM_DB_USER`, `TEST_PLATFORM_DB_PASSWORD`, `TEST_MIGRATION_DB_USER`, `TEST_MIGRATION_DB_PASSWORD`, `TEST_DATABASE_CONTEXT_SIGNING_KEY` | Absent from the inspector process; not present as database configuration in the inspected `.env` files | Required only in test mode by `backend/app/db/safety.py`; source requires an exact local test target. No live test target was checked. |
| Application signing settings | `SECRET_KEY` | Present as a key name in `backend/.env` | Pydantic Settings dotenv source. Value not inspected or reported. |
| Application signing settings | `DATABASE_CONTEXT_SIGNING_KEY` | Absent as a key name in `backend/.env` and absent from the inspector process | Required by Pydantic Settings; source for an actual backend process is unknown. Value not inspected or reported. |

The DB user variables are constrained in source to the dedicated roles `gymos_runtime`, `gymos_platform_runtime`, and `gymos_migrator`. Those role names are application requirements, not evidence that the roles exist in any current database.

## 3. Runtime, platform and migration identity separation

The source defines separate SQLAlchemy engine factories:

- `get_runtime_engine()` reads `APP_DB_*` and requires the runtime role.
- `get_platform_engine()` reads `PLATFORM_DB_*` and requires the platform runtime role.
- `get_migration_engine()` reads `MIGRATION_DB_*` and requires the pinned migration login.

Each group requires host, port, database name, username, and password. There is no fallback between these groups. FastAPI routes receive runtime or platform sessions; the migration engine is a separate module used by Alembic and guarded test setup.

## 4. Launchers and configuration files

The inspected repository has:

- `backend/.env`, with legacy generic `DB_*` key names and `SECRET_KEY`.
- `frontend/.env` and `frontend/.env.example`, each with `VITE_API_BASE_URL` as the relevant frontend key. The configured endpoint is relative/same-origin; Vite's development proxy targets `http://localhost:8000`.
- No `backend/.env.example`.
- No root/backend/frontend Dockerfile or Docker Compose file at the checked standard paths.
- No `.vscode/launch.json`, `.vscode/tasks.json`, or `.idea/runConfigurations` at the checked paths.
- No backend shell/batch launcher in `backend/scripts`; that directory contains the local preflight SQL and Markdown instructions.
- No deployment configuration found in the previously inspected repository files. Historical Docker/local database reports exist but do not provide current process environment evidence.

The frontend and backend use different environment configuration: `VITE_API_BASE_URL` selects the browser API base; backend `APP_DB_*`, `PLATFORM_DB_*`, and `MIGRATION_DB_*` select PostgreSQL connections. A same-origin frontend API base does not reveal the backend's database target.

## 5. Running backend process and environment inheritance

Safe process checks found:

- No visible `python`, `pythonw`, or `uvicorn` process.
- No visible listener on TCP port 8000.
- No executable path for a process under the GymOS project directory.
- CIM service enumeration was unavailable, so the inspection could not determine whether an application service exists under another name or identity.

Because no backend process was identified, its parent process and inherited environment could not be determined. No process command line, memory, or environment block was inspected. The current shell had none of the checked `APP_DB_*`, `PLATFORM_DB_*`, `MIGRATION_DB_*`, `TEST_DB_*`, generic `DB_*`, or database-URL variable names. That shell is not necessarily the one used to launch a backend elsewhere.

At runtime, the database selectors must reach Python through the environment of whichever parent starts the backend (for example, a terminal, IDE, Windows service, container, or deployment platform). No repository launcher was found that sets the three database groups. The actual launcher and inherited variables remain unknown.

## 6. Exact missing information needed to establish the active target safely

1. Identify the actual backend launcher/host and whether a backend process is running outside the inspected user session.
2. From that launcher's effective configuration, provide only the presence of the five `APP_DB_*` and five `PLATFORM_DB_*` names, plus a sanitized classification of each host as local, Supabase, other managed PostgreSQL, or unknown. Do not provide usernames, passwords, or connection strings.
3. Identify the Alembic runner's five `MIGRATION_DB_*` names and sanitized host classification separately; do not assume it shares the runtime target.
4. Confirm the intended environment (local development, Supabase development, or production). The legacy `.env` Supabase reference and historical local Docker documents conflict as clues but neither establishes the active target.
5. If live identity verification is later needed, obtain separate approval for a read-only connection check after the target is identified. This audit did not verify a live connection.

## Actions not performed

No file was modified other than this requested report. No database connection, SQL, Docker operation, migration, Alembic command, pytest, application startup, deployment, or process-memory/environment-block inspection occurred. No secret values, connection strings, tokens, or private keys were printed.
