# GymOS Phase 2.3.3 — Repository-Wide Platform Authentication Caller Audit

## Executive verdict: PASS

The current production source contains one account-lookup call site: the `/auth/login` route in `backend/app/api/routes/auth.py`. It uses the platform session, canonicalizes the submitted identity, binds it, verifies it against the active transaction, then signs and passes that same canonical identity to `gymos_private.lookup_login_account`. No other executable production caller or wrapper was found in the inspected repository source.

This verdict is limited to source-level caller coverage. It does **not** verify PostgreSQL grants, function behavior, RLS, transaction behavior against a live database, or tenant isolation. No tests were executed.

## Scope and method

- Searched repository text for all five requested identifiers with hidden and ignored files included, excluding `.git`, Python/Node dependency trees, generated caches/build output, environment files, lockfiles, and binary/media files.
- Separately searched all seven repository ZIP archives, including their readable members, for those identifiers. Four contained duplicate source, diff, or report references; no archive exposed a separate current application call path.
- Parsed 71 repository Python files with `ast.parse` and inspected imports, aliases, function calls, and string literals without importing or executing application code. There were no AST parse errors.
- Followed the route imports into the platform session factory, context setters, transaction-binding hook, and signing helpers. Reviewed the direct integration-test SQL and migration/preflight references.
- Environment files and their values were not inspected. `.git` history, running processes, database state, Docker state, and external services were not inspected.

## Caller and reference inventory

| Classification | File and lines | Function/reference | Analysis |
|---|---|---|---|
| `PRODUCTION_CALLER` | `backend/app/api/routes/auth.py:91–122` | `login()` | Only production lookup SQL call. Full ordering is assessed below. |
| Binding implementation | `backend/app/db/database.py:105–109, 208–214, 240–248, 448–490, 506–512` | `get_platform_engine()`, session factories, transaction hooks, setter and guard | Not an account-lookup caller. Platform engine requires `PLATFORM_DB_USER == gymos_platform_runtime`; the transaction hook binds the auth digest and the outer transaction-end hook releases the binding. |
| Signing implementation | `backend/app/db/context_signing.py:26–43, 72–82` | canonicalizer, keyed digest, HMAC signer | Not a lookup caller. The digest and HMAC signer use the same trim/lowercase canonicalization. |
| `TEST_CALLER` | `backend/tests/test_database_security_integration.py:20–90` | `test_platform_login_can_only_lookup_one_signed_account()` | Directly calls the database function twice: once with invalid nonce/signature and once with a valid signature. Before either invocation it sets the platform auth context and calls the lookup identity guard. The same `lookup_email` is used for binding, guard, signing, and SQL parameters; PID and transaction ID returned by the setter are reused. Database-backed test; not executed. |
| `TEST_CALLER` | `backend/tests/test_database_identity_boundaries.py:747–830, 961–1000` | In-memory binding tests and `test_tenant_context_signature_binds_every_claim_and_domain()` | Exercises same-identity reuse, changed-identity rejection, invalid identity handling, post-transaction rebinding, and canonical HMAC behavior through fake sessions. These tests were inspected but not executed in this audit. |
| `TEST_CALLER` (static reference only) | `backend/tests/test_migration_compatibility.py:163–180` | C3 migration source assertions | Checks that the migration defines and grants the function. It does not invoke it. |
| `MIGRATION_CALLER` (definition/grants only) | `backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py:387–462, 469–488, 1717–1722, 1934–1939` | Function DDL, ownership/ACL setup, and catalog assertions | Defines the `SECURITY DEFINER` function, removes PUBLIC execution, grants execution to `gymos_platform_admin`, and checks expected privileges. These migration statements are not runtime lookup calls. |
| `DEVELOPMENT_OR_SCRIPT_CALLER` (catalog inspection only) | `backend/scripts/local_security_preflight.sql:788–810, 869–870, 939–940, 1002–1003, 1027–1028, 1129–1130` | Read-only expected-function and privilege checks | References the function name in catalog/ACL inspection expressions; no function invocation was found. The SQL was not executed. |
| Documentation, not a caller | `PHASE_2_3_1_AUTH_CONTEXT_AUDIT.md:44–45` | Historical description of the pre-2.3.2 flaw | Correctly describes the earlier implementation but is now stale if read as current state. It is retained as historical audit documentation. |
| Documentation, not a caller | `PHASE_2_2_IDENTITY_HARDENING_REPORT.md:27`; `PHASE_2_3_2_PLATFORM_AUTH_BINDING_REPORT.md:20–22`; `SECURITY_REMEDIATION_REPORT.md:27` | Architecture/security summaries | Descriptive text only; no executable path. |
| `UNUSED_OR_DEAD_CODE` (archived copies only) | Four ZIP files under `review_packages/` | Historical source/diff/report members | Duplicate snapshots and review artifacts, not imported or executed by the current application. The remaining three ZIP archives had no matches. No unique current caller was found in the archives. |

No other production route, service, script, background task, wrapper, alias, or dynamically constructed lookup reference was found. The AST pass covered 71 repository Python files; the repository text search also covered SQL, scripts, frontend source, tests, and documentation outside the exclusions above.

## Production caller security matrix

