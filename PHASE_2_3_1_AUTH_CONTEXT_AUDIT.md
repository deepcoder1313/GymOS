# GymOS Phase 2.3.1 — Authentication Context Audit

**Scope:** Read-only source review. No source files were modified. No tests were executed.

## Conclusions

| Review item | Result |
|---|---|
| Gym authentication ordering in `_load_gym_identity()` | **PASS — source order is correct** |
| Platform-user context binding | **PASS — user ID is included** |
| Platform-registration context binding | **PASS — gym and user IDs are included** |
| Platform authentication lookup identity in transaction binding | **FAIL — lookup email is omitted** |
| Existing test coverage for all requested properties | **BLOCKED / INCOMPLETE** |
| Overall authentication-context review | **BLOCKED** pending a platform-login binding decision and regression coverage |

## 1. Gym authentication transaction ordering

The implementation in `backend/app/core/dependencies.py` follows this order:

1. **Initial tenant context staged:** line 63 calls `set_tenant_context(db, gym_id, user_id=user_id)` before any query in this function.
2. **First user SELECT:** lines 65–78 select the user using the token subject and only load the listed non-password fields.
3. **Gym-membership SELECT:** lines 82–85 query `GymUser` for that user and requested gym.
4. **Gym SELECT and active checks:** lines 89–99 load the gym and validate gym and membership active states.
5. **Database-verified role extraction:** line 105 reads `gym_user.role`; the returned user and membership snapshots are built at lines 107–120.
6. **Bootstrap transaction commit:** line 121 calls `db.commit()`.
7. **Verified role staged for the next transaction:** line 125 calls `set_tenant_context(..., user_role=verified_role)` after the commit.

There is no context setter between the initial call at line 63 and the commit at line 121. The setter at line 125 runs after the bootstrap transaction ends. The initial setter stages the context; the first SELECT acquires the connection and binds that bootstrap context through the `after_begin` hook in `backend/app/db/database.py:200–224`.

**Source finding: PASS.** The transaction is not re-signed with the verified role while the bootstrap transaction remains bound.

### Test coverage for ordering

`backend/tests/test_database_identity_boundaries.py:766–804` checks that the APP role precedes the first user SELECT, the Gym SELECT precedes `COMMIT`, and the returned role and final `Session.info` contain `owner`.

This is **partial coverage**. The test does not instrument `set_tenant_context()` to prove the second call occurred after commit, nor does it assert that role extraction and both snapshots precede the commit. The source ordering is clear, but the test does not independently prove every requested ordering edge.

## 2. Platform authentication binding completeness

### Platform login lookup path

- `backend/app/db/database.py:21–31` lists the context keys. There is no platform-login email or lookup-subject key.
- `backend/app/db/database.py:130–174` builds the immutable binding. For platform authentication, lines 159–160 return only `("PLATFORM", "auth")`.
- `backend/app/db/database.py:433–447` shows `set_platform_auth_context()` clearing prior context, setting only `platform_auth=True`, checking that mode binding, then obtaining the backend PID and transaction ID. It has no email parameter and cannot bind a lookup subject.
- `backend/app/api/routes/auth.py:91–112` normalizes the submitted email, calls `set_platform_auth_context()`, signs that email separately, and invokes `lookup_login_account()` with it.
- `backend/app/db/context_signing.py:52–63` signs the normalized email together with nonce, backend PID, and transaction ID.
- `backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py:387–460` verifies the per-call signature and filters the account query using the signed email (`v_email`, lines 410 and 458).

**Finding: FAIL — the lookup identity is not part of the immutable transaction binding.** While the binding remains `("PLATFORM", "auth")`, a different email produces the same binding and therefore passes `_assert_context_not_bound()`. The per-call HMAC prevents changing the SQL function's email argument without a matching signature, but it does not make the transaction binding email-specific: trusted application code holding the signing key can sign another email in the same transaction. The current `/auth/login` implementation makes one lookup call for its submitted email, so this review did not find a current request parameter that changes email midway through that route. The binding nevertheless does not enforce the stated single-identity-per-transaction property.

### Platform registration and platform-user identity

- **Platform registration: PASS in source.** `backend/app/db/database.py:161–170` includes both `registration_gym_id` and `registration_user_id` in the binding. `backend/app/db/context_signing.py:80–92` signs those IDs with backend PID, transaction ID, and nonce. The setter at `database.py:413–430` stages both IDs.
- **Platform user: PASS in source.** `database.py:172–173` includes `platform_user_id` in the binding. `context_signing.py:66–77` signs the user ID with backend PID, transaction ID, and nonce. `set_platform_context()` records the user ID at `database.py:391–410`.

No equivalent subject omission was found for those two platform modes.

## 3. Test review

| Property | Existing source coverage | Result |
|---|---|---|
| Bootstrap commit before verified-role staging | `test_gym_token_sets_app_role_before_any_identity_select`, `test_database_identity_boundaries.py:766–804`, checks some order edges and final state, but does not instrument the second setter | **PARTIAL** |
| Gym A/B, gym/platform, user/role changes rejected for a bound transaction | `test_bound_transaction_rejects_context_switch_before_state_or_sql`, lines 549–603, asserts unchanged `Session.info` and no recorded statements | **PASS for the listed setter cases** |
| Platform authentication lookup identity cannot change after binding | No test couples an active `platform_auth` binding to an attempted email/lookup-subject change | **FAIL — missing** |
| Rejection precedes metadata mutation and SQL | Lines 592–603 assert unchanged metadata and no statements for covered setter changes; creator cases at lines 606–634 do likewise | **PASS for covered cases; platform email is uncovered** |
| Platform registration target cannot change after binding | Signature test at lines 870–889 checks HMAC changes, but no bound-session setter test changes registration gym/user IDs | **PARTIAL** |
| Platform-user identity cannot change after binding | Bound-session parametrization at lines 585–589 tests a platform-user A→B change; signature coverage is at lines 851–868 | **PASS for the covered platform-user setter path** |

The signature test at `test_database_identity_boundaries.py:830–848` proves that changing the email changes the per-call HMAC. It does **not** exercise `_transaction_context()`, a bound `platform_auth=True` session, or a second lookup in the same transaction; it is not proof of transaction-binding immutability.

**No pytest command was run.** The test findings above are based on reading test source, not execution. Any prior AST-extracted in-memory checks are not pytest results and do not close these coverage gaps.

## Recommended resolution before accepting the complete-context claim

Decide whether a platform-auth transaction is intended to permit exactly one account lookup. If so, include a normalized lookup subject in the platform-auth transaction binding before the first connection is acquired, or enforce an equivalent single-use lookup identity. Add tests that bind one email, attempt another within the same transaction, and assert rejection before session metadata or SQL changes. Add a bound-context test for changing platform-registration gym/user targets and strengthen the gym-auth test to record the second setter call relative to commit.

## Safety confirmation

This audit only read source and test files and created this report. No PostgreSQL connection, SQL/psql, Docker operation, pytest, Alembic, migration, application startup, production/Supabase/Sony TV Center access, or deployment occurred. No secrets or credential values were inspected or printed.
