# GymOS Source Review Fix Report

**Date:** 2026-12-10
**Scope:** C3 role-membership preflight/postflight and PostgreSQL DELETE test expectation.

## 1. Role-membership validation

C3 now watches both catalog directions: `pg_auth_members.roleid` (the granted role) and `pg_auth_members.member` (the grantee). The guard covers `gymos_runtime`, `gymos_platform_runtime`, `gymos_app`, `gymos_platform_admin`, `gymos_security_definer`, and `gymos_migrator`.

Before any security DDL, the migration accepts no memberships or only the approved application pairs with exact options. It rejects any other pair or option and does not revoke memberships to make the catalog pass. The approved pairs are:

- `gymos_runtime` is a member of `gymos_app` with `INHERIT FALSE`, `SET TRUE`, and `ADMIN FALSE`.
- `gymos_platform_runtime` is a member of `gymos_platform_admin` with `INHERIT FALSE`, `SET TRUE`, and `ADMIN FALSE`.

The post-grant check and final postflight require exactly those two memberships with those options. All other memberships involving the six guarded roles fail validation in either direction. The separate migration-login preflight also rejects any membership involving `gymos_migrator` before DDL.

## 2. DELETE integration test

The direct PostgreSQL DELETE assertions now expect a privilege error. The helper verifies SQLSTATE `42501` and the PostgreSQL `permission denied for table members` message, then rolls back the failed transaction. No DELETE grant was added. Cross-gym SELECT, INSERT, and UPDATE checks remain in place.

## 3. Verification

- Python AST parsing: **passed** for the three changed Python files.
- `git diff --check`: **passed**.
- Pytest: **not run**.
- PostgreSQL behavior: **not verified**. No database connection, SQL execution, Alembic command, or migration was performed.

The tests include a static catalog-contract check for both membership directions, all six guarded role names, exact membership options, allowed preflight membership subsets, and preflight ordering. Those tests were not executed. The DELETE assertion is part of the PostgreSQL integration test and also remains unexecuted.

## Files changed for this review

- `backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py`
- `backend/tests/test_tenant_isolation.py`
- `backend/tests/test_migration_compatibility.py`
- `SECURITY_REVIEW_FIX_REPORT.md`

The review ZIP contains the complete current C3 migration, the related source and test files, and a unified diff. Synthetic credentials are redacted in archive copies only. The working source remains unchanged by archive redaction.