| Requirement | Result | Evidence |
|---|---|---|
| Approved platform session | **PASS** | `auth.login` has `db: Session = Depends(get_platform_db)` at `auth.py:91–94`. `get_platform_db()` uses `PlatformSessionLocal()`, which uses `get_platform_engine()`; that engine rejects any username other than the dedicated `gymos_platform_runtime` at `database.py:105–109`. |
| Canonicalizes login identity | **PASS** | `auth.py:95` calls `canonicalize_auth_lookup_identity(form_data.username)`. |
| Binds that identity before lookup | **PASS** | `auth.py:96` calls `set_platform_auth_context(db, email)` before any account lookup SQL. The setter computes/stages a keyed digest before `db.connection()` at `database.py:448–468`. |
| Verifies bound identity before lookup | **PASS** | `auth.py:97` calls `assert_platform_auth_lookup_identity(db, email)` before signing and `db.execute()`. The guard checks both session metadata and the active transaction marker at `database.py:471–489`. |
| Signs the exact same identity | **PASS** | `auth.py:98–102` passes the same `email` value to `sign_auth_lookup()`. The signer canonicalizes it again at `context_signing.py:72–82`. |
| Sends the same identity to the lookup | **PASS** | `auth.py:103–119` passes the same `email`, nonce, PID, transaction ID, and signature to the SQL call. |
| Uses PID and transaction ID from binding | **PASS** | Both returned values from `set_platform_auth_context()` are passed to `sign_auth_lookup()` and the SQL parameter mapping. |
| No lookup SQL before identity guard | **PASS** | In `login()`, the guard call at line 97 precedes the only lookup `db.execute()` at line 103. |
| Prevents identity switch in active transaction | **PASS (source-level)** | `_transaction_context()` includes the auth digest at `database.py:142–153`; `_assert_context_not_bound()` rejects a different bound tuple before session changes; the setter checks this before mutation at lines 448–465. The after-begin marker is released only after the outer transaction ends at lines 240–248. Runtime SQLAlchemy behavior was not tested. |
| No alternate production bypass | **PASS (repository inventory)** | Text search plus AST/call-relationship review found no second production function or SQL caller. The direct function references outside production are test, migration, preflight, and documentation references described above. |

## Database function versus application binding

The C3 migration defines `gymos_private.lookup_login_account` at lines 387–462 as `SECURITY DEFINER`. Its body canonicalizes the input with `lower(btrim(p_email))`, checks nonce format and current backend PID/transaction ID, computes and compares the HMAC, and returns at most one matching account. The migration revokes PUBLIC execution and grants the function to `gymos_platform_admin`.

That database-side HMAC validation is separate from the Python immutable transaction binding. The function does **not** inspect `Session.info` or the Python-only lookup digest. The current production `/auth/login` caller enforces that digest before invoking the function. Repository review found no unguarded production invocation, but a future code path with platform database access that directly calls the function and generates a valid signature could bypass the Python guard. The platform role and signing-key boundary therefore remain important; no database-level enforcement of this Python digest is claimed.

## Test coverage matrix

| Coverage requirement | Existing source coverage | Execution status |
|---|---|---|
| Same canonical identity accepted within one transaction | `test_platform_auth_accepts_same_canonical_lookup_identity_in_bound_transaction` | Inspected; not run. |
| Different identity rejected within active transaction | `test_platform_auth_rejects_different_lookup_identity_before_metadata_or_sql` | Inspected; not run. |
| Rejection precedes further SQL and metadata mutation | Same test snapshots `session.info` and recorded statements | Inspected; not run. |
| Different identity allowed after prior transaction ends | `test_platform_auth_accepts_new_lookup_identity_after_commit_and_binding_release` | Inspected; not run. |
| Missing, blank, and non-string identities rejected | `test_platform_auth_rejects_missing_or_invalid_lookup_identity_without_changes` is parameterized for these values | Inspected; not run. |
| Same canonical identity used for binding, signature, and lookup | Canonical HMAC/digest assertions in `test_tenant_context_signature_binds_every_claim_and_domain`; same-variable flow in `test_platform_login_can_only_lookup_one_signed_account`; production route ordering verified statically | Tests not run. There is no HTTP login regression test asserting the route's entire value flow. |
| Every production caller follows guard | Current source audit finds one and confirms its ordering | **Missing automated caller-inventory regression test.** Existing tests do not discover all production call sites and enforce required guard ordering. |
| Invalid database-function signature rejected | Integration test invokes function with invalid nonce/signature and expects an empty result | Database-backed test inspected only; not run. |

## Findings by severity

### Critical

None found in current production source.

### High

None found in current production caller inventory.

### Medium

1. **No automated test prevents a future unguarded lookup caller.** The current audit proves only the present source state. Add a static architecture test that enumerates production SQL/function references and requires the canonicalize → bind → assert → sign → lookup order for every call site.
2. **The Python digest is not checked by PostgreSQL.** C3 validates the database HMAC but does not bind its lookup function to the Python digest. Current production source guards the only call; direct function use by future trusted code or a compromised backend process remains outside that in-process invariant. A database-level change would need separate design and approval.

### Low

- `PHASE_2_3_1_AUTH_CONTEXT_AUDIT.md:44–45` accurately records the old vulnerability but can confuse a reader who treats it as current. In a separately authorized documentation update, label it explicitly as superseded by Phase 2.3.2. No files were changed in this audit except this report.

## Recommended remediation

1. Add a static regression test that fails if another production module references the function or builds its SQL without the required binding/guard sequence.
2. Keep all account lookups behind the existing authentication route/helper. If database-side enforcement of the digest is desired, design it as a separate migration/security change; do not infer that the current HMAC check validates the Python binding.
3. Mark the Phase 2.3.1 audit statement as historical in a future documentation-only change.
4. Run the database-backed integration test only after separate authorization and confirmation that its test fixtures target the disposable local database.

## Operations not performed

No source code was modified. No database connection, SQL execution, `psql`, Docker operation, pytest run, Alembic command, migration, application startup/API request, credential or signing-key inspection, Supabase/production access, Sony TV Center access, or deployment occurred.
