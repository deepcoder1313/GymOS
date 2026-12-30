# GymOS — Backend Launch Command Discovery

**Scope:** Read-only source and configuration review. No startup command was executed.

## Confirmed source findings

### FastAPI entry point

- File: `backend/app/main.py`
- FastAPI object: `app`
- Python import target when the working directory is `backend`: `app.main:app`
- `main.py` registers the auth, staff, admin, reports, members, plans, memberships, payments, attendance, expenses, notifications, and audit-log routers. It also defines `/` and `/health` routes.

### ASGI server and development port

- Uvicorn is installed in the repository's local `backend/venv` (version 0.55.0); FastAPI is installed there as well.
- No backend dependency manifest (`requirements.txt`, `pyproject.toml`, `setup.py`, lockfile) was found to pin these dependencies.
- No `uvicorn.run()` invocation or backend launcher script was found.
- `frontend/vite.config.ts` proxies `/api` to `http://localhost:8000` in development. This supports port 8000 as the expected local API port, but does not itself launch FastAPI.
- No root/backend README or launch script documents a backend startup command. The existing frontend README is not a backend launch guide. Documentation searches found references to Uvicorn in audit/report material, but no explicit launch command or `app.main:app` instruction.

### Configuration loading

`backend/app/core/config.py` uses Pydantic Settings with `env_file` pointing to `backend/.env`. The installed environment includes `pydantic-settings` and `python-dotenv`. Pydantic Settings reads declared application settings from the process environment and dotenv file; process environment values take precedence.

The declared required application settings are `SECRET_KEY` and `DATABASE_CONTEXT_SIGNING_KEY`. The latter must meet a minimum length enforced in source. Key-name-only inspection of `backend/.env` found `SECRET_KEY` and legacy generic `DB_*` names, but did not find a `DATABASE_CONTEXT_SIGNING_KEY` key. The actual launch process may provide it through its environment; that was not established here.

Database connection settings are loaded separately. `backend/app/db/database.py` reads `APP_DB_*` and `PLATFORM_DB_*` directly from `os.environ`; `backend/app/db/migration_database.py` reads `MIGRATION_DB_*` directly from `os.environ`. These engine factories do not read those settings through Pydantic or automatically load `backend/.env`. The generic `DB_*` keys in that file do not populate the current engines.

The source does not include a launcher that loads environment variables or sets any of the three database selector groups. `python -m uvicorn` inherits variables already present in the launching process; it does not populate GymOS's database selectors by itself.

## Inferred local startup recommendation

The following is the likely local command, inferred from the FastAPI object import path, the installed Uvicorn package, the `backend` package layout, and the frontend's development proxy target. It was **not executed**.

**PowerShell, from the project root:**

```powershell
Set-Location C:\Users\Sandeep\Desktop\GymOS\backend
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**CMD:**

```cmd
cd /d C:\Users\Sandeep\Desktop\GymOS\backend
venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The required working directory is `C:\Users\Sandeep\Desktop\GymOS\backend`, so `app.main:app` resolves from the backend package root. The command assumes the local virtual environment exists and that required application settings are available to the process.

The database engines are created lazily when a route requests a database session. Without the corresponding process variables, a database-backed request will fail when its engine is first constructed. A successful Uvicorn import/start would not prove that the database settings are present or that a database connection works.

## Environment/launcher inventory

| Item | Finding |
|---|---|
| `backend/.env` | Key names include legacy `DB_*` values and `SECRET_KEY`; no values are included here. It does not supply active `APP_DB_*`, `PLATFORM_DB_*`, or `MIGRATION_DB_*` selectors to the engine factories. |
| Backend example file | `backend/.env.example` is absent. |
| Frontend environment | `frontend/.env` and `frontend/.env.example` use `VITE_API_BASE_URL`; this configures browser API routing, not PostgreSQL. |
| Docker/Compose | No Dockerfile or Docker Compose file was found at the checked project/backend/frontend paths. |
| IDE launch configuration | No `.vscode/launch.json`, `.vscode/tasks.json`, or `.idea/runConfigurations` was found at the checked paths. |
| Shell/batch launcher | No backend PowerShell, CMD, batch, or shell startup script was found. `backend/scripts` contains the local security preflight SQL and Markdown instructions. |
| Deployment configuration | No repository deployment launcher providing the database selectors was found in the inspected files. |
| Database selector assignments | Source references are in engine/safety code and tests; no launcher assignment for `APP_DB_*`, `PLATFORM_DB_*`, or `MIGRATION_DB_*` was found. |

## Remaining uncertainties

- This report does not establish whether the application settings are currently available in the user's terminal, IDE, Windows service, or another process.
- No active backend process or listener on TCP port 8000 was visible during the related runtime inspection. A service that the inspection could not enumerate cannot be ruled out.
- No live database connection, migration, or application startup was attempted. The active database provider and successful runtime connectivity remain unknown.
- The recommended command is a source-based inference, not a repository-documented or runtime-verified launch procedure.

**Safety confirmation:** No startup command, database connection, SQL, Docker operation, migration, Alembic command, pytest run, or application process was executed. No secret values, passwords, tokens, or connection strings are included.
