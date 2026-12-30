# GymOS — Complete Project Status & Architecture Audit

**Audit date:** 13 December 2026
**Assessment:** Source-level review of the current checkout; no database, Docker, Supabase, application, or deployment access was used.

## 1. Executive summary

GymOS is a multi-tenant gym-management application implemented as a React/TypeScript frontend and a FastAPI/SQLAlchemy backend over PostgreSQL. The current source contains wired code paths for account registration/login, member records, plans and memberships, attendance, payments, expenses, staff, notifications, financial summaries, audit logs, and a small Super Admin gym console. The frontend routes and service calls map to backend routes, and backend authorization is present for the operational APIs. These paths were not live-integration tested in this audit.

The repository also contains a substantial PostgreSQL security design: separate FastAPI runtime, platform-runtime, and migration database identities; signed transaction context; role-based permission dependencies; RLS policy reconciliation; and same-gym foreign keys in the latest migration. Those are source-level properties. They do **not** establish that the current database has the expected schema, roles, grants, policies, or migration head. No live Gym A/Gym B test or database identity check was performed in this audit.

**GymOS is not production-ready.** The largest blockers are unverified database state and migration behavior, the high-privilege/forward-only C3 migration, no verified deployment or CI configuration, no end-to-end browser test suite, and incomplete operational controls such as MFA/rate limiting, backups/recovery evidence, monitoring, and automated notification delivery. The backend test fixtures apply migrations and truncate application tables, so pytest must wait for a freshly verified, approved disposable database target.

The current frontend and backend can continue as a modular monolith. There is no concrete reason to split services or replace the current stack for the first 5–10 gyms. The next effort should establish repeatable, isolated database integration evidence and deployment controls before onboarding real gyms.

## 2. Scope and evidence limits

Inspected current source and configuration in `backend/app`, `backend/migrations`, `backend/tests`, the root backend pytest setup, `frontend/src`, frontend package manifests/lockfile, relevant scripts, and repository-level file/config listings. Environment files were not read. No secrets, credential values, or connection URLs are included here.

The checkout already had numerous modified source files and untracked reports, ZIP archives, backup material, and local Supabase metadata before this audit. Those pre-existing items were not modified. Historical reports and historical Docker/database identifiers are not current environment verification. No attempt was made to infer the current database provider or database revision from them. `supabase/.temp` and environment-file values were not inspected.

This is a source review, not a penetration test, live schema diff, browser test, performance test, restore test, or release review. Conclusions about RLS, grants, migration effects, and tenant isolation below describe code intent and migration logic, not effective state in a running PostgreSQL server.

## 3. Technology stack

### Frontend

The lockfile resolves the direct frontend packages to the versions below; `package.json` expresses ranges for most dependencies.

| Area | Technology | Resolved version | Project use |
|---|---|---:|---|
| Framework | React / React DOM | 19.3.1 | Component-based SPA |
| Language | TypeScript | 6.0.3 | Static typing; `build` runs TypeScript project build then Vite |
| Dev/build | Vite | 8.4.0 | Development server, asset bundling, `/api` proxy |
| Routing | React Router DOM | 7.18.7 | Gym and platform route trees, protected layouts |
| Server state | TanStack React Query | 5.108.7 | API query cache, mutations, invalidation |
| Local state | Zustand | 5.1.0 | Auth/session state and UI state |
| HTTP | Axios | 1.22.0 | API requests and bearer-token interceptors |
| Forms/validation | React Hook Form, Zod, resolvers | 7.93.0 / 3.25.76 / 7.0.12 | Form state and client-side schema validation |
| UI/primitives | Radix UI | Alert Dialog 1.2.4, Avatar 1.3.4, Dialog 1.3.4, Dropdown Menu 2.2.4, Label 2.1.20, Popover 1.2.4, Scroll Area 1.4.3, Select 2.4.4, Separator 1.2.3, Slot 1.5.3, Tabs 1.2.4, Tooltip 1.4.4 | Accessible primitives wrapped by custom components |
| Styling | Tailwind CSS / Vite integration | 4.3.5 / 4.3.5 | Utility styling and design tokens |
| Icons/charts | lucide-react / Recharts | 1.89.0 / 3.11.3 | Icons and chart components; no extensive analytics API is present |
| Feedback/animation | Sonner / Motion | 2.0.8 / 15.0.2 | Toasts and selected interaction effects |

