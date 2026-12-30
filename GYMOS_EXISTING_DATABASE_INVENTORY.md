# GymOS Existing PostgreSQL Environment Inventory

## Executive summary

**Recommendation: INVESTIGATE FURTHER.** There is substantial historical evidence for a local Docker PostgreSQL test environment named `gymos_test`, with a prior target of container `gymos-dev-postgres`, host port `54329`, and volume `gymos-dev-pgdata`. Earlier user-provided, read-only connection output in this conversation also reported `gymos_test`, login `gymos_dev`, and PostgreSQL 16.15. These are historical observations, not proof that the same container, volume, database, roles, or data exist now.

The current Docker CLI is installed, but this session cannot access the Docker daemon. Container and volume listings therefore could not be obtained. No PostgreSQL executables were found on PATH or in the checked standard installation directories. Windows service enumeration failed, so PostgreSQL services remain unknown. No database connection or database-content inspection was performed.

Do not create a replacement database until the local Docker environment can be inspected. Do not treat the historical Supabase reference as the active GymOS database.

## A. Repository and historical configuration evidence

### Local Docker PostgreSQL candidate

The current test-safety source contains explicit expected values in [backend/app/db/safety.py](backend/app/db/safety.py:19):

- Test database name: `gymos_test`
- Expected host endpoint: `127.0.0.1:54329`
- Container name and image: `gymos-dev-postgres`, `postgres:16`
- Named volume: `gymos-dev-pgdata`
- PostgreSQL container port: `5432/tcp`

These are the approved target constants used by the guarded test workflow; they establish intended configuration, not current Docker resources or stored data. The repository's local security-preflight guide also documents this target. Its previous verification report explicitly marks container, image, port, network, database, and volume as unverified because Docker metadata inspection stopped when the daemon was unavailable ([LOCAL_DOCKER_VERIFICATION_REPORT.md](LOCAL_DOCKER_VERIFICATION_REPORT.md:20)).

Earlier user-provided terminal output in this conversation reported a successful read-only identity query returning database `gymos_test`, PostgreSQL login `gymos_dev`, server port `5432`, and PostgreSQL 16.15; a separate engine URL inspection reported `127.0.0.1:54329`. This is useful historical evidence that a local target was reachable at that time. It is not a live check performed for this inventory, and it does not prove that the same container, volume, or data still exists.

### Git history and migrations

- The local Git repository has five reachable commits. A search found `gymos_test` in historical test configuration (`backend/tests/conftest.py`, commit `4087c70`, dated 2026-12-09). That is test-configuration history, not evidence that the database was created or populated.
- No historical Git match was found for the exact container name `gymos-dev-postgres` or host port `54329` in the available commit history. The history is limited to the five reachable commits and may not be complete.
- Fourteen Alembic revision files are present under `backend/migrations/versions`. They describe intended schema evolution only. No migration was run and no applied revision or data state was checked.

## B. Local Docker inventory

| Check | Current result |
|---|---|
| Docker CLI | Found at `C:\Program Files\Docker\Docker\resources\bin\docker.exe`; client version 29.9.2. |
| Docker daemon | Unavailable to this session: `docker version` returned a client version but no server version. |
| Container list | `docker ps -a` failed with permission denied connecting to the local Docker Desktop Linux engine named pipe. No container records were received. |
| Volume list | `docker volume ls` failed with the same permission-denied error. No volume records were received. |
| PostgreSQL image list | Not queried after the daemon access failure. |
| Expected candidate | Historically documented as `gymos-dev-postgres`, `postgres:16`, with `gymos-dev-pgdata`; current existence and mount state are **UNKNOWN**. |

The Docker API endpoint in the error was the local Windows named pipe `npipe:////./pipe/dockerDesktopLinuxEngine`. This was metadata access only; no `docker exec`, container start/stop, image operation, or volume modification occurred.

## C. Local PostgreSQL installation

- `psql.exe`, `postgres.exe`, `pg_ctl.exe`, and `pg_config.exe` were not found on PATH.
- The checked standard roots `C:\Program Files\PostgreSQL`, `C:\Program Files (x86)\PostgreSQL`, and `C:\PostgreSQL` were absent.
- Windows PostgreSQL service enumeration failed in this session. Therefore no service was confirmed, but the result does **not** prove that no PostgreSQL service is installed elsewhere or inaccessible to this session.
- No PostgreSQL process was started and no database connection was attempted.

## D. Supabase references

