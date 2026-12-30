# GymOS Phase 1 Final Review Report

**Review scope:** source-only review of the Phase 1 migration identity contract and static tests. Phase 2 was not started.

## 1. Git baseline and attribution

At review time, `git status --short` showed many modified and untracked files outside this task. They were left untouched. Of the three Phase 1 paths, Git tracks only `backend/tests/test_migration_compatibility.py`; `backend/app/db/migration_database.py` and `backend/tests/test_database_identity_boundaries.py` are untracked and therefore have no `HEAD` versions to compare.

The tracked compatibility test's `HEAD` version contained a database-backed migration test. The current version is a substantial static-test rewrite. The two untracked files were already present in the earlier Phase 1 workspace snapshot, but their full history and authorship cannot be established from Git. The current tracked diff is cumulative; Git alone cannot attribute every earlier hunk to Phase 1. This review's corrections were limited to the three authorized paths.

## 2. Migration identity implementation

In [`migration_database.py`](backend/app/db/migration_database.py), the code pins the migration username to `gymos_migrator` and schema-owner name to `gymos_schema_owner` (lines 17–18, 224–229). The pre-switch validator requires both `session_user` and `current_user` to be the migrator (165–176); the post-switch contract requires the session login to remain the migrator and `current_user` to be the schema owner (178–189). Both role records must have the specified LOGIN/NOLOGIN state and all listed elevated attributes false (129–162). The module documents that it validates these states but does not itself issue `SET ROLE`.

The membership query maps PostgreSQL catalog semantics correctly: `pg_auth_members.roleid` is selected as the granted role and `member` as the member role (72–82). It scopes both directions to the protected GymOS roles. The expected edge tuple order is `(granted_role, member_role, inherit_option, set_option, admin_option)`. The approved direct edges are schema owner granted to migrator, app group granted to runtime, and platform group granted to platform runtime, each with `INHERIT FALSE`, `SET TRUE`, `ADMIN FALSE` (20–26).

### Corrections made

- The protected role names now generate the SQL bind placeholders, and `_read_identity_catalog()` supplies those names as bind parameters (29–41, 70–84, 191–208). This avoids maintaining a second hard-coded role list in the query.
- `validate_role_memberships()` filters unrelated edges, but detects duplicate relevant catalog rows before set equality (109–127). Duplicate rows can no longer disappear silently during set conversion.
- The in-memory cases now include unrelated independent membership, direct and indirect escalation edges, wrong options, missing expected edges, malformed rows, and duplicate rows (identity tests, 307–362).
- A fake connection test checks both catalog directions and confirms bound names originate from the protected-role tuple (364–390).

These are source changes and test definitions only. None of the tests were run. The validator's correctness against PostgreSQL catalog visibility and actual membership behavior remains unverified.

## 3. Membership semantics and residual validator limits

The exact graph comparison is appropriately scoped to memberships where either endpoint is a protected GymOS role. An unrelated membership with neither endpoint protected is ignored, avoiding a global false positive. Any direct membership touching a protected role is compared against the allowlist. A multi-edge path into or out of a protected role necessarily has an edge touching that role, so the selected catalog edge set is intended to expose alternate paths. This is source-level reasoning, not a live catalog result.

The validator fails closed on missing input, malformed row shape/types, wrong options, missing or unexpected protected edges, and duplicate protected rows. The actual SQL query returns only protected-related edges; the Python filter is an additional boundary for direct calls and unit tests.

This check does **not** establish object ownership or ACLs, actual table/schema grants, RLS or FORCE RLS state, version-table access, Docker/database identity, or migration transaction-local role switching. It also does not prevent a separately authorized database administrator from changing role memberships concurrently; provisioning controls and database-backed revalidation remain necessary.

## 4. Test coverage and removed integration coverage

`test_database_identity_boundaries.py` defines behavior-oriented pure validator tests and fake-connection checks. It also contains broader in-memory/mocked identity checks. Those tests are not PostgreSQL tests, and importing their application dependencies does not make the current repository's ordinary pytest setup safe.