`frontend/package.json` provides `dev`, `build`, `lint`, and `preview`; it does not define a test script. No Vitest, Playwright, or Cypress dependency/configuration was found. The `frontend/.env.example` documents `/api` as the development base URL and notes that production cross-origin use requires backend CORS support.

### Backend

The local `backend/venv` inspection showed Python 3.12.7 and these installed versions: FastAPI 0.165.0, Starlette 1.10.0, SQLAlchemy 2.1.9, Alembic 1.20.1, psycopg 3.3.9, Pydantic 2.14.4, pydantic-settings 2.16.3, python-jose 3.5.0, Passlib 1.9.5, bcrypt 5.0.0, Uvicorn 0.55.0, pytest 9.2.0, and HTTPX 0.29.0. These are environment observations, **not** reproducible backend dependency pins: no backend requirements/pyproject/lock manifest was found in the inspected files.

FastAPI provides the HTTP API. SQLAlchemy models and sessions provide ORM access. psycopg connects directly to PostgreSQL. Alembic owns schema history. Pydantic validates API input/output. python-jose signs/verifies HS256 JWTs; Passlib bcrypt hashes passwords. `app/db/context_signing.py` uses HMAC-SHA256 for database context and single-account platform login lookup.

### Database, hosting and CI

The schema and migrations are PostgreSQL-specific (UUID, JSONB, PostgreSQL roles, `pg_auth_members`, custom GUCs, RLS, `SECURITY DEFINER`, and HMAC). The current source does not establish which remote provider the app is configured to use. It has no Supabase client SDK path; it uses direct SQLAlchemy/psycopg PostgreSQL connections. Supabase-specific metadata/history elsewhere in the checkout is not proof of the current target.

No Dockerfile/Compose deployment definition, GitHub Actions/CI pipeline, Procfile, or verified hosting configuration was found in the inspected project files. The backend has no dependency-aware health endpoint: `/health` returns a static status. The frontend Vite proxy points to `http://localhost:8000` in development. Production requires a deliberate API origin/reverse-proxy/CORS arrangement, secure secret configuration, and an actual release/deployment process.

## 4. Current architecture

```mermaid
flowchart LR
  Browser[React SPA\nRouter + Query + Zustand] -->|Axios /api + bearer JWT| API[FastAPI routes]
  API --> Auth[JWT + DB-verified identity\npermission dependencies]
  Auth --> Runtime[APP engine\ngymos_runtime]
  Auth --> Platform[PLATFORM engine\ngymos_platform_runtime]
  Runtime -->|SET LOCAL ROLE gymos_app\nsigned gym context| PG[(PostgreSQL\nRLS + tenant schema)]
  Platform -->|SET LOCAL ROLE gymos_platform_admin\nplatform/auth/registration context| PG
  Alembic[Alembic only] -->|MIGRATION engine\ngymos_migrator| PG
  PG --> Models[11 application tables\nplus alembic_version]
```

The frontend uses route-level workspaces. Operational data flows through `services/gym-api.ts`, Axios, and TanStack Query hooks. Query keys include the current gym ID for tenant data; platform queries use a separate `platform` namespace. Session changes clear the query client.

The backend is a modular monolith. `app/main.py` registers route modules; route handlers use dependency-provided SQLAlchemy sessions, current user/gym identity, and permission dependencies. `dependencies.py` verifies JWT scope, then re-reads active user and membership state from the database. Gym authentication uses a bootstrap transaction, snapshots DB-verified identity, commits, and only then stages the verified role context for the next transaction.

The database layer defines three separate engine identities. `database.py` creates runtime and platform engines only from their explicitly named variables, then applies the matching role and signed transaction context in `after_begin`. `migration_database.py` separately validates the pinned `gymos_migrator`; FastAPI route imports do not expose its factory. `migrations/env.py` disables offline mode and validates the migration login before running online migrations. Automated test mode imposes exact local-target checks in `safety.py`.

