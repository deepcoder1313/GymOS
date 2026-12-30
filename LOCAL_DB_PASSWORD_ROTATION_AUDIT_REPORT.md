# GymOS Local Database Password Rotation Plan — Audit Report

**Audit date:** 2026-12-11
**Overall verdict:** **The five-document workflow is sequenced consistently and suitable for review. Execution remains unauthorized.** Current Docker metadata and PostgreSQL identity are unverified; this report is not evidence that either target is ready.

## Scope and checks

Reviewed the complete `LOCAL_DB_PASSWORD_ROTATION_PLAN.md`, the current database identity/configuration references, test safety references, Alembic environment wiring, and the companion local security preflight command guide. Source inspection was limited to variable names, role identifiers, code paths, and documentation. No `.env` values, process environment values, process arguments, memory, secret stores, passwords, tokens, or connection strings were inspected.

Relevant source files inspected:

- `backend/app/db/database.py`
- `backend/app/db/migration_database.py`
- `backend/app/db/safety.py`
- `backend/app/core/config.py`
- `backend/migrations/env.py`
- `backend/conftest.py`
- `backend/tests/conftest.py`
- `backend/tests/test_database_identity_boundaries.py`
- `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS.md`

The preflight SQL was checked only for its documented `gymos_dev` planned-use reference in this audit; its SQL was not executed. `.env` files were not opened in this audit.

## Findings and corrections

Six earlier documentation findings were corrected, and this follow-up corrected the workflow sequencing contradiction:

| ID | Severity | Finding | Correction |
|---|---|---|---|
| F1 | High | The rotation procedure did not enumerate all Docker identity/data checks needed before connecting. | The plan now requires a fresh local context, full container identity, image/health/command, exact loopback port mapping, current network IP, filtered `PGDATA`, named-volume destination, and non-overlapping mount verification. Historical ID/IP data is explicitly not current proof. |
| F2 | High | The plan did not say what to do if rotation succeeds but a fresh login fails. | It now requires stopping and escalating without an automatic rollback, old/exposed-password retry, or privileged migration identity fallback. |
| F3 | Medium | Authorization boundaries for preflight, rotation, configuration changes, tests/migrations, and deployment were not explicit enough. | A stage table now makes each activity separate and requires separate approval where applicable. Execution remains unauthorized. |
| F4 | Medium | The configuration section could be read as authorizing `.env`, test credential, or external secret-store updates as part of rotation. | Configuration changes are now explicitly separate approval items; the plan authorizes none of them. |
| F5 | Medium | The consumer inventory did not clearly distinguish a documented planned preflight use from an active consumer, and current process identity remained unknown. | The plan identifies the preflight SQL/guide as planned references, records that no common GymOS/Python/Node/psql/PostgreSQL process name was visible in the read-only process listing, and keeps all other process identity **UNKNOWN** because arguments and environment values were not inspected. |
| F6 | Medium | The companion preflight command guide said to “clear” override variables, and its override lists did not match the rotation plan. | Both override failures in `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS.md` now stop, report variable names only, and instruct the operator not to clear or modify variables in that session. Its libpq and Docker override-name lists now match the plan. |
| F7 | High | The documents mixed incompatible orders: parts implied the full catalog preflight must happen before rotation, while other instructions required rotation before authenticated inspection. This could authorize ordinary catalog inspection with the previously exposed credential or blur separate approvals. | All five workflow documents now use the same order: Stage 1 fresh Docker metadata only; Stage 2 separately approved identity-only rotation; Stage 3 separately approved full read-only preflight with the new password only; Stage 4 independent human review; Stage 5 separately approved later work. Stage 2 expressly forbids the full preflight. Documentation review authorizes no operations, and approval does not carry between stages. |

The plan also preserves the exact psql executable requirement: one fully resolved `psql.exe` path is version-checked before connection and reused for both the initial and fresh-password connections, with no generic fallback.

## Architecture consistency verified from source

