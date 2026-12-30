# GymOS Docker Daemon Diagnostic Report

## Final status

**BLOCKED — MANUAL DOCKER DESKTOP ATTENTION REQUIRED**

The Docker CLI is installed and the active context points to a local Docker Desktop named pipe. The Docker API and WSL commands return access-denied errors from this session. This is a confirmed access failure; it does not prove that Docker Desktop itself is stopped.

## Confirmed findings

### Docker CLI and context

- Docker CLI: `Docker version 29.9.2, build a82e528`
- Executable: `C:\Program Files\Docker\Docker\resources\bin\docker.exe`
- Exactly one `docker.exe` application was resolved.
- Active context: `desktop-linux`
- Context list (name/current): `default/false`, `desktop-linux/true`
- Active endpoint: `npipe:////./pipe/dockerDesktopLinuxEngine` (local Windows named pipe)
- Checked Docker endpoint override variables (`DOCKER_HOST`, `DOCKER_CONTEXT`, `DOCKER_TLS_VERIFY`, `DOCKER_CERT_PATH`): none were set. Their values were not read or printed.

### Docker daemon response

- `docker version` returned client version `29.9.2`, no server version, exit code 1, and `permission denied while trying to connect to the docker API` at the active named pipe.
- `docker info` also returned exit code 1 with the same named-pipe permission-denied response.
- Both requests returned promptly; neither timed out.

### Processes and Windows services

- No Docker Desktop/backend-related processes were visible to this session's `Get-Process` query.
- Windows service state is **UNKNOWN**. `Get-Service` could not open the Service Control Manager, and the read-only CIM service query returned access denied. No service was started, stopped, or changed.

### WSL and named pipes

- `C:\Windows\System32\wsl.exe --status`: access denied, `Wsl/E_ACCESSDENIED`.
- `C:\Windows\System32\wsl.exe --list --verbose`: access denied, `Wsl/E_ACCESSDENIED`.
- The expected pipe paths `docker_engine` and `dockerDesktopLinuxEngine` were visible to `Test-Path`. Pipe-path visibility does not establish permission to use the Docker API; the API request was denied.

## Most likely cause (not fully confirmed)

The current Windows execution/security context appears unable to access the Docker Desktop API named pipe and WSL management interface. This may reflect session or account permissions, a restricted execution environment, or Docker Desktop/WSL state. The available checks cannot distinguish these causes because service status was inaccessible and no Docker Desktop process was visible in this session.

## Recommended manual next step

In the normal interactive Windows session, check Docker Desktop's own status and confirm the signed-in account is permitted to use its engine. Then rerun the read-only `docker version` and `wsl --status` checks. Once both return successfully, repeat the separate Docker metadata verification. Keep PostgreSQL disconnected until that verification passes. The previously exposed local database password must still be rotated before any future authenticated database session.

## Scope and actions not performed

Checks were limited to Docker CLI/context/version/info, process/service visibility, WSL status/list, and named-pipe path availability. No container or volume was inspected. No PostgreSQL connection, `docker exec`, SQL, pytest, Alembic, migration, configuration change, service change, container/volume change, Supabase or production access, source-code change, deployment, commit, or push occurred.