## 5. Authentication, authorization and tenant isolation

### Implemented protections in source

- Passwords are hashed and checked with bcrypt/Passlib.
- JWTs are HS256 with a 30-minute access-token lifetime. Scope is explicit (`gym` or `platform`); legacy gym tokens with a gym ID stay gym-scoped, while unscoped legacy tokens do not gain platform access.
- Gym roles are verified from the active `gym_users` record, not trusted from a role claim. The gym must also be active. Super Admin identity is verified from the database and platform API dependencies reject gym-scoped tokens.
- Backend permissions are defined in `backend/app/core/permissions.py`. Frontend abilities mirror that map for presentation only; the backend is authoritative.
- C3 intends to drop existing policies on the listed tables and install a canonical policy set. It enables and forces RLS on tenant and core tables, checks role attributes and memberships, restricts grants, and adds same-gym composite foreign keys for several operational references. The app roles are intended to be `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`, and `NOINHERIT`; the security-definer role is a separate no-login `BYPASSRLS` role.
- Runtime context is signed and bound to database backend PID and transaction ID. The runtime login can set custom GUCs, but arbitrary GUC values alone do not supply a valid signature. Compromise of the application context-signing key or application process is still security-sensitive.
- Platform login uses a signed, canonicalized single-account lookup through a narrowly scoped security-definer function; the function returns a password hash only for the signed lookup operation. Direct platform role grants exclude `hashed_password` from SELECT. The raw lookup email is bound by a keyed digest in in-process transaction metadata.
- Staff APIs reject assigning Owner/Super Admin roles through the gym staff flow. Member status changes use the separate `members:deactivate` permission and audit status changes.
- Expense transitions only allow pending → approved/rejected. Owner approval/rejection is enforced. Managers may read/create/update expenses but cannot approve, reject, delete, or edit an approved expense. Expense mutation audit data is sanitized for common secret fields.

### Permission summary from the current backend map

| Capability | Owner | Manager | Receptionist | Super Admin |
|---|---|---|---|---|
| Gym members, plans, memberships, attendance | Full gym scope | Operational access | Front-desk limited | Not a gym role |
| Staff management | Create/read/update Manager and Receptionist records | No staff permission in current map | None | Platform user management is not exposed |
| Payments | Create/read/update/refund | Read/create/operational update | Read/create | No ordinary gym payment API |
| Expenses | Read/create/update/approve/delete | Read/create/update only | None | No tenant expense support view |
| Financial report / audit logs | Yes | No unrestricted financial report or audit permission | No | Platform event feed is not exposed |
| Cross-gym administration | No | No | No | List/view/suspend/reactivate gyms only |

One product decision remains: the earlier role design described Managers supervising Receptionists, but the backend permission map grants staff management only to Owners. The UI follows the current backend map. Confirm whether Managers should be allowed to manage Receptionists before treating that as a requirement.

### Security and isolation limitations

RLS and policy behavior have not been run against the local or hosted database. Source and integration-test definitions cannot prove effective role ownership, inherited grants, policy state, extension availability, or Gym A/Gym B isolation. C3 deliberately replaces all existing policies on its target tables; that is a material change to any database with custom policies. It is forward-only and refuses downgrade because prior policy/grant/role state is not captured. Its preflight requires the exact `gymos_migrator` login with superuser and BYPASSRLS capability. That prerequisite and the managed database provider's ability to satisfy it must be reviewed before even a disposable migration run.

The strict local test gate is valuable but the current target is not freshly verified by this audit. It checks exact `TEST_DB_*` identity, pinned container metadata, container IP, exact port binding, PostgreSQL identity/version, role names, and separate runtime/platform/migration connections. Test fixtures still intentionally run Alembic and issue `TRUNCATE ... RESTART IDENTITY CASCADE` on the approved test tables. A wrong or stale environment must not be used.

