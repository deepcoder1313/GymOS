# GymOS Security Remediation Report

**Date:** 2026-12-10
**Scope:** Database identity boundaries, signed RLS context, platform login, staff-role enforcement, and migration identity.
**Verdict:** **BLOCKED — not ready for local database testing.**

## Summary

The application and migration code now treats custom PostgreSQL settings as untrusted input. Gym, platform, and registration claims are HMAC signed by the FastAPI process and bound to the current PostgreSQL backend PID and transaction ID. C3 policies read verified claims through narrowly granted `SECURITY DEFINER` functions. A holder of only the `gymos_runtime` or `gymos_platform_runtime` database credential can set arbitrary custom GUCs, but cannot create a valid signature or replay a captured signature into another backend or transaction.

Platform login uses a signed, one-account lookup function. Neither `gymos_app` nor `gymos_platform_admin` receives direct `SELECT` on `users.hashed_password`. Runtime staff writes are constrained by restrictive RLS policies that permit only Manager and Receptionist roles and prevent editing existing Owner rows. The migration path accepts only the explicitly named `gymos_migrator` identity and validates its catalog attributes before DDL.

No database behavior has been verified in this task. The required Gym A/Gym B and privilege integration tests were added or strengthened but were not run. C3 also creates an isolated `NOLOGIN` `BYPASSRLS` function-owner role; that deliberate trust boundary and the signing-key custody model still need an explicit security decision and local PostgreSQL review.

## Findings addressed

### 1. Tenant and platform context trust

PostgreSQL allows a database role to set arbitrary custom GUCs, including values set with `set_config`. GUCs alone therefore do not authenticate a tenant or platform user. C3 now verifies HMAC signatures for tenant and platform claims. Each signature includes the claim values, a random nonce, `pg_backend_pid()`, and the current transaction ID. Registration claims are also signed; this closes the same trust gap for the platform registration path, which previously used caller-settable registration GUCs directly.

RLS policies use `gymos_private.tenant_claim`, `platform_claim`, or `registration_claim`. The functions return `NULL` on invalid, absent, stale, or cross-transaction context, causing policies to fail closed. The FastAPI runtime logins cannot read the signing key or execute the platform-only claim functions. The signing key is configured outside the database and is inserted into a private key table by C3 using a bound value.

**Threat boundary:** a holder of only a runtime database credential cannot mint signatures. A compromise of the FastAPI process, its signing-key configuration, or the pinned migration administrator can mint or replace claims and remains outside this mitigation. Caller-settable GUC values provide no defense against such process/key compromise.

### 2. Platform password-hash access

`gymos_platform_admin` has no direct SELECT privilege on `users.hashed_password`. Login invokes `gymos_private.lookup_login_account` with a signed email, nonce, backend PID, transaction ID, and HMAC. The function returns at most one matching account and its hash to the platform FastAPI process for password verification. Direct application-role hash reads are rejected by C3 privilege assertions. Registration retains the INSERT privilege needed to store a newly hashed password.

### 3. Staff role restriction at the database layer

C3's restrictive `gym_users_app_insert_role_guard` and `gym_users_app_update_role_guard` policies require a signed Owner actor context and limit target staff roles to Manager and Receptionist. The update guard excludes existing Owner rows. Because the policies are restrictive, another permissive policy cannot widen these checks. The FastAPI staff workflows remain responsible for authorization and tenant scoping; the database checks prevent Manager or Receptionist direct SQL from changing staff memberships and prevent Owner promotion through the runtime role.

### 4. Migration administrator identity

The migration engine reads only the explicit `MIGRATION_DB_*` settings and requires the username `gymos_migrator`. Alembic online migration setup and C3 preflight verify the connected user and role attributes, including the required administrative attributes and absence of unexpected role memberships. Offline migration is refused. The FastAPI runtime and platform session factories do not expose the migration engine, and route imports are covered by a static test.

The approved migration login is intentionally highly privileged (including superuser/BYPASSRLS capability) because C3 creates and reconciles roles, grants, ownership, and policies. It is separate from both FastAPI logins and must remain available only to the reviewed migration path.

## Tests added or updated

| Test type | Coverage | Execution |
|---|---|---|
| Static / in-memory | Exact migration identity validation; app/platform engine boundary; route import boundary; signed tenant, platform, registration, and login claims bind their values and transaction identity; C3 source invariants | Not run (pytest was prohibited) |
| PostgreSQL integration | Runtime cannot SELECT password hashes; platform login lookup returns only the signed account; forged platform and registration GUCs fail closed; runtime login is rejected as migration identity | Not run |
| PostgreSQL tenant isolation | Gym A and Gym B cross-tenant SELECT, INSERT, UPDATE, and DELETE in both directions; unsigned/tampered tenant GUCs; attempted Owner promotion; Manager/Receptionist direct staff updates | Not run |

Mocked/static checks are not evidence that PostgreSQL RLS, grants, `SECURITY DEFINER`, or role semantics work as intended.

## Remaining risks and blockers

1. **No PostgreSQL integration run:** RLS behavior, policy parsing, role membership, grants, `SECURITY DEFINER` execution, and registration/login workflows remain unverified. Do not use production or Supabase for this verification.
2. **Privileged function owner:** C3 creates `gymos_security_definer` as `NOLOGIN` with `BYPASSRLS`, no memberships, and narrow reads of `users`, `gyms`, and `gym_users`. It owns the private signing-key table and helper functions. This is isolated from FastAPI logins, but is a security-sensitive exception that must be reviewed and accepted before testing.
3. **Key custody:** The same configured signing key must be provisioned to FastAPI and passed to C3 through the explicit configuration channel. A mismatch causes all signed RLS contexts to fail closed; exposure of the application key permits arbitrary claims.
4. **Pinned migration login:** `gymos_migrator` requires elevated PostgreSQL privileges. Its availability and exact local catalog state have not been checked. Do not substitute another superuser or use a remote database.
5. **Migration state unknown:** C3 was edited in place. No database revision was inspected. If C3 has already been applied to a database, Alembic will not rerun this edited revision; a separately reviewed successor migration would be required.
6. **Forward-only rollback:** C3 downgrade refuses to run because prior policies, grants, role attributes, and memberships cannot be reconstructed. Recovery requires a reviewed restore/forward-fix plan.

## Static verification and prohibited operations

- Python AST syntax parsing: **passed for 23 Python files**. The command used the project interpreter with site initialization disabled and parsed source only.
- `git diff --check`: **passed**. Git emitted only existing LF/CRLF working-copy notices.
- Pytest, SQL, database connections, Alembic, migrations, production/Supabase access, deployment, commit, and push: **not performed**.

## Files changed in this remediation

- `backend/app/db/context_signing.py`
- `backend/app/db/database.py`
- `backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py`
- `backend/tests/test_database_identity_boundaries.py`
- `backend/tests/test_database_security_integration.py`
- `backend/tests/test_migration_compatibility.py`
- `SECURITY_REMEDIATION_REPORT.md`

The review ZIP includes these changes plus the relevant current database, authentication, migration, and tenant-isolation source files for context. Synthetic test credential values are redacted in the archive copies only; the working source files are unchanged by that archive-only redaction.

## Next step

Keep the project blocked pending review of the `gymos_security_definer` exception and signing-key custody, then authorize a controlled, disposable PostgreSQL review. Verify that the target is the approved local test database before applying C3 or running any database-backed test. Do not treat these source changes or static checks as production readiness.
