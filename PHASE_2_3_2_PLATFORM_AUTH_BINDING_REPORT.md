# GymOS Phase 2.3.2 — Platform Authentication Context Binding

## Scope and outcome

Platform login now binds its lookup identity to the active platform database transaction using a keyed digest. The login route uses one canonical email value for the transaction binding, HMAC lookup signature, and database lookup argument. A different identity cannot replace the binding while that transaction is active.

This is a source-level change with focused in-memory checks. PostgreSQL behavior and Gym A/Gym B isolation were not tested.

## Files changed

- `backend/app/db/context_signing.py`
- `backend/app/db/database.py`
- `backend/app/api/routes/auth.py`
- `backend/tests/test_database_identity_boundaries.py`
- `backend/tests/test_database_security_integration.py`
- `PHASE_2_3_2_PLATFORM_AUTH_BINDING_REPORT.md`

## Binding behavior

`canonicalize_auth_lookup_identity()` trims surrounding whitespace and lowercases the supplied email, rejecting missing, non-string, or blank identities. `auth_lookup_identity_digest()` creates a domain-separated HMAC-SHA256 digest using the existing database context signing key. The raw email is not copied into SQLAlchemy `Session.info` or transaction-binding metadata.

`set_platform_auth_context()` computes and stages the digest before acquiring a connection. The SQLAlchemy `after_begin` hook validates the digest and includes it in `_transaction_context()` as `("PLATFORM", "auth", digest)`. The platform role is set only after the context is validated. The platform authentication endpoint then checks that its lookup email matches both the staged digest and the active transaction binding before signing or executing the account lookup.

The existing `auth-v1` HMAC signature format remains intact: it covers the canonical email's hex encoding, nonce, backend PID, and transaction ID. The login route now supplies the same canonical email to the binding helper, HMAC signer, and database function parameter; the database function's existing normalization and signature verification remain unchanged.

For the same canonical identity, a repeated setter call is accepted in the transaction. A different identity raises before session metadata changes or another SQL statement is sent. Once the outer transaction ends, SQLAlchemy's transaction-end hook releases the binding; a following transaction can stage a different identity. Platform-user and platform-registration contexts keep their distinct existing context modes and role setup.

## Test changes

Focused identity-boundary coverage includes:

- Same canonical lookup identity accepted in a bound transaction.
- Different identity rejected without changing metadata or issuing another SQL statement.
- Missing, blank, and non-string identities rejected before metadata or SQL changes.
- A different identity accepted after commit and transaction-binding release.
- Platform-user and platform-registration context behavior preserved.
- The existing gym-authentication test now records context-staging order and asserts that the bootstrap transaction's `COMMIT` occurs before the verified role is staged.
- The platform-login integration test now passes its lookup identity into the context setter and checks the lookup guard before invoking the database function.

## Validation performed

- AST parsing: **5/5 Python source and test files parsed successfully**.
- Focused AST-extracted in-memory checks using fake sessions/connections: **7/7 passed**. These exercised canonical digest/signature equivalence, invalid/malformed context rejection before SQL, same-identity reuse, changed-identity rejection, context reuse after transaction release, and platform-user/registration contexts.
- Static test-structure review: **6/6 required test functions found**, including the gym bootstrap commit-order assertion.
- Whitespace scan on the five Python files: **passed**.
- High-confidence credential-pattern scan on the five Python files: **0 matches**.
- Final deliverable scan (five Python files plus this report): **no trailing whitespace or high-confidence credential-pattern matches**.
- Canonical identity input check: **4/4 invalid inputs rejected** (`None`, empty, whitespace-only, and non-string).
- `git diff --check`: **passed**. Git emitted line-ending conversion notices for files in the existing dirty worktree; no whitespace errors were reported.

The first in-memory harness invocation stopped because the temporary harness had not supplied a fake SQLAlchemy event object. The harness was corrected to AST-extract undecorated functions and then completed successfully. No application module, pytest fixture, or database connection was used by the in-memory checks.

## Compatibility and remaining concerns

The login endpoint still uses the existing platform session, database lookup function, password verification, and token issuance flow. Registration and platform-user setters are unchanged. Compatibility is established by source inspection and fake-session checks only; no live login, registration, or platform API request was run.

The database lookup function continues to enforce its existing HMAC signature check but does not independently inspect Python's `Session.info` digest. The application login route enforces the new transaction binding before invoking that function. Any future code path that calls the database function directly must preserve the same application-side lookup guard or receive a separately reviewed database-level design.

Real SQLAlchemy event ordering, committed transaction behavior, PostgreSQL function behavior, role grants, and tenant isolation remain unverified. No production-readiness or database-testing-readiness claim is made.

## Operations not performed

No PostgreSQL connection, SQL/psql command, Docker command, pytest run, Alembic command, migration, application startup, production/Supabase access, deployment, credential change, or database operation occurred.