The C3 migration adds composite same-gym constraints for members, plans, memberships, payments, attendance and expense actors. The SQLAlchemy models do not declare all of those composite constraints, so ORM metadata and the migration-installed schema are not perfectly represented by the same source. Notification and audit user references are simple foreign keys to global `users`; application code checks notification recipients and derives audit actors, but those references are not composite same-gym foreign keys in the models/migration set reviewed.

Additional security gaps before real users: no source-level MFA, login rate limiting/lockout, email verification, refresh/revocation endpoint, or password reset flow was found. Public gym registration is exposed. There is no production CORS allowlist implementation in the backend; direct cross-origin deployment needs configuration or same-origin proxying. Browser session tokens are stored in `sessionStorage`, so a future XSS remains relevant. Secrets/rotation, HTTPS, CSP, log retention, alerting, and backup/restore controls were not verified.

## 6. Database and migration audit

### Tables and relationships

The ORM defines 11 application tables, plus Alembic's `alembic_version`:

| Table | Scope / important relationships | Notable schema properties |
|---|---|---|
| `gyms` | Global tenant root | Unique gym email; active flag and profile/contact fields |
| `users` | Global identity | Unique indexed email; password hash, active flag, Super Admin flag |
| `gym_users` | Gym membership / staff link | Unique `(gym_id,user_id)`; role check for owner/manager/receptionist; active and timestamps |
| `members` | Tenant | `gym_id`; contact/profile, active state, join time |
| `membership_plans` | Tenant | `gym_id`; duration, price, active state |
| `member_memberships` | Tenant | `gym_id`, member, plan, dates, price, string status |
| `attendance` | Tenant | `gym_id`, member, check-in/out, string status |
| `payments` | Tenant | `gym_id`, member, optional membership, amount, method, status, reference |
| `expenses` | Tenant | `gym_id`, amount/category/date/status; creator/approver/deleter references; soft-delete metadata |
| `notifications` | Tenant | `gym_id`, optional global user recipient, read flag and content |
| `audit_logs` | Tenant | `gym_id`, optional global user actor, entity/action/description, JSONB changes |

Most tenant FKs are simple single-column FKs in ORM metadata; C3 adds composite same-gym constraints for selected records at migration time. `users.email` and `gyms.email` are globally unique. Most IDs use PostgreSQL UUID; amounts use `Numeric(10,2)`; audit changes use PostgreSQL JSONB. Expenses have an explicit status check; gym-user role is checked. Membership, attendance, and payment status are strings without comparable ORM check constraints. `Member.date_of_birth` is modeled as a timezone-aware `DateTime`, which is semantically awkward for a date-only value. `Gym.created_at` uses naive `datetime.utcnow` while the column is timezone-aware; other model defaults use aware UTC timestamps.

The models use explicit foreign keys but do not define SQLAlchemy relationships/backrefs. Operational APIs generally include explicit `gym_id` filters as well as relying on the intended RLS layer.

### Migration graph

Static source inspection found 14 revisions, one root, one linear head, no duplicate revision ID, and no missing `down_revision`:

```text
c6bec6730eb5 (root: gyms)
  → 25abe27afa76 (users)
  → 1df81cd4bd5a (gym_users)
  → fb07c687260c (members)
  → b4e3c2282069 (membership_plans)
  → 89eb4e629053 (member_memberships)
  → 994e3661315d (payments)
  → f2943746b0eb (attendance)
  → aec8bda80b37 (expenses)
  → 70efb18856d0 (notifications)
  → 533f7c7167df (audit_logs)
  → a1b2c3d4e5f6 (RBAC/staff/Super Admin fields)
  → b2c3d4e5f6a7 (expense workflow and audit changes)
  → c3d4e5e6f6a8 (RLS, grants and same-gym integrity; current source head)
```

The source head is not evidence of the database's current `alembic_version`. No live revision was checked.