- The application database factory constructs `APP_DB_*` and `PLATFORM_DB_*` settings from the process environment.
- The migration connection constructs separate `MIGRATION_DB_*` settings and expects `gymos_migrator`.
- The app/platform logins are `gymos_runtime` and `gymos_platform_runtime`; `gymos_dev` is not identified as an application or migration identity in those paths.
- The test safety code uses `TEST_DB_HOST`, `TEST_DB_PORT`, `TEST_DB_NAME`, `TEST_DB_CONTAINER_ID`, and separate `TEST_RUNTIME_DB_*`, `TEST_PLATFORM_DB_*`, and `TEST_MIGRATION_DB_*` credentials. It does not define a general `TEST_DB_PASSWORD` variable.
- A prior key-name-only inspection recorded legacy `DB_*` key names in `backend/.env`. This audit did not re-open that file. Its current `DB_USER` value and whether any local utility consumes those legacy keys remain unknown.

## Remaining risks and unverified assumptions

1. **Current Docker target is unverified.** No Docker command or Docker API was used. Container ID, health, IP, port binding, image, `PGDATA`, volume, and mounts must all be freshly verified before a future connection.
2. **Current role/database state is unverified.** No PostgreSQL connection or SQL was performed; the existence of `gymos_dev`, the password state, and current server identity are unknown.
3. **Consumer identity remains incomplete.** A read-only process-name/path check showed no visible `python`, `pythonw`, `uvicorn`, `gymos`, `node`, `psql`, or `postgres` process in this session. This does not rule out services under other names or processes outside session visibility. Process arguments and environment values were not inspected, so identities of any such consumers remain unknown.
4. **Legacy `.env` use is unknown.** The key names were previously recorded, but the value of `DB_USER`, whether `DB_PASSWORD` matches the exposed password, and whether any utility reads those keys were not established. Do not edit or remove those entries without separate approval and a confirmed dependency.
5. **Test secret reuse is unknown.** Test variable names and role separation were verified from source, but values were not inspected; it is unknown whether any external test environment reuses the exposed password.
6. **Self-service rotation behavior is untested.** No local PostgreSQL behavior, `\password` permission, new-password authentication, or failure recovery was tested.

Any consequential consumer that remains unresolved blocks Stage 2 until a separate operational decision is made. Stage 2 requires its own approval after Stage 1; Stage 3 occurs only after successful Stage 2, uses the new password only, and requires another approval. Every later activity remains separately gated.

## Validation and actions

- Documentation files changed: `LOCAL_DB_PASSWORD_ROTATION_PLAN.md`, `LOCAL_DB_PASSWORD_ROTATION_AUDIT_REPORT.md`, `LOCAL_DB_PASSWORD_ROTATION_AUDIT_SUMMARY.md`, `backend/scripts/LOCAL_SECURITY_PREFLIGHT_COMMANDS.md`, `LOCAL_SECURITY_PREFLIGHT_REPORT.md`, and `LOCAL_DB_WORKFLOW_SEQUENCE_AUDIT.md`.
- Full plan consistency was reviewed against the stated checklist.
- Relevant environment-variable names and role identities were checked against source without reading secret values.
- The relevant process listing used process names, IDs, and paths only; no process arguments or environment values were inspected.
- Documentation changes were reviewed for the requested local target, stage-specific approvals, stop conditions, and no-secret handling.
- `git status --short` reports the six documentation paths above as untracked, so Git has no HEAD diff for those files; their complete current contents were reviewed directly. The worktree also contains unrelated existing source and artifact changes, which were not edited for this audit.
- `git diff --check` exited successfully with no whitespace errors. It emitted line-ending notices for unrelated tracked backend files. Since the six workflow documents are untracked, that command does not inspect them; separate structure, trailing-whitespace, and secret-pattern scans of all six documents were performed.
- No application source, test, migration, `.env`, database, Docker container, Docker volume, or deployment configuration was changed.

No PostgreSQL connection, SQL/psql command, Docker command, migration, pytest run, application startup, credential change, Supabase/production/Sony TV Center access, installation, download, or deployment occurred.

## Readiness conclusion

The documentation now specifies a consistent five-stage workflow. Stage 1 must provide fresh, reviewed Docker metadata before Stage 2 can be considered. Stage 3 follows only a successful Stage 2 and uses the new password. The current Docker target and PostgreSQL identity remain unverified, possible consumers remain unresolved, and no stage is approved. Execution remains unauthorized pending separate explicit approvals for each applicable stage.
