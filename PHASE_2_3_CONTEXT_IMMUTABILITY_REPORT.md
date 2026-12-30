# GymOS Phase 2.3 — Transaction Context Immutability

## Result

Source-level hardening is complete. **This is not a database-testing readiness claim.** No live database or Docker behavior was verified.

## Files changed for this phase

- `backend/app/db/database.py`
- `backend/app/db/safety.py`
- `backend/tests/test_database_identity_boundaries.py`
- `backend/app/core/dependencies.py`
- `backend/app/api/routes/staff.py`
- `backend/create_manager.py`
- `backend/create_receptionist.py`
- `PHASE_2_3_CONTEXT_IMMUTABILITY_REPORT.md`

The extra authentication and staff setup changes were needed so existing flows establish their complete signed context before acquiring the application transaction's connection. Other pre-existing worktree changes were left untouched.

## Context lifecycle findings

Before this change, the `after_begin` hook selected the database role and signed a context, but did not pin that context to the transaction. Context setters could then update `Session.info` and issue another `SET LOCAL ROLE` plus signed-context SQL in the same transaction. The gym authentication dependency relied on that behavior to add the database-verified role after membership lookup. `clear_tenant_context()` removed Python metadata without checking whether a PostgreSQL transaction still had the role and signed context.

## Immutability enforcement

`after_begin` now derives and stores an immutable binding containing the engine identity and every context claim used by the transaction:

- APP: gym ID, user ID, verified role, and creator ID.
- PLATFORM: authentication mode, registration target, or platform user ID.

Every context setter checks the bound engine and compares the proposed binding before changing `Session.info` or sending SQL. Gym A↔Gym B, gym↔platform, role/user changes, creator changes, and platform identity/mode changes fail while the transaction is bound. Rejection occurs before any additional SQL. Exact repeats are no-ops.

Contexts can be staged before the first connection is acquired. The outer `after_transaction_end` event removes only the Python transaction pin; PostgreSQL `SET LOCAL ROLE` and GUC state end with the database transaction. Desired context metadata remains staged for a later transaction, where it is applied afresh. This allows a reused SQLAlchemy `Session` to start a new transaction with a new explicitly set context without treating `Session.info` cleanup as a PostgreSQL reset.

`set_creating_user_context()` now calls `_assert_bound_identity(db, "APP")` first. It may stage the creator claim before connection acquisition; after binding, a changed creator claim is rejected. Staff creation and the two setup scripts now keep that narrow creator claim for the remainder of the transaction instead of trying to clear signed context mid-transaction.

`clear_tenant_context()` now refuses to clear metadata while `Session.in_transaction()` is true or a transaction binding remains. It clears only after transaction completion.

Gym authentication now performs identity and membership verification in a bootstrap transaction, saves the required fields, commits that read-only transaction, and stages the database-derived role for the next transaction. Platform login, platform registration, and platform identity continue to use their existing dedicated context modes.

## Docker metadata verification review

The automated test safety check previously verified a pinned container ID, name, running state, published port binding, and a network address. It now also requires:

- No Docker endpoint override variables are present (reports names only).
- The selected Docker context resolves to one of the reviewed local Windows named-pipe endpoints.
- Image is exactly `postgres:16`, the container is healthy, and the PostgreSQL entrypoint command matches the expected form.
- The PostgreSQL port has exactly the approved loopback binding, with no extra published ports or bindings.
- Exactly one container IP is reported.
- Actual `PGDATA` is read only through a filtered Docker template and is backed by exactly one writable `gymos-dev-pgdata` named volume at the same destination; volume driver and scope must both be `local`.

The inspection templates do not emit container environment values other than the filtered `PGDATA` entry, and emit a Boolean command check rather than raw process arguments. These checks were added to source but were not run against Docker.

## Tests and validation

Added pure in-memory pytest cases covering gym/platform and Gym A/Gym B context switches, role and creator mutation, transaction reuse after outer transaction end, wrong-engine creator context, and cleanup behavior. Added in-memory Docker metadata and endpoint cases for approved metadata and drift in image, health, mount, volume, published ports, and endpoint.

Validation performed:

- Python AST parsing of all seven changed Python source/test files — passed.
- AST-extracted in-memory harness executing the changed context-binding and Docker metadata helper functions — **22 checks passed**.
- Trailing-whitespace scan of all seven Python files and this report — passed.
- `git diff --check` — passed (exit code 0; Git emitted only existing LF-to-CRLF informational notices).

No pytest suite was run. The 22 harness checks are not pytest results and do not verify SQLAlchemy event timing against a live connection.

## Remaining limitations

- The SQLAlchemy event behavior, commit/rollback lifecycle, role application, and signed GUC behavior still require controlled local PostgreSQL verification.
- Gym A/Gym B isolation and RLS behavior remain unverified at the database layer.
- The Docker endpoint, image, health, PGDATA, and volume checks have not been run against the local Docker daemon.
- The bootstrap identity transaction still relies on the existing database policies allowing the initial scoped user and membership reads before the verified role claim is staged. This assumption must be checked in a disposable database.
- Application code with direct access to `Session.info` or raw database connections is outside the setter guard; the implemented contract protects the supported context APIs and refuses to re-sign a changed context through them.

## Safety confirmation

No PostgreSQL connection, SQL or psql command, Docker command/API, pytest, Alembic command, migration, application/service startup, credential or `.env` edit, production/Supabase/Sony TV Center access, deployment, commit, or push occurred.