- **a1:** Adds `users.is_super_admin`, `gym_users.is_active`, `gym_users.updated_at`, normalizes `gym_owner` values to `owner`, then adds the role check. Its downgrade maps all `owner` rows back to `gym_owner` and drops the new fields; those columns' data is lost on downgrade and the role mapping is a semantic conversion.
- **b2:** Adds expense status, creator/approver/deleter and soft-delete fields, user foreign keys/indexes/status check, and audit JSONB changes. Existing expenses receive default pending/not-deleted values. Downgrade drops those fields and audit change history, so it is data destructive.
- **c3:** Requires pre-provisioned runtime/platform/migrator roles and the exact migration administrator; verifies ownership and role membership; creates or hardens group roles; reconciles policies; revokes broad privileges; installs signed-context functions; forces RLS; adds same-gym constraints; and checks postconditions. It expects the complete 12-table public schema (11 app tables plus Alembic version) and specific PostgreSQL catalog/role capabilities. It is not a general idempotent repair script and its downgrade explicitly refuses. Its effective behavior and PostgreSQL-version/provider compatibility require a disposable-database run and security review.

## 7. Feature implementation audit

“Implemented” below means the code path is present and connected in source; it does not mean live integration was tested.

| Feature | Backend status | Frontend status | Database status | Overall status |
|---|---|---|---|---|
| Authentication/user identity | Register, login, `/auth/me`; gym/platform identity paths separated | Login, public gym registration, session restoration/expiry | Global `users` + `gym_users`; C3 expected to protect with RLS | Implemented core; recovery, verification, MFA and refresh are missing |
| Gym registration/onboarding | Creates gym, owner user and owner link | Registration form and login flow | Tables and relationships present | Partial; no email verification, invite flow or onboarding checklist |
| Owner dashboard | Financial summary endpoint; other data lists | Real API-backed KPIs, check-ins, expiring memberships, recent-activity panel | Existing tenant tables | Partial; no aggregate dashboard endpoint, trends or comprehensive event stream |
| Member management | CRUD/list/detail; soft deactivation; field-level status permission; audit for key changes | Search/filter table, create/edit/detail and histories | Tenant member table and history FKs | Implemented core; lists/history are unpaginated |
| Membership plans | Create/read/update/deactivate | Plans page and forms | Tenant plan table | Implemented core |
| Membership assignment/renewal | Create/read/update/cancel; no dedicated renewal API | Assign/edit/cancel flows | Tenant member-membership table | Partial; renewal is an update/reassignment workflow, no automatic recurring renewal |
| Attendance | Check-in/out, list/detail, duplicate open check-in conflict | Check-in/out, filters, records | Tenant attendance table | Implemented core; no attendance audit event and no pagination |
| Payments | Record/list/detail/update/refund status; owner/role checks and audit | Payment pages and dialogs | Tenant payments table | Partial; refund marks status only and does not call a gateway or move funds |
| Expenses | Read/create/update, owner approve/reject, soft-delete; audit | Expense workflow and role-shaped controls | Workflow fields and actor constraints in migrations | Implemented core; still needs live DB verification |
| Staff management | Owner-only create/list/edit/deactivate staff; validates assignable roles and logs changes | Staff forms/list reflect owner-only permission | `gym_users` with role/active fields | Partial vs stated manager-supervision requirement; backend denies Managers staff permissions |
| Notifications/reminders | Create and read/mark-read; recipient must be gym member | Notification inbox, create/read UI | Notification records | Partial; in-app records only, no scheduled/email/SMS reminder delivery |
| Reports/analytics | One all-time financial aggregation endpoint, owner-only | Financial summary page; dashboard values | Payment/expense aggregates | Partial; no date-range, trend, export, or broad operational analytics API |
| Audit logs | Paginated read; audit helper sanitizes secret-like fields; several mutations recorded | Owner-only audit page and dashboard feed | Audit logs plus JSONB changes | Partial; attendance, login, platform gym status and some other actions lack complete audit coverage |
| Super Admin/platform | List/view/suspend/reactivate gyms; separate auth scope | Separate platform workspace and gym pages | Core gym/user RLS path intended | Partial; no platform user management, billing/subscription, system health, security events, or tenant support view |
| Gym settings | No dedicated settings endpoint/model found | No settings page | No distinct settings model | Missing |
| SaaS subscription/billing | No platform subscription/billing API/model found | No billing UI | No billing tables found in ORM/migration set | Missing |