The tracked baseline compatibility test performed a downgrade to `533f7c7167df`, inserted legacy gym/user/gym-user/expense rows, upgraded to head, and checked `gym_owner` normalization to `owner`, migration defaults, and rejection of an invalid role. Its `finally` upgraded to head rather than restoring the exact starting revision, and its inserts were not safely isolated from arbitrary configured database state. The current static rewrite removed that integration coverage. It should remain deferred rather than be pointed at an unknown database. Future replacement should run only after an explicitly authorized disposable PostgreSQL database is positively identified, with a unique isolated schema/database per run, exact starting-revision capture, cleanup or database disposal, and restoration checks. No replacement integration test was run here.

`test_migration_compatibility.py` now includes source/AST contracts for the 14-revision linear chain, identity strings, C3 policy/grant expectations, same-gym constraints, and downgrade refusal (74–342). These are brittle contracts: they can detect selected text/AST changes but cannot prove runtime behavior or PostgreSQL security. The migration graph test checks revision metadata but does not execute Alembic.

The test files themselves note that repository pytest fixtures can verify a database, migrate, and truncate tables. Therefore even source-only tests must not be invoked through the current normal pytest setup until those fixtures are made opt-in and test mode is proven isolated.

## 5. Current versus future target assertions

The identity constants, role attributes, session/current identity checks, and role-membership graph are Phase 1 contracts in `migration_database.py` and its tests.

The C3-oriented expectations in `test_migration_compatibility.py` are future target-state assertions, not proof that C3 currently complies. Source inspection finds current C3 still states that it must run as the `gymos_migrator` superuser (C3 around 1115–1118), creates `gymos_security_definer` (around 1192–1195), grants runtime group memberships itself (1346–1355), includes `alembic_version` in `ALL_PUBLIC_TABLES` (47–51), and enables and forces RLS on `public.alembic_version` (2091–2092). These conflict with the approved least-privilege/metadata design and with several target assertions. The tests were not run, so no pass/fail totals are claimed.

`backend/migrations/env.py` calls only `verify_migration_identity()` before configuring/running migrations (lines 30–45); it does not switch to `gymos_schema_owner` or call the post-switch verifier. This is an explicit Phase 2 blocker, not something changed in Phase 1. Current C3 and the Alembic lifecycle are not compatible with the intended non-superuser role architecture yet.

Some C3 checks are necessarily coarse. For example, assertions that look for expected policy SQL fragments do not prove all existing policies were safely reconciled, and scanning literal grant statements does not prove effective ACL state. Static checks must not be presented as RLS or tenant-isolation verification.

## 6. Remaining blockers

1. Refactor C3 and Alembic in the separately authorized next phase: controlled role switch, pre/post identity validation, approved metadata ownership and no RLS on `alembic_version`, without a superuser migration login.
2. Review object ownership, grants, sequence privileges, RLS policy state, and role memberships against an isolated local PostgreSQL database before treating the migration design as validated.
3. Make test database setup opt-in and fail-closed before any pytest execution; retain the removed legacy migration behavior checks as isolated PostgreSQL integration tests.
4. Verify the security-definer helper/key provisioning flow and migration retry/recovery behavior in an explicitly disposable environment.

## 7. Verdict

**ACCEPTED WITH CORRECTIONS** for the narrow Phase 1 identity-validator source review: the query direction and options are represented correctly, and the identified parameter-drift and duplicate-row issues were corrected. This verdict does **not** mean the migration chain is ready to run. C3 and `env.py` remain blockers; runtime role switching, database grants, RLS, and Gym A/Gym B isolation have not been verified.

## 8. Operation ledger

- Files inspected: the three Phase 1 files; tracked `HEAD` version of `backend/tests/test_migration_compatibility.py`; `backend/migrations/env.py`; current C3 source; and related database/test fixture references needed to assess call paths and safety.
- Files modified: `backend/app/db/migration_database.py`; `backend/tests/test_database_identity_boundaries.py`; `backend/tests/test_migration_compatibility.py`.
- Files created: `GYMOS_PHASE_1_FINAL_REVIEW_REPORT.md`.
- Tests executed: **0**.
- Python syntax or execution checks: **0**.
- `git diff --check -- backend/tests/test_migration_compatibility.py`: passed; Git emitted only its line-ending advisory. Untracked files were not covered by this Git diff check.
- Database connections: **0**.
- SQL executed: **0**.
- Alembic operations: **0**.
- Docker operations: **0**.
- Application starts: **0**.
- Git commits/pushes: **0**.
- Phase 2 started: **No**.
