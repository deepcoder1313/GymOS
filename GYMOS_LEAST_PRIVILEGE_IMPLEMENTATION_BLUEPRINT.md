# GymOS — Least-Privilege Migration Architecture Implementation Blueprint

**Status:** Architecture decision and source-level implementation plan
**Scope:** Documentation only; no database or infrastructure operation was performed
**Selected schema strategy:** Preserve PostgreSQL public for the initial release
**Approved metadata ownership:** Option A — the same NOLOGIN gymos_schema_owner owns GymOS application objects and public.alembic_version

## 1. Executive summary

This blueprint records the approved design: preserve public; have gymos_schema_owner own both the GymOS application tables and Alembic metadata; run Alembic as a non-superuser gymos_migrator that assumes the owner role with a controlled SET ROLE; keep bootstrap administration, runtime identities, and the security-definer helper separate.

The checked-in implementation does not yet satisfy this architecture. The migration identity validator and C3 require gymos_migrator itself to be SUPERUSER and BYPASSRLS. Alembic does not currently switch roles. C3 also enables and forces RLS on public.alembic_version without defining a policy, invokes its signed-context installer twice despite unconditional CREATE statements, performs role and broad ACL administration, and passes the signing key through Alembic. These are implementation blockers, not reasons to weaken runtime RLS.

Option A for metadata ownership is approved. It means gymos_schema_owner owns public.alembic_version alongside all GymOS application objects. Runtime roles receive no privileges on that table. RLS remains disabled on the metadata table, so no RLS policy is needed. This choice simplifies migration ownership; it does not reduce the power of a migration process that can assume the schema owner.

**Evidence labels used below**

- **Source verified:** Found in current repository source.
- **PostgreSQL 16 behavior:** Based on PostgreSQL 16 documentation; not verified against a live server.
- **Approved design:** Decision recorded by this document.
- **Unverified:** Requires a disposable PostgreSQL integration run or provider-specific review.

## 2. Verified current architecture

### Source verified

- The chain has 14 sequential revisions, from c6bec6730eb5 through c3d4e5e6f6a8. Revision declarations are in backend/migrations/versions/.
- backend/app/db/database.py builds separate APP and PLATFORM engines from their respective process environment variables and pins the login usernames to gymos_runtime and gymos_platform_runtime. Its transaction hook uses SET LOCAL ROLE gymos_app or gymos_platform_admin and applies signed transaction context.
- backend/app/db/migration_database.py builds a separate migration engine from MIGRATION_DB_*, pins MIGRATION_DB_USER to gymos_migrator, and currently requires that login to be a superuser with BYPASSRLS and no memberships.
- backend/migrations/env.py uses the migration engine online, verifies the current migration identity, rejects offline migrations, and wraps run_migrations() in Alembic's transaction context. It does not currently use SET ROLE gymos_schema_owner.
- backend/alembic.ini contains a placeholder sqlalchemy.url. The inspected online env.py creates its engine through get_migration_engine() instead of reading that URL.
- backend/app/core/config.py requires DATABASE_CONTEXT_SIGNING_KEY. env.py currently passes it through Alembic config attributes, and C3 inserts it into gymos_private.security_keys.
- C3's intended policy design uses signed-context functions, restrictive tenant guards, operation-specific permissive policies, table grants, and same-gym constraints. C3's source enables and forces RLS for tenant/core application tables.
- C3 checks existing default ACLs for certain unwanted grants but does not establish a complete default-privilege policy for future objects.
- backend/tests/conftest.py has autouse fixtures that verify a test target, apply Alembic migrations and truncate test tables. The integration tests include PostgreSQL-backed tenant, identity, authentication, and security coverage. They were inspected, not executed.
- backend/.env and frontend environment files exist by name. Their contents were not inspected. No backend environment example or executable bootstrap workflow was identified in the inspected paths. backend/migrations/README is a generic stub, not a deployment runbook.
- The actual database target, current database revision, role state, schema ownership, grants, extension state, and live RLS behavior are UNKNOWN from this source-only review.

Relevant source: backend/app/db/database.py, backend/app/db/migration_database.py, backend/app/core/config.py, backend/migrations/env.py, backend/alembic.ini, backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py, backend/app/db/context_signing.py, backend/tests/conftest.py.