## 8. Frontend/backend integration

The service functions in `frontend/src/services/gym-api.ts` map to current backend routes for auth, health, members, plans, memberships, attendance, payments, financial reports, expenses, staff, notifications, audit logs, and platform gyms. The main flows use real requests; there is no evident seeded/mock business-statistics source. The dashboard derives membership counts and today's attendance from returned real lists and only queries financial totals when the role map allows it.

Tenant query keys include `gymId` and query execution is gated on an authenticated gym. Platform query keys are separate. Login/session establishment clears the cache; logout, expiry, and authenticated 401 handling clear it. No gym-switch UI exists, so a multi-gym account cannot select a workspace in the frontend.

Important integration limits:

- Most operational collection endpoints return complete lists without pagination. The dashboard and member detail history also load those lists and filter client-side. This will increase response size and work as data grows.
- Non-owner “recent activity” on the dashboard is derived from current member/membership/attendance/payment records and their timestamps, not from an immutable event feed. It can be less accurate than true change history. Owner-visible activity uses audit entries.
- The login lookup selects the earliest-created gym membership. There is no workspace selector or endpoint to choose among multiple gym memberships; if that earliest membership is inactive, login behavior may block access even when another gym membership is active.
- Frontend Axios response generics provide compile-time types, not runtime response validation. Zod validation is used for forms, not as a general API decoding boundary.
- The dev proxy avoids local CORS. Production direct cross-origin API use will require an explicit CORS allowlist or same-origin reverse proxy.
- The platform UI correctly says `/health` is only a basic API status. It does not establish database or dependency health.

## 9. Code quality, testing and verification

### Existing test inventory

Static AST inspection found 73 `test_*` function definitions across eight files. This is not a pytest collection count; parametrization can produce more cases.

| Test file | Static test function definitions | Nature from source |
|---|---:|---|
| `backend/test_tenant_auth.py` | 2 | In-memory auth dependency checks when isolated from conftest |
| `backend/tests/test_database_identity_boundaries.py` | 39 | Mostly fake-session, monkeypatch, signature and source-guard checks |
| `backend/tests/test_database_security_integration.py` | 3 | PostgreSQL-backed role/RLS/login-path tests |
| `backend/tests/test_expense_workflow_security.py` | 3 | API/database workflow, permissions and audit |
| `backend/tests/test_member_status_authorization.py` | 7 | API/database permission and tenant scenarios |
| `backend/tests/test_migration_compatibility.py` | 9 | Static migration source/graph checks, but normal fixture setup still applies migrations |
| `backend/tests/test_rbac_and_staff.py` | 5 | API/database RBAC and platform scope |
| `backend/tests/test_tenant_isolation.py` | 5 | API and direct PostgreSQL tenant isolation/CRUD assertions |

`backend/conftest.py` configures test mode and has an autouse session fixture that verifies the local DB. `backend/tests/conftest.py` has autouse session fixtures that verify the database and apply Alembic to `head`; an autouse per-test fixture revalidates then truncates all application tables with `RESTART IDENTITY CASCADE` via the migration engine. Therefore even in-memory-looking tests under normal pytest configuration reach database setup before test execution. The root auth module has previously been run by the user with `--noconftest`, but that historical chat output is not a saved test log and was not rerun in this audit.

### Checks actually performed in this audit

- Python `ast.parse` over 71 backend Python files: **PASS, 0 parse errors**. This does not import the app or open a database.
- Frontend TypeScript check: `npx tsc --noEmit --incremental false -p tsconfig.app.json`: **PASS**.
- Frontend ESLint: `npm run lint`: **PASS**.
- `git diff --check`: **PASS**; Git printed line-ending conversion notices for pre-existing modified backend files.
- No pytest tests were run. No Vite production build was run because it writes build artifacts. No browser or live API test was run.

The repository contains tests for role authorization, expense workflow, member status authorization, database identity boundaries, migration source properties, and bidirectional Gym A/Gym B isolation. The DB-backed coverage exists in source but is not execution evidence. Mocked/static checks do not prove PostgreSQL RLS.