| Reference | Classification | What it establishes |
|---|---|---|
| `backend/.env` key `DB_HOST` | Legacy configuration reference; its hostname was classified internally as Supabase-class. The hostname and all other values are withheld. | A historical/legacy Supabase database host is configured in that file. The current engine source reads dedicated `APP_DB_*`, `PLATFORM_DB_*`, and `MIGRATION_DB_*` variables instead; it does not consume this generic `DB_HOST` key. It does not establish the active backend target. |
| `supabase/.temp/project-ref`, `supabase/.temp/pooler-url`, `supabase/.temp/linked-project.json`, and other `supabase/.temp` metadata files | Current-looking local Supabase CLI metadata; exact project and freshness **UNKNOWN**. | Local CLI metadata filenames exist. Their contents were not inspected, and no Supabase dashboard or endpoint was accessed. A cached link can be stale and is not evidence that GymOS currently connects to that project. |
| Current backend database engine source | No direct Supabase client or Supabase URL fallback found in the active engine construction paths. | Runtime, platform, and migration targets are selected by their distinct process environment groups. Their effective values are unknown. |

The legacy host classification is also described in [GYMOS_DATABASE_ENVIRONMENT_DISCOVERY.md](GYMOS_DATABASE_ENVIRONMENT_DISCOVERY.md:7). Supabase metadata and historical references do not prove that the corresponding project is available, intended for development, or safe to reuse.

## E. Previously used names and ports

| Name or endpoint | Evidence | Status |
|---|---|---|
| `gymos_test` | Guarded test constants and prior user-provided identity-query output. | Previously used/expected local test database; current existence and contents **UNKNOWN**. |
| `gymos_dev` | Prior user-provided identity-query output; also appears in local workflow documentation as a development/inspection login. | Historically used login; current role existence and suitability **UNKNOWN**. Current guarded tests expect dedicated runtime, platform, and migration logins instead. |
| `127.0.0.1:54329` | Guarded test constants, workflow documents, and prior user-provided engine inspection. | Historical host-published endpoint; currently unverified. |
| Container port `5432` | Guarded test identity check and prior user-provided database query output. | Expected PostgreSQL listener port inside the container; current mapping unverified. |
| `gymos-dev-postgres` / `postgres:16` | Guarded test-safety constants and local workflow documentation. | Expected local test container/image; current existence and status unknown. |
| `gymos-dev-pgdata` | Guarded test-safety constants and workflow documentation. | Expected persistent volume; current existence and contents unknown. |

The checked Git history did not independently establish the Docker name or host port; those appear in current source safety constants and documentation. The local Docker daemon prevented confirming any of these resources now.

## F. Evidence of existing data storage

There is evidence of an intended persistent local PostgreSQL test environment: the safety code pins a container, local published port, database name, and named volume. The prior user-provided query output is evidence that a database matching the name and PostgreSQL version was reachable at that earlier time.

There is **no current evidence** that the named volume exists, is mounted, contains GymOS data, or is attached to the expected container. No database contents, filesystem contents of a Docker volume, or applied migration state were inspected. The migration files alone do not establish that any schema or records were applied.

## G. Potentially reusable environments

1. **Local Docker `gymos_test` candidate — investigate first.** This is the strongest reuse candidate because it is encoded in the current safety guard and was previously reported reachable. Docker daemon access must be restored and its current container, image, port binding, data volume, database identity, and migration state reviewed before considering reuse.
2. **Legacy Supabase-class target — do not assume reusable.** A legacy generic host reference and local Supabase CLI metadata exist, but the active process target is unknown. Project identity, intended use, data ownership, and current availability were not verified.
3. **Installed Windows PostgreSQL — not established.** No client/server binaries were found on PATH or standard installation roots; service enumeration was unavailable. Other install locations or service contexts remain possible.

## H. Unknowns and limitations

- Docker containers, images, and volumes could not be listed because the local Docker API denied access.
- Windows service enumeration failed; PostgreSQL services are unknown.
- Installation directories outside the checked standard roots and binaries outside PATH were not searched exhaustively.
- Supabase `.temp` contents were not read; no project reference or connection URL is reported.
- No environment values, credentials, connection strings, database state, schema, data, or RLS behavior were verified in this task.
- The five-commit Git history may be incomplete and is not a database inventory.
- Historical user-provided connection output predates this inventory and is not current verification.

## I. Recommendation

**INVESTIGATE FURTHER.** Ask for Docker Desktop access to be restored, then perform a separate read-only metadata inventory of the existing container and named volume. If the expected container and volume exist, verify their identity and storage mapping before considering reuse. If Docker remains unavailable, separately establish whether an inaccessible Windows or WSL PostgreSQL service exists before provisioning anything new. Do not connect to Supabase or any database as part of this inventory.

## Actions performed and not performed

Performed: repository/source/documentation searches; safe Git history searches; key-name-only environment-file inspection plus sanitized classification of the legacy DB host; Docker client/version, container-list, and volume-list metadata attempts; PATH, standard installation-root, and Windows PostgreSQL service metadata checks.

Not performed: PostgreSQL connection, psql, SQL, Docker exec, database-content inspection, container or volume modification, Supabase access, migrations, Alembic, pytest, application startup, deployment, commit, or push. No credentials or complete connection strings were printed.