## 3. Architectural decision record: Option A metadata ownership

### Decision

Adopt **Option A — single schema owner for GymOS objects and Alembic metadata**:

- gymos_schema_owner is NOLOGIN and owns every GymOS application table and related schema object in public.
- It also owns public.alembic_version.
- public.alembic_version has RLS disabled.
- gymos_runtime, gymos_app, gymos_platform_runtime, and gymos_platform_admin have no privileges on public.alembic_version.
- Alembic runs as session_user = gymos_migrator, switches transaction-locally to current_user = gymos_schema_owner before it creates, reads, or updates the version table or runs revision SQL.

### Rationale

One owner for all objects Alembic manages makes object ownership deterministic. The migration connection already needs the owner role to create/alter application tables and RLS policies. Giving the same migration login access to a separate metadata owner would not provide meaningful isolation if the same connection/process can assume both roles. Alembic also updates version metadata as part of its migration workflow, so separating ownership while allowing the same migrator to assume both owners would add another privileged membership and another failure boundary without separating the migration trust domain.

### Challenge and disadvantages

This is not a security improvement over separate ownership in every respect:

- A compromised gymos_migrator credential or malicious migration can assume gymos_schema_owner, alter application objects and policies, and alter or falsify the Alembic revision row.
- The owner can modify the schema-level controls that enforce tenant isolation. FORCE ROW LEVEL SECURITY does not remove owner DDL authority.
- Owning the version table does not make it tenant data; it simply puts it in the same DDL ownership boundary.

A separate metadata owner could be meaningful only with a genuinely separate privilege/credential boundary—for example, separate services that cannot assume each other's role. If the same migration login can assume both application and metadata owners, it does not protect application data from that migration login. The approved design chooses the simpler single-owner model and mitigates its risk through strict migration review, isolated credentials, release approvals, audit logging, and tested recovery.

## 4. Target role architecture

| Role | Approved attributes and responsibilities |
|---|---|
| Bootstrap administrator | Used only for role/bootstrap and exceptional security provisioning. Not available to FastAPI or routine Alembic jobs. Store credentials in an approved secret-management channel; use controlled, audited, time-bounded access. |
| gymos_schema_owner | NOLOGIN, NOSUPERUSER, NOBYPASSRLS, NOINHERIT; owns all GymOS tables, indexes, constraints, policies, and public.alembic_version. No CREATEDB, CREATEROLE, replication, or membership in the BYPASSRLS helper. |
| gymos_migrator | LOGIN, NOINHERIT, NOSUPERUSER, NOBYPASSRLS, no CREATEDB/CREATEROLE/replication. Its only membership is gymos_schema_owner, with INHERIT FALSE, SET TRUE, ADMIN FALSE. It gets database CONNECT but no direct application-table or schema-owner ownership. |
| gymos_runtime and gymos_app | Preserve separate gym runtime login and NOLOGIN application group. No SUPERUSER/BYPASSRLS, no owner membership, no migration metadata grants. Login may SET only its approved group role. |
| gymos_platform_runtime and gymos_platform_admin | Preserve separate platform runtime login and NOLOGIN group. No SUPERUSER/BYPASSRLS, no owner membership, no migration metadata grants. Login may SET only its approved group role. |
| gymos_security_definer | Separately provisioned NOLOGIN, NOSUPERUSER, BYPASSRLS, NOINHERIT, no memberships. Owns only the narrow helper functions and private key storage. No direct application or migration login uses it. |