No broad duplication/circular-dependency or runtime import audit was run. No release build or performance check was run. A lint pass and no-emit type check are useful source checks, not production certification.

## 10. Deployment and capacity assessment

Frontend deployment is technically buildable from the Vite project, but the production API origin/CORS setup and static hosting configuration are absent. Backend needs an explicit host/runtime, pinned dependencies, secure environment provisioning, TLS ingress, health/readiness distinction, database connection limits, migrations workflow, logs/metrics/alerts, backup and restore testing, and incident procedures. No current deployment target or production DB identity was verified.

The modular-monolith design is a reasonable fit for 5–10 gyms and can likely serve 20–25 with appropriate PostgreSQL capacity and application hosting. That is an architectural judgment, not a load-test result. Current full-list APIs, dashboard list aggregation, unbounded history reads, and lack of performance tests are the first scaling constraints to address. No traffic or dataset size was available to estimate hosting requirements responsibly.

## 11. Critical and high-priority findings

### Critical blockers

1. **Effective database security state is unknown.** RLS, role grants, ownership, membership options, current Alembic revision and database identity have not been checked. Tenant isolation must remain unclaimed until a disposable PostgreSQL database is inspected and exercised.
2. **C3 is high privilege and forward-only.** It requires an explicitly pinned `gymos_migrator` with superuser/BYPASSRLS and reconciles every policy on its target tables. Its ability to run in the intended hosting provider and the impact on existing policies must be approved and tested on a disposable copy first. It refuses downgrade.
3. **Test suite is destructive by design.** Normal pytest setup automatically migrates and truncates. It must only be run after current Docker metadata and actual database identity are verified and the target is explicitly approved as disposable.

### High priority

- No verified environment-specific deployment configuration or CI release gates; backend dependency versions are not pinned in a backend manifest.
- No executed PostgreSQL isolation test, migration upgrade test, or restore test in this audit.
- Auth lacks rate limiting, MFA for platform administrators, email verification, password recovery, refresh/revocation flow, and abuse controls around public registration.
- Super Admin has a small feature set and no separate audit/event trail for platform actions.
- Audit coverage is incomplete (notably attendance and platform gym status changes); current audit rows should not be treated as a complete compliance history.
- No scheduled notification/reminder delivery and no payment gateway integration; UI operations are record/status updates only.
- Manager staff-management scope conflicts with the previously described supervision requirement; settle the policy before implementation.
- Full-list operational endpoints and dashboard history derivation present growth and accuracy risks.

### Medium/low priority

- Date-of-birth should likely be a SQL `DATE`; Gym timestamp default should be timezone-aware consistently.
- Membership/payment/attendance status values are mostly strings without DB check constraints.
- API response types are not runtime-validated at the frontend boundary.
- Session token in `sessionStorage` makes CSP/XSS protections important; no browser security headers were located in the repo configuration.
- The `/health` endpoint reports static status only, and application-level structured logging/metrics are not present in inspected code.
- Test suite has no frontend component/browser tests and no CI automation.

## 12. Recommended next development phases

1. **Freshly verify and approve the disposable local PostgreSQL target.** Recheck current Docker endpoint/container/image/volume and local PostgreSQL identity; historical names, IDs, IPs and previous successful output are not current proof. Resolve the previously reported local credential-rotation prerequisite under its separate approval boundary.
2. **Review C3 prerequisites and effects against a disposable PostgreSQL 16 database.** Confirm exact roles, role membership options, owner/ACL state, HMAC dependency, existing policies, constraints and migration upgrade/downgrade refusal. Do not run against production or an unclassified target.
3. **Run isolated migration and tenant/RBAC integration tests only after approval.** Validate all four CRUD operations and both Gym A→B and Gym B→A paths for each relevant table; include direct SQL with signed context, platform lookup and staff-role restrictions. Record PostgreSQL version and effective role catalogs.
4. **Create repeatable backend dependency and environment documentation.** Pin Python dependencies, list required variable names only, separate runtime/platform/migration/test identities, and add CI checks that cannot inherit production credentials.
5. **Finish release security controls.** Add login throttling, platform MFA, registration abuse controls, account recovery/verification and a reviewed token revocation strategy; set production TLS, CORS policy, CSP/security headers and secret rotation procedures.
6. **Complete audit scope and platform operations.** Audit attendance and platform gym status changes; define retention, actor display, export and alerting; add platform audit/system dependency health before offering support workflows.
7. **Add pagination and backend aggregates.** Paginate member, membership, attendance, payment, staff and notification APIs; use explicit dashboard aggregate/event endpoints rather than fetching entire histories.
8. **Clarify Manager privileges.** Decide if Managers should manage Receptionists, then change backend role map, endpoint checks, frontend abilities and tests together. Keep Owner/Super Admin assignment outside the staff route.
9. **Improve data constraints and model parity.** Reflect C3 same-gym constraints in SQLAlchemy metadata, add checks for valid statuses and review date/time fields. Confirm notification/audit actor references are appropriately constrained.
10. **Establish production operations before onboarding.** Choose hosting, configure CI/CD, migration approvals, database pooling, monitored readiness, backups and restore drills, support escalation, and load-test realistic datasets for the first gyms.

## 13. Top 10 priorities with dependencies and risks

| # | Work and affected modules | Why / dependency | Risk if deferred |
|---:|---|---|---|
| 1 | Fresh local target proof and credential rotation plan (`backend/app/db/safety.py`, local workflow docs) | Must precede any test DB connection; separate user approval is required | Tests may reach a stale or wrong target; exposed local credential remains a concern |
| 2 | Disposable DB C3/migration review (`backend/migrations/versions`, `migrations/env.py`) | Depends on #1 and approval to execute migration against disposable DB | RLS/grant/ownership assumptions remain unverified; no safe rollback from C3 |
| 3 | Real PostgreSQL Gym A/B and role tests (`backend/tests/test_tenant_isolation.py`, integration tests) | Depends on #1–2 | Application-level filters may conceal a database policy failure |
| 4 | Backend dependency pinning and CI safety (`backend` manifests, test config, CI) | Can proceed alongside #1; must prevent production env inheritance | Non-reproducible installs and unsafe release/test workflows |
| 5 | Auth abuse protection (`auth.py`, security dependencies, settings) | Requires product decisions for MFA/recovery and email delivery | Credential stuffing, registration abuse, Super Admin account takeover |
| 6 | Complete audit trail (`attendance.py`, `admin.py`, `core/audit.py`) | Decide event/retention requirements first | Sensitive administrative actions lack reviewable history |
| 7 | Pagination and aggregate endpoints (`members.py`, list routes, reports, dashboard hooks) | API contract changes require frontend coordination | Poor performance and inaccurate reconstructed activity at larger data volumes |
| 8 | Manager/Recept. staff permissions (`permissions.py`, `staff.py`, frontend permission map) | Resolve policy mismatch before modifying UI/API | Manager workflows remain inconsistent with operating model |
| 9 | Platform operations (`admin.py`, platform routes/pages, billing/system models) | Requires scope definition, tenant support audit requirements | Platform cannot manage subscriptions or investigate operational/security events |
| 10 | Hosting, observability, backups and restore drills (deployment config, health/logging, DB ops) | Select provider and environment model; after #1–4 | Unmonitored failures, no proven recovery, uncertain 5–25 gym capacity |

## Final assessment

GymOS has a coherent product foundation and a credible modular-monolith architecture. Core gym operations and role-sensitive frontend/backend paths are present. The project should continue on the current stack.

The project is **ready for a controlled source review, but not yet ready for production or database integration testing**. A current, isolated PostgreSQL 16 target must be freshly verified; C3 must be reviewed and exercised against a disposable database; and the existing integration tests must be run only with that approved target. No claim that PostgreSQL tenant isolation currently works is made by this report.

### Actions not performed

No database connection or SQL, psql, Docker operation, Alembic command, migration, pytest run, application startup, Supabase access, credential inspection, deployment, commit, or push occurred during this audit.