PostgreSQL 16 role membership has distinct INHERIT, SET, and ADMIN options. NOINHERIT prevents automatic inheritance but does not prevent explicit role switching when SET TRUE is granted. [PostgreSQL 16 role membership](https://www.postgresql.org/docs/16/role-membership.html).

## 5. Role and privilege matrix

| Identity | Database CONNECT | public schema | Tables/functions | Prohibited |
|---|---|---|---|---|
| Bootstrap administrator | Only where provisioning requires it | Establishes approved baseline; does not remain an app identity | Role, extension, ownership, initial ACL/helper provisioning | FastAPI use; routine migration use |
| gymos_migrator | Yes, to the explicitly approved database | No direct CREATE or object ownership required | No direct table/function grants; receives migration rights only after SET ROLE | SUPERUSER, BYPASSRLS, CREATEDB, CREATEROLE, replication, runtime/helper memberships, direct version-table privilege |
| gymos_schema_owner | NOLOGIN; role is assumed within the migrator session | USAGE and CREATE on public | Owns all GymOS application objects and public.alembic_version; controls DDL, grants and policies for its objects | SUPERUSER, BYPASSRLS, CREATEROLE, CREATEDB, replication, helper membership, unrelated schema/database ownership |
| gymos_runtime / gymos_app | Runtime login CONNECT; no implicit inheritance | Group gets USAGE, no CREATE | Current C3 operational SELECT/INSERT/UPDATE; selected-column user access; audit SELECT/INSERT; approved helper EXECUTE | Any privilege on public.alembic_version, DDL, DELETE/TRUNCATE/REFERENCES/TRIGGER unless separately approved, direct password-hash SELECT |
| gymos_platform_runtime / gymos_platform_admin | Platform login CONNECT; no implicit inheritance | Group gets USAGE, no CREATE | Current C3 platform grants and scoped auth/helper EXECUTE | Any privilege on public.alembic_version, DDL, migration access, BYPASSRLS |
| gymos_security_definer | No LOGIN | USAGE only as needed for referenced schemas | Helper's limited reads and access to the private key table; function owner | Memberships, general SQL login, migration use, PUBLIC function execution |

C3's current intended application grants are relatively narrow: gymos_app gets operational SELECT/INSERT/UPDATE and audit SELECT/INSERT, but no DELETE; user SELECT omits hashed_password. The platform group has gym administration access and selected user columns. Password verification goes through gymos_private.lookup_login_account, not general direct hash-column access. See C3 lines 1519–1547 and 387–501.

The runtime logins need group memberships to be SET-enabled because the application changes role inside each transaction. Their login identities should not receive broad grants directly.

## 6. Bootstrap provisioning design

Bootstrap is a distinct privileged process, not a step that FastAPI or routine Alembic silently invokes.

1. Confirm the target database identity through the approved operational gate; do not infer it from local Docker history or a source file.
2. Validate roles, role attributes, memberships, schema ownership, ACLs, and existing object state. Unexpected state must stop provisioning rather than trigger broad automatic revokes.
3. Establish the gymos_migrator → gymos_schema_owner membership with exactly INHERIT FALSE, SET TRUE, ADMIN FALSE. Grant database CONNECT to required login roles.
4. Preserve public. Grant gymos_schema_owner USAGE and CREATE on it; keep CREATE away from runtime groups and PUBLIC as approved. Do not transfer ownership of the shared public schema solely for convenience.
5. Establish default privileges for objects created by gymos_schema_owner. Keep default runtime grants absent; grant app privileges explicitly. Revoke default PUBLIC function execution for future functions.
6. Pre-provision runtime groups and logins, the NOLOGIN BYPASSRLS helper, and its exact role attributes. PostgreSQL 16 requires superuser authority to create a BYPASSRLS role. [PostgreSQL 16 role attributes](https://www.postgresql.org/docs/16/role-attributes.html).
7. Install/verify pgcrypto. PostgreSQL 16 documents it as trusted; installation can use a non-superuser with database CREATE, but the installer becomes extension owner and extension-function permissions still require deliberate provisioning. Prefer bootstrap ownership so the migration identity cannot drop or replace the extension. [pgcrypto](https://www.postgresql.org/docs/16/pgcrypto.html), [CREATE EXTENSION](https://www.postgresql.org/docs/16/sql-createextension.html).
8. Keep bootstrap credentials out of APP_DB_*, PLATFORM_DB_*, and MIGRATION_DB_*. No runtime fallback to bootstrap is allowed.

Provider support for these role/extension operations is unverified and must be confirmed separately.

## 7. Alembic connection and SET ROLE lifecycle

Required lifecycle:

1. Connect using the exact MIGRATION_DB_* settings. Confirm session_user is exactly gymos_migrator, LOGIN, NOINHERIT, NOSUPERUSER, NOBYPASSRLS, without admin attributes or any membership except the approved schema-owner membership.
2. Begin the transaction that will contain Alembic's migration work.
3. Before context.configure()/run_migrations() can create or access public.alembic_version, issue transaction-local SET LOCAL ROLE gymos_schema_owner.
4. Verify independently that session_user = gymos_migrator and current_user = gymos_schema_owner.
5. Configure Alembic with version_table_schema = public; keep the version table owned by the schema owner and without RLS. Runtime roles receive no grants on it.
6. Run all revisions in the same controlled migration transaction (or explicitly tested Alembic transaction boundaries). At transaction end, SET LOCAL ROLE resets automatically.
7. On any mismatch, stop before migration DDL. Do not switch to a superuser or use the placeholder sqlalchemy.url.

The current backend/migrations/env.py verifies identity before entering context.begin_transaction(), but does not switch roles. The current verify_migration_identity() checks current_user and requires superuser/BYPASSRLS. Future code must verify the login via session_user, then verify the effective owner via current_user. The actual Alembic transaction integration must be tested against a disposable PostgreSQL 16 database before use.

## 8. Revision-by-revision privilege strategy

The full chain remains intact and must not be stamped or skipped.

| Order | Revision | Existing upgrade operation | Target execution |
|---:|---|---|---|
| 1 | c6bec6730eb5 | Create gyms table and unique email index | gymos_schema_owner |
| 2 | 25abe27afa76 | Create users table and unique email index | gymos_schema_owner |
| 3 | 1df81cd4bd5a | Create gym_users table, FKs and indexes | gymos_schema_owner |
| 4 | fb07c687260c | Create members table, FK and index | gymos_schema_owner |
| 5 | b4e3c2282069 | Create membership_plans table, FK and index | gymos_schema_owner |
| 6 | 89eb4e629053 | Create member_memberships table, FKs and indexes | gymos_schema_owner |
| 7 | 994e3661315d | Create payments table, FKs and indexes | gymos_schema_owner |
| 8 | f2943746b0eb | Create attendance table, FKs and indexes | gymos_schema_owner |
| 9 | aec8bda80b37 | Create expenses table, FK and index | gymos_schema_owner |
| 10 | 70efb18856d0 | Create notifications table, FKs and indexes | gymos_schema_owner |
| 11 | 533f7c7167df | Create audit_logs table, FKs and indexes | gymos_schema_owner |
| 12 | a1b2c3d4e5f6 | Add RBAC columns, convert legacy gym_owner values, add role check | gymos_schema_owner |
| 13 | b2c3d4e5f6a7 | Add expense workflow/audit fields, FKs, indexes and check constraint | gymos_schema_owner |
| 14 | c3d4e5e6f6a8 | Same-gym constraints, grants, policy replacement, RLS and helper integration | Refactored routine C3 under gymos_schema_owner; privileged prerequisites outside Alembic |

On a blank database, revisions 1–13 are ordinary object creation/alteration plus the a1 data update. The schema owner creates and owns those objects, so it can add their indexes, FKs, and constraints without SUPERUSER or BYPASSRLS. This is source and privilege analysis, not execution evidence.

## 9. C3 redesign plan

| Current C3 operation | Current authority assumption | Approved boundary and redesign |
|---|---|---|
| Require current_user to be superuser gymos_migrator | Explicit C3/migration validator requirement | Remove; verify session_user login and current_user owner independently. |
| Create/harden app, platform and security-definer roles | CREATEROLE; BYPASSRLS assignment requires superuser | Bootstrap creates/validates roles. C3 verifies exact attributes only. |
| Grant database CONNECT and role memberships | Database/role grant authority | Bootstrap establishes exact grants; C3 validates expected state, never widens it. |
| Sweep/revoke across every non-system schema | Ownership/grant authority over each object; current superuser masks missing ownership | Remove global sweep. Reconcile only GymOS-owned objects in public and explicitly managed helper objects. |
| Revoke public schema CREATE and grant schema USAGE | Public schema owner/grant authority | Bootstrap establishes baseline; C3 verifies. |
| Add same-gym uniqueness/FKs | Table-owner authority | Keep in routine C3; all target tables are schema-owner-owned. |
| Reconcile grants on GymOS tables/columns | Table ownership/grant authority | Keep only for GymOS-owned tables; never grant runtime access to Alembic metadata. |
| Drop/recreate RLS policies and FORCE RLS | Table ownership or superuser | Keep for application tables as schema owner; preserve canonical restrictive guards and signed claims. |
| Enable/force RLS on alembic_version | Table owner, but leaves migration blocked without a policy | Remove. No RLS and no runtime ACLs on Alembic metadata. |
| Install pgcrypto and grant hmac EXECUTE | Trusted extension may install with DB CREATE; extension-function grant requires owner/grant authority | Bootstrap installs/verifies extension and grants helper EXECUTE narrowly. |
| Create gymos_private, security_keys and store key | Schema/database/object ownership plus secret delivery | Controlled post-b2 provisioning; Alembic must not receive the key. |
| Create SECURITY DEFINER functions, alter owners, revoke PUBLIC, grant EXECUTE | Schema/function owner or grant authority; helper BYPASSRLS role provisioned by administrator | Controlled post-b2 provisioning; C3 verifies owners, fixed search_path and exact ACLs. |

### Specific C3 defects to correct in a future implementation

- _install_signed_context_functions() is called at two points, around lines 1326 and 1549. It unconditionally creates gymos_private and security_keys around lines 188–200. Move the single installation to controlled post-b2 provisioning; C3 should validate it.
- C3 forces RLS on public.alembic_version around lines 2091–2092 but creates no version-table policy. Remove both RLS statements and ensure runtime ACLs are absent.
- Current role/member checks explicitly reject a migrator membership. Change to allow exactly the approved schema-owner membership, with exact options and no other memberships.
- Current role checks, helper setup and broad schema sweep must be separated from routine C3.
- C3 is forward-only and refuses downgrade. Preserve that property unless a complete reversible security-state capture is designed.

## 10. Signing-key management design

**Current source:** DATABASE_CONTEXT_SIGNING_KEY is required by backend/app/core/config.py; backend/migrations/env.py passes it to Alembic config; C3 inserts it into gymos_private.security_keys. The helper functions validate signed tenant, platform, registration, and login-lookup context. The key table is intended to be private and helper-owned.

**Approved future boundary:**

- The key is provisioned by the controlled post-b2 security provisioning process, not ordinary Alembic.
- FastAPI receives the matching key via its protected application secret channel.
- Routine gymos_migrator receives no signing key. Remove key propagation from Alembic after C3 is refactored.
- Validate consistency with a signed non-secret challenge through the verifier; never print or compare raw key material.
- Missing or mismatched keys fail closed. Do not generate a new key during a retry.
- Current code does not provide a key-rotation protocol. Design versioned keys and a reviewed overlap/retirement sequence before production rotation. Ensure bound SQL parameters and application/driver logs cannot expose key values.

## 11. Public-schema permission strategy

Preserve public because existing migrations create unqualified tables and C3 explicitly addresses public.

- gymos_schema_owner gets USAGE and CREATE on public; it need not own the shared schema.
- Runtime group roles get USAGE only, no CREATE.
- Runtime login roles use SET ROLE to their own groups; neither has a role path to gymos_schema_owner.
- gymos_schema_owner owns the 11 GymOS application tables plus public.alembic_version.
- Runtime identities receive no direct or inherited ACL privileges on public.alembic_version; it has no RLS.
- Bootstrap revokes public CREATE as appropriate and handles anon/authenticated only when those roles exist. C3 should not sweep unrelated schemas or modify provider-managed service roles without an approved, scoped decision.
- Default ACLs are established for objects created by gymos_schema_owner. They should not grant runtime roles or PUBLIC new access by default.

## 12. Transaction, failure and recovery procedures

- **Interrupted bootstrap:** Use explicit stages and exact-state validation. On retry, inspect role attributes, memberships, public ACLs, default ACLs, extension, and helper ownership. Fail on mismatch; do not silently rewrite state.
- **Bootstrap repeated accidentally:** Provisioning should be idempotent by verification, not blind IF NOT EXISTS. Existing objects must match the reviewed owner, definition and ACL. Do not overwrite an existing signing key automatically.
- **Interrupted migration:** env.py wraps Alembic execution in a transaction and the 14 revisions contain no explicit concurrent-index/autocommit operation. PostgreSQL transactional DDL is expected to roll back ordinary failed migration work; verify exact Alembic transaction behavior in an isolated PostgreSQL 16 run.
- **Retry after failure:** Read the actual Alembic revision and schema state, then use normal Alembic upgrade flow. Never manually stamp a revision to bypass operations.
- **Partial post-b2 helper provisioning:** Provision as a separate controlled transaction where possible. Verify all function signatures, owners, search paths, grants and key version before C3.
- **Incorrect owner/default ACL:** Stop; use an approved bootstrap correction with before/after review. Do not broaden the migrator.
- **Already migrated environment:** Do not rewrite historical revisions that have been applied. Use a reviewed forward-only migration and provisioning plan based on the real revision/catalog state.
- **Future cross-tenant data migration:** gymos_schema_owner has no BYPASSRLS. Use valid signed context per gym or a separately reviewed narrow audited operation; do not grant the migration login BYPASSRLS.

## 13. Security risks and mitigations

| Risk | Mitigation |
|---|---|
| Migration credential compromise can alter both application objects and Alembic metadata | Keep login isolated, require reviewed artifacts/approvals, restrict credential delivery, log sessions, verify migration diff and retain recovery backups. |
| Schema owner can change RLS policies or disable FORCE RLS | Treat owner DDL as security-sensitive; review each migration, alert on role/session use, test policy changes and retain restore capability. |
| Runtime role accidentally gains metadata privilege | Explicitly revoke/never grant metadata ACLs; test effective privileges and membership graph; no RLS on version table. |
| Migration login gains an unexpected SET path | Enforce exactly one owner membership with SET TRUE, INHERIT FALSE, ADMIN FALSE; reject all extra memberships. |
| C3 helper BYPASSRLS role leaks into ordinary use | Provision separately as NOLOGIN/no-membership; keep only narrow function ownership and direct reads. |
| Public schema or default ACL permits unsafe object creation/execution | Bootstrap establishes public CREATE and default function ACLs; runtime groups get no CREATE. |
| Signing key mismatch or disclosure | Split key provisioning from Alembic; secret manager delivery, challenge verification, redacted logs, explicit rotation workflow. |
| C3 modifies unrelated provider ACLs | Remove schema-wide sweep and scope reconciliation to GymOS-owned objects. |

## 14. Required source files for future implementation

No application or migration source was changed in this task. A later implementation would likely update:

- backend/app/db/migration_database.py — validate session login and effective schema owner independently; check exact owner membership options.
- backend/migrations/env.py — perform the controlled transaction-local role switch before version-table creation/update; stop passing the signing key to Alembic.
- backend/migrations/versions/c3d4e5e6f6a8_harden_rls_and_grants.py — remove role/admin/global-sweep work, duplicate helper calls, and Alembic metadata RLS; retain schema-owner DDL and verify helper state.
- A new reviewed bootstrap and post-b2 provisioning tool/runbook.
- backend/app/core/config.py and secret delivery setup — retain application key provision without exposing it to routine migration.
- backend/tests/test_migration_compatibility.py — replace assertions requiring a superuser migrator and RLS on public.alembic_version.
- backend/tests/test_database_identity_boundaries.py, backend/tests/test_tenant_isolation.py, and backend/tests/test_database_security_integration.py — add role-boundary and actual PostgreSQL behavior coverage.
- Models and earlier migrations should continue to target public for this release; avoid unrelated schema changes.

## 15. Ordered implementation phases

1. Freeze the approved Option A metadata ownership and target role attributes.
2. Design/bootstrap the exact roles, memberships, database CONNECT, public-schema ACLs, and default privileges.
3. Design and review the separate post-b2 helper/key provisioning boundary.
4. Refactor migration identity validation to compare session_user and current_user independently.
5. Implement Alembic's transaction-local role switch before metadata creation/update.
6. Refactor C3 to schema-owner-only object operations; remove duplicate helper installation and version-table RLS; narrow ACL changes.
7. Update static migration and identity tests.
8. In an isolated PostgreSQL 16 database, apply the full chain from the root, verify ownership and metadata access, test failure/retry, and exercise Gym A/Gym B RLS.
9. Obtain independent security review before any production migration or deployment.

No historical revision should be skipped or stamped.

## 16. Final consistency audit

| Required consistency check | Blueprint result | Current source status |
|---|---|---|
| No separate migration metadata owner is proposed | **PASS** — single owner is consistently specified | Not implemented |
| gymos_schema_owner owns app tables and public.alembic_version | **PASS** | Not implemented/verified |
| Runtime identities have no metadata privileges | **PASS** | C3 intends no app grant; effective database ACLs unverified |
| alembic_version has no RLS and no policy | **PASS** | **FAIL** — C3 enables and forces RLS without a policy |
| Alembic switches role before version-table use | **PASS as target** | **FAIL** — current env.py has no SET ROLE |
| Login remains session_user = gymos_migrator | **PASS as target** | Current validator checks current_user instead |
| Effective migration identity is current_user = gymos_schema_owner | **PASS as target** | Not implemented |
| Migrator is non-superuser and non-BYPASSRLS | **PASS as target** | **FAIL** — current validator and C3 require both |
| Runtime cannot assume schema owner | **PASS as target** — no membership path | Not catalog-verified |
| C3 is compatible with approved roles after redesign | **Conditional** — only after privileged work is separated | **FAIL as written** |
| All 14 revisions retain a strategy | **PASS** — revisions 1–13 under owner; refactored C3 under owner with bootstrap prerequisites | End-to-end unverified |
| Signing-key provisioning stays separate | **PASS as target** | **FAIL** — currently passed through Alembic |
| Recovery avoids manual stamping | **PASS** | Not integration-tested |

## 17. Unresolved questions and assumptions

- Which exact database provider and PostgreSQL 16 build will be used? Provider permissions for BYPASSRLS helper provisioning and extension ownership are unverified.
- Who owns the database and shared public schema, and what ACLs already exist? Unknown without a separately approved read-only catalog review.
- Has any environment applied any of the 14 revisions? Unknown without checking its Alembic revision and catalog.
- What secret manager, service identity, and rotation procedure will be used for DATABASE_CONTEXT_SIGNING_KEY?
- What reviewed administrative workflow will own bootstrap and post-b2 helper provisioning?
- What monitoring and backup/recovery objectives apply to owner-role migration sessions?
- Can production deployment use a maintenance window or staged rollout to coordinate helper/key provisioning and the C3 refactor?

## 18. Final acceptance checklist

Before the architecture is considered implemented or ready for controlled database testing, verify all of the following in source and then in a disposable PostgreSQL 16 database:

- [ ] Migration login is exactly gymos_migrator, with SUPERUSER/BYPASSRLS/CREATEDB/CREATEROLE/replication all false.
- [ ] Its sole role membership is gymos_schema_owner with INHERIT FALSE, SET TRUE, ADMIN FALSE.
- [ ] session_user remains gymos_migrator; after the switch current_user is gymos_schema_owner.
- [ ] The role switch occurs before Alembic creates or accesses public.alembic_version.
- [ ] gymos_schema_owner owns all GymOS tables and public.alembic_version.
- [ ] Runtime identities cannot assume the owner and have zero privileges on Alembic metadata.
- [ ] public.alembic_version has RLS disabled and no RLS policies.
- [ ] App tables retain intended ENABLE/FORCE RLS and canonical signed-context policies.
- [ ] Security-definer role is NOLOGIN, has no memberships, and is not reachable via SET ROLE from migration/runtime logins.
- [ ] Helper function ownership, fixed search_path, grants, key protection, and signing consistency pass real PostgreSQL tests.
- [ ] Public schema and default privileges prevent runtime object creation and unwanted PUBLIC execution.
- [ ] All 14 revisions apply from the root without stamping or skipping.
- [ ] C3 helper provisioning is single, controlled, validated, and retry-safe.
- [ ] Failure/retry and Gym A/Gym B SELECT/INSERT/UPDATE/DELETE behavior pass database-layer tests.
- [ ] No production-readiness claim is made based on static or mocked tests alone.

## Final safety confirmation

- Blueprint created: YES
- Other repository files modified: NO
- Database contacted: NO
- SQL executed: NO
- Docker operation performed: NO
- Alembic executed: NO
- Tests run: NO
- Application started: NO
- Deployment attempted: NO

