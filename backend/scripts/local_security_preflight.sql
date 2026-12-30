\set ON_ERROR_STOP on
BEGIN TRANSACTION READ ONLY;
SET LOCAL statement_timeout = '5000ms';

SELECT current_database() = 'gymos_test'
   AND current_user = 'gymos_dev'
   AND session_user = 'gymos_dev'
   AND inet_server_addr()::text = ANY (string_to_array(:'expected_container_ips', ','))
   AND inet_server_port() = 5432
   AND version() LIKE 'PostgreSQL 16%'
   AND current_setting('transaction_read_only') = 'on'
   AND role.rolcanlogin
   AND NOT role.rolsuper
   AND NOT role.rolbypassrls
   AND NOT role.rolcreatedb
   AND NOT role.rolcreaterole
   AND NOT role.rolreplication
   AND NOT EXISTS (
       SELECT 1
         FROM pg_auth_members AS membership
        WHERE membership.member = role.oid
           OR membership.roleid = role.oid
   )
   AND NOT EXISTS (
       SELECT 1 FROM pg_database AS database
        WHERE database.datname = current_database()
          AND database.datdba = role.oid
   )
   AND NOT EXISTS (
       SELECT 1
         FROM pg_class AS relation
         JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
        WHERE namespace.nspname = 'public'
          AND relation.relname IN (
              'alembic_version', 'gyms', 'users', 'gym_users', 'attendance',
              'audit_logs', 'expenses', 'member_memberships', 'members',
              'membership_plans', 'notifications', 'payments'
          )
          AND relation.relowner = role.oid
   ) AS preflight_identity_matches
  FROM pg_roles AS role
 WHERE role.rolname = current_user
\gset
\if :preflight_identity_matches
\echo Preflight target identity and low privilege login verified.
\else
\echo Preflight target identity or login privilege check failed. Stopping.
ROLLBACK;
\quit 3
\endif

SELECT current_database() AS database_name,
       current_user AS current_role,
       session_user AS login_role,
       role.rolcanlogin AS current_role_can_login,
       role.rolsuper AS current_role_is_superuser,
       role.rolbypassrls AS current_role_bypasses_rls,
       role.rolinherit AS current_role_inherits,
       inet_server_addr()::text AS server_address,
       inet_server_port() AS server_port,
       current_setting('transaction_read_only') AS read_only_mode,
       version() AS server_version
  FROM pg_roles AS role
 WHERE role.rolname = current_user;

WITH expected_roles AS (
    SELECT *
      FROM (VALUES
        ('gymos_dev'::name, NULL::boolean, NULL::boolean, NULL::boolean, NULL::boolean, NULL::boolean, NULL::boolean, NULL::boolean),
        ('gymos_runtime'::name, true, false, false, false, false, false, false),
        ('gymos_platform_runtime'::name, true, false, false, false, false, false, false),
        ('gymos_app'::name, false, false, false, false, false, false, false),
        ('gymos_platform_admin'::name, false, false, false, false, false, false, false),
        ('gymos_security_definer'::name, false, false, true, false, false, false, false),
        ('gymos_migrator'::name, true, true, true, false, false, false, false)
      ) AS role_expectation(
        role_name, can_login, is_superuser, bypass_rls, inherits,
        can_create_database, can_create_roles, can_replicate
      )
)
SELECT e.role_name AS expected_role,
       r.rolcanlogin AS can_login,
       r.rolsuper AS is_superuser,
       r.rolbypassrls AS bypass_rls,
       r.rolinherit AS inherits,
       r.rolcreatedb AS can_create_database,
       r.rolcreaterole AS can_create_roles,
       r.rolreplication AS can_replicate,
       CASE
         WHEN r.oid IS NULL THEN 'MISSING'
         WHEN e.can_login IS NULL THEN 'PRESENT; ATTRIBUTE CONTRACT NOT PINNED BY C3'
         WHEN r.rolcanlogin IS DISTINCT FROM e.can_login
           OR r.rolsuper IS DISTINCT FROM e.is_superuser
           OR r.rolbypassrls IS DISTINCT FROM e.bypass_rls
           OR r.rolinherit IS DISTINCT FROM e.inherits
           OR r.rolcreatedb IS DISTINCT FROM e.can_create_database
           OR r.rolcreaterole IS DISTINCT FROM e.can_create_roles
           OR r.rolreplication IS DISTINCT FROM e.can_replicate THEN 'MISMATCH'
         ELSE 'MATCH'
       END AS role_check
  FROM expected_roles AS e
  LEFT JOIN pg_roles AS r ON r.rolname = e.role_name
 ORDER BY e.role_name;

WITH guarded_roles(role_name) AS (
    VALUES ('gymos_runtime'::name), ('gymos_platform_runtime'::name),
           ('gymos_app'::name), ('gymos_platform_admin'::name),
           ('gymos_security_definer'::name), ('gymos_migrator'::name)
)
SELECT granted.rolname AS granted_role,
       member.rolname AS member_role,
       membership.inherit_option,
       membership.set_option,
       membership.admin_option,
       CASE
         WHEN granted.rolname = 'gymos_app'
          AND member.rolname = 'gymos_runtime'
          AND membership.inherit_option = false
          AND membership.set_option = true
          AND membership.admin_option = false THEN 'APPROVED'
         WHEN granted.rolname = 'gymos_platform_admin'
          AND member.rolname = 'gymos_platform_runtime'
          AND membership.inherit_option = false
          AND membership.set_option = true
          AND membership.admin_option = false THEN 'APPROVED'
         ELSE 'UNEXPECTED ROLE PAIR OR OPTIONS'
       END AS membership_check
  FROM pg_auth_members AS membership
  JOIN pg_roles AS granted ON granted.oid = membership.roleid
  JOIN pg_roles AS member ON member.oid = membership.member
 WHERE granted.rolname IN (SELECT role_name FROM guarded_roles)
    OR member.rolname IN (SELECT role_name FROM guarded_roles)
 ORDER BY granted.rolname, member.rolname;

SELECT granted.rolname AS granted_role,
       member.rolname AS member_role,
       membership.inherit_option,
       membership.set_option,
       membership.admin_option
  FROM pg_auth_members AS membership
  JOIN pg_roles AS granted ON granted.oid = membership.roleid
  JOIN pg_roles AS member ON member.oid = membership.member
 WHERE granted.rolname IN ('gymos_dev', 'anon', 'authenticated', 'service_role')
    OR member.rolname IN ('gymos_dev', 'anon', 'authenticated', 'service_role')
 ORDER BY granted.rolname, member.rolname;

WITH expected_memberships(granted_role, member_role) AS (
    VALUES ('gymos_app'::name, 'gymos_runtime'::name),
           ('gymos_platform_admin'::name, 'gymos_platform_runtime'::name)
)
SELECT expected.granted_role,
       expected.member_role,
       membership.inherit_option,
       membership.set_option,
       membership.admin_option,
       CASE
         WHEN membership.roleid IS NULL THEN 'NOT PRESENT'
         WHEN membership.inherit_option = false
          AND membership.set_option = true
          AND membership.admin_option = false THEN 'OPTIONS MATCH'
         ELSE 'OPTIONS MISMATCH'
       END AS expected_membership_check
  FROM expected_memberships AS expected
  LEFT JOIN pg_roles AS granted ON granted.rolname = expected.granted_role
  LEFT JOIN pg_roles AS member ON member.rolname = expected.member_role
  LEFT JOIN pg_auth_members AS membership
    ON membership.roleid = granted.oid
   AND membership.member = member.oid
 ORDER BY expected.granted_role;

SELECT database.datname AS database_name,
       owner.rolname AS database_owner,
       database.datacl IS NOT NULL AS has_explicit_database_acl,
       CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE grantee.rolname::text END AS grantee,
       grantor.rolname AS grantor,
       acl.privilege_type,
       acl.is_grantable,
       CASE
         WHEN grantee.rolname IN ('gymos_runtime','gymos_platform_runtime')
          AND acl.privilege_type = 'CONNECT' THEN 'C3 EXPLICIT CONNECT GRANT; COMPARE DIRECT-GRANT CHECK'
         ELSE 'UNKNOWN BY C3 SOURCE; C3 DOES NOT NORMALIZE THIS DATABASE ACL'
       END AS source_status
  FROM pg_database AS database
  JOIN pg_roles AS owner ON owner.oid = database.datdba
  CROSS JOIN LATERAL aclexplode(
      COALESCE(database.datacl, acldefault('d', database.datdba))
  ) AS acl
  LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
  LEFT JOIN pg_roles AS grantor ON grantor.oid = acl.grantor
 WHERE database.datname = current_database()
 ORDER BY grantee, acl.privilege_type;

WITH inspected_roles(role_name) AS (
    VALUES ('gymos_dev'::name), ('gymos_runtime'::name),
           ('gymos_platform_runtime'::name), ('gymos_app'::name),
           ('gymos_platform_admin'::name), ('gymos_security_definer'::name),
           ('gymos_migrator'::name), ('anon'::name),
           ('authenticated'::name), ('service_role'::name)
), database_privileges(privilege_name) AS (
    VALUES ('CONNECT'::text), ('CREATE'::text), ('TEMPORARY'::text)
)
SELECT inspected_roles.role_name,
       database_privileges.privilege_name,
       has_database_privilege(
           roles.rolname, current_database(), database_privileges.privilege_name
       ) AS effective_privilege
  FROM inspected_roles
  JOIN pg_roles AS roles ON roles.rolname = inspected_roles.role_name
 CROSS JOIN database_privileges
 ORDER BY inspected_roles.role_name, database_privileges.privilege_name;

WITH expected_database_access(role_name, privilege_name, expected_by_c3) AS (
    VALUES
      ('gymos_runtime'::name, 'CONNECT'::text, 'GRANTED BY C3'),
      ('gymos_platform_runtime'::name, 'CONNECT'::text, 'GRANTED BY C3'),
      ('gymos_app'::name, 'CONNECT'::text, 'NOT GRANTED BY C3'),
      ('gymos_app'::name, 'CREATE'::text, 'NOT GRANTED BY C3'),
      ('gymos_app'::name, 'TEMPORARY'::text, 'NOT GRANTED BY C3'),
      ('gymos_platform_admin'::name, 'CONNECT'::text, 'NOT GRANTED BY C3'),
      ('gymos_platform_admin'::name, 'CREATE'::text, 'NOT GRANTED BY C3'),
      ('gymos_platform_admin'::name, 'TEMPORARY'::text, 'NOT GRANTED BY C3'),
      ('gymos_security_definer'::name, 'CONNECT'::text, 'NOT GRANTED BY C3'),
      ('gymos_security_definer'::name, 'CREATE'::text, 'NOT GRANTED BY C3'),
      ('gymos_security_definer'::name, 'TEMPORARY'::text, 'NOT GRANTED BY C3')
)
SELECT expected.role_name,
       expected.privilege_name,
       expected.expected_by_c3,
       roles.oid IS NOT NULL AS role_present,
       CASE WHEN roles.oid IS NULL THEN NULL
            ELSE has_database_privilege(roles.rolname, current_database(), expected.privilege_name)
       END AS effective_privilege,
       CASE WHEN roles.oid IS NULL OR expected.privilege_name <> 'CONNECT' THEN NULL
            ELSE EXISTS (
                SELECT 1
                  FROM pg_database AS current_db
                  CROSS JOIN LATERAL aclexplode(
                      COALESCE(current_db.datacl, acldefault('d', current_db.datdba))
                  ) AS direct_acl
                 WHERE current_db.datname = current_database()
                   AND direct_acl.grantee = roles.oid
                   AND direct_acl.privilege_type = 'CONNECT'
            )
       END AS direct_connect_grant,
       CASE
         WHEN roles.oid IS NULL THEN 'EXPECTED ROLE MISSING'
         WHEN expected.expected_by_c3 = 'GRANTED BY C3'
          AND expected.privilege_name = 'CONNECT'
          AND EXISTS (
              SELECT 1
                FROM pg_database AS current_db
                CROSS JOIN LATERAL aclexplode(
                    COALESCE(current_db.datacl, acldefault('d', current_db.datdba))
                ) AS direct_acl
               WHERE current_db.datname = current_database()
                 AND direct_acl.grantee = roles.oid
                 AND direct_acl.privilege_type = 'CONNECT'
          ) THEN 'MATCHES C3 EXPLICIT GRANT'
         WHEN expected.expected_by_c3 = 'GRANTED BY C3' THEN 'MISSING C3 EXPLICIT GRANT'
         WHEN NOT has_database_privilege(
              roles.rolname, current_database(), expected.privilege_name
          ) THEN 'NO EFFECTIVE PRIVILEGE'
         ELSE 'PRIVILEGE NOT GRANTED BY C3; SOURCE DOES NOT NORMALIZE EFFECTIVE ACCESS'
       END AS contract_status
  FROM expected_database_access AS expected
  LEFT JOIN pg_roles AS roles ON roles.rolname = expected.role_name
 ORDER BY expected.role_name, expected.privilege_name;

WITH expected_tables(table_name) AS (
    VALUES ('alembic_version'::name), ('gyms'::name), ('users'::name),
           ('gym_users'::name), ('attendance'::name), ('audit_logs'::name),
           ('expenses'::name), ('member_memberships'::name), ('members'::name),
           ('membership_plans'::name), ('notifications'::name), ('payments'::name)
)
SELECT expected.table_name,
       owner.rolname AS table_owner,
       relation.relkind AS relation_kind,
       relation.relrowsecurity AS rls_enabled,
       relation.relforcerowsecurity AS rls_forced,
       CASE WHEN relation.oid IS NULL THEN 'MISSING'
            WHEN relation.relrowsecurity AND relation.relforcerowsecurity THEN 'RLS AND FORCE RLS ENABLED'
            ELSE 'RLS STATE DOES NOT MATCH C3 TARGET'
       END AS table_check
  FROM expected_tables AS expected
  LEFT JOIN pg_namespace AS namespace ON namespace.nspname = 'public'
  LEFT JOIN pg_class AS relation
    ON relation.relnamespace = namespace.oid
   AND relation.relname = expected.table_name
  LEFT JOIN pg_roles AS owner ON owner.oid = relation.relowner
 ORDER BY expected.table_name;

SELECT namespace.nspname AS schema_name,
       relation.relname AS table_name,
       CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE grantee.rolname::text END AS grantee,
       grantor.rolname AS grantor,
       acl.privilege_type,
       acl.is_grantable,
       CASE
         WHEN acl.grantee IS NULL THEN 'NO EXPLICIT COLUMN ACL; EFFECTIVE ACCESS CHECKED SEPARATELY'
         WHEN acl.grantee = 0 OR grantee.rolname IN ('anon','authenticated')
           THEN 'C3 REVOKES TABLE PRIVILEGES; PRESENT GRANT NEEDS REVIEW'
         WHEN grantee.rolname = 'service_role'
           THEN 'C3 INTENTIONALLY LEAVES SERVICE_ROLE UNCHANGED; EXTERNAL EXPECTATION UNKNOWN'
         WHEN grantee.rolname IN (
             'gymos_app','gymos_platform_admin','gymos_runtime','gymos_platform_runtime',
             'gymos_security_definer'
         ) THEN 'COMPARE WITH C3 EFFECTIVE TABLE PRIVILEGE MATRIX'
         ELSE 'UNKNOWN BY C3 SOURCE; REVIEW UNMODELED ROLE GRANT'
       END AS source_status
  FROM pg_class AS relation
  JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
  CROSS JOIN LATERAL aclexplode(
      COALESCE(relation.relacl, acldefault('r', relation.relowner))
  ) AS acl
  LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
  LEFT JOIN pg_roles AS grantor ON grantor.oid = acl.grantor
 WHERE namespace.nspname = 'public'
   AND relation.relname IN (
       'alembic_version', 'gyms', 'users', 'gym_users', 'attendance',
       'audit_logs', 'expenses', 'member_memberships', 'members',
       'membership_plans', 'notifications', 'payments'
   )
 ORDER BY relation.relname, grantee, acl.privilege_type;

WITH hash_access_contract(role_name, expected_select, expected_insert, source_status) AS (
    VALUES
      ('gymos_app'::name, false, true, 'C3 grants selected user columns and INSERT including hashed_password'),
      ('gymos_platform_admin'::name, false, true, 'C3 grants selected user columns and INSERT including hashed_password'),
      ('gymos_runtime'::name, false, false, 'C3 removes direct login ACLs; role is NOINHERIT'),
      ('gymos_platform_runtime'::name, false, false, 'C3 removes direct login ACLs; role is NOINHERIT'),
      ('gymos_security_definer'::name, true, false, 'C3 grants SELECT on users to the non-login verifier owner'),
      ('gymos_migrator'::name, true, true, 'Privileged migration identity; never an application identity'),
      ('gymos_dev'::name, NULL::boolean, NULL::boolean, 'Inspection role ACL is not defined by C3')
)
SELECT contract.role_name,
       contract.expected_select,
       contract.expected_insert,
       roles.oid IS NOT NULL AS role_present,
       users_relation.oid IS NOT NULL AS users_table_present,
       password_column.attnum IS NOT NULL AS password_column_present,
       CASE WHEN roles.oid IS NULL OR users_relation.oid IS NULL OR password_column.attnum IS NULL THEN NULL
            ELSE has_column_privilege(roles.rolname, users_relation.oid, 'hashed_password', 'SELECT')
       END AS actual_select,
       CASE WHEN roles.oid IS NULL OR users_relation.oid IS NULL OR password_column.attnum IS NULL THEN NULL
            ELSE has_column_privilege(roles.rolname, users_relation.oid, 'hashed_password', 'INSERT')
       END AS actual_insert,
       contract.source_status,
       CASE
         WHEN roles.oid IS NULL THEN 'EXPECTED ROLE MISSING'
         WHEN users_relation.oid IS NULL THEN 'PUBLIC.USERS TABLE MISSING'
         WHEN password_column.attnum IS NULL THEN 'HASHED_PASSWORD COLUMN MISSING'
         WHEN contract.expected_select IS NULL THEN 'UNKNOWN BY SOURCE; REVIEW ACTUAL ACL'
         WHEN has_column_privilege(roles.rolname, users_relation.oid, 'hashed_password', 'SELECT')
                IS DISTINCT FROM contract.expected_select
           OR has_column_privilege(roles.rolname, users_relation.oid, 'hashed_password', 'INSERT')
                IS DISTINCT FROM contract.expected_insert THEN 'COLUMN PRIVILEGE MISMATCH'
         ELSE 'MATCHES C3 CONTRACT'
       END AS contract_status
  FROM hash_access_contract AS contract
  LEFT JOIN pg_roles AS roles ON roles.rolname = contract.role_name
  LEFT JOIN pg_namespace AS users_schema ON users_schema.nspname = 'public'
  LEFT JOIN pg_class AS users_relation
    ON users_relation.relnamespace = users_schema.oid
   AND users_relation.relname = 'users'
   AND users_relation.relkind IN ('r','p')
  LEFT JOIN pg_attribute AS password_column
    ON password_column.attrelid = users_relation.oid
   AND password_column.attname = 'hashed_password'
   AND password_column.attnum > 0
   AND NOT password_column.attisdropped
 ORDER BY contract.role_name;

WITH inspected_roles(role_name, source_basis) AS (
    VALUES
      ('gymos_app'::name, 'C3 selected-column grants'),
      ('gymos_platform_admin'::name, 'C3 selected-column grants'),
      ('gymos_runtime'::name, 'C3 strips direct ACLs; NOINHERIT login'),
      ('gymos_platform_runtime'::name, 'C3 strips direct ACLs; NOINHERIT login'),
      ('gymos_security_definer'::name, 'C3 grants table SELECT for signed lookup helpers'),
      ('anon'::name, 'C3 revokes managed-table access'),
      ('authenticated'::name, 'C3 revokes managed-table access'),
      ('service_role'::name, 'UNKNOWN: C3 intentionally leaves service_role grants unchanged')
), inspected_privileges(privilege_name) AS (
    VALUES ('SELECT'::text), ('INSERT'::text), ('UPDATE'::text), ('REFERENCES'::text)
), users_columns AS (
    SELECT attribute.attname::name AS column_name
      FROM pg_namespace AS namespace
      JOIN pg_class AS relation ON relation.relnamespace = namespace.oid
      JOIN pg_attribute AS attribute ON attribute.attrelid = relation.oid
     WHERE namespace.nspname = 'public'
       AND relation.relname = 'users'
       AND relation.relkind IN ('r', 'p')
       AND attribute.attnum > 0
       AND NOT attribute.attisdropped
), expected_access AS (
    SELECT inspected_roles.role_name,
           users_columns.column_name,
           inspected_privileges.privilege_name,
           CASE
             WHEN inspected_roles.role_name = 'service_role' THEN NULL::boolean
             WHEN inspected_roles.role_name IN ('gymos_app', 'gymos_platform_admin')
              AND inspected_privileges.privilege_name = 'SELECT'
              AND users_columns.column_name IN (
                  'id', 'full_name', 'email', 'is_active', 'is_super_admin', 'created_at'
              ) THEN true
             WHEN inspected_roles.role_name IN ('gymos_app', 'gymos_platform_admin')
              AND inspected_privileges.privilege_name = 'INSERT'
              AND users_columns.column_name IN (
                  'id', 'full_name', 'email', 'hashed_password', 'is_active',
                  'is_super_admin', 'created_at'
              ) THEN true
             WHEN inspected_roles.role_name = 'gymos_security_definer'
              AND inspected_privileges.privilege_name = 'SELECT' THEN true
             ELSE false
           END AS expected_privilege,
           inspected_roles.source_basis
      FROM inspected_roles
     CROSS JOIN inspected_privileges
     CROSS JOIN users_columns
)
SELECT expected.role_name,
       expected.column_name,
       expected.privilege_name,
       roles.oid IS NOT NULL AS role_present,
       expected.expected_privilege,
       CASE WHEN roles.oid IS NULL THEN NULL
            ELSE has_column_privilege(
                roles.rolname, 'public.users', expected.column_name::text,
                expected.privilege_name
            )
       END AS actual_privilege,
       expected.source_basis,
       CASE
         WHEN roles.oid IS NULL THEN 'EXPECTED ROLE MISSING'
         WHEN expected.expected_privilege IS NULL THEN 'UNKNOWN BY C3 SOURCE; OBSERVATION ONLY'
         WHEN has_column_privilege(
              roles.rolname, 'public.users', expected.column_name::text,
              expected.privilege_name
          ) IS DISTINCT FROM expected.expected_privilege THEN 'COLUMN PRIVILEGE MISMATCH'
         ELSE 'MATCHES C3 COLUMN PRIVILEGE CONTRACT'
       END AS contract_status
  FROM expected_access AS expected
  LEFT JOIN pg_roles AS roles ON roles.rolname = expected.role_name
 ORDER BY expected.role_name, expected.column_name, expected.privilege_name;

SELECT namespace.nspname AS schema_name,
       sequence.relname AS sequence_name,
       owner.rolname AS sequence_owner,
       CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE grantee.rolname::text END AS grantee,
       grantor.rolname AS grantor,
       acl.privilege_type,
       acl.is_grantable,
       CASE
         WHEN acl.grantee = 0 OR grantee.rolname IN (
             'anon','authenticated','gymos_app','gymos_platform_admin',
             'gymos_runtime','gymos_platform_runtime','gymos_security_definer'
         ) THEN 'C3 REVOKES SEQUENCE PRIVILEGES; PRESENT GRANT NEEDS REVIEW'
         WHEN grantee.rolname = 'service_role'
           THEN 'C3 INTENTIONALLY LEAVES SERVICE_ROLE UNCHANGED; EXTERNAL EXPECTATION UNKNOWN'
         ELSE 'UNKNOWN BY C3 SOURCE; REVIEW UNMODELED ROLE GRANT'
       END AS source_status
  FROM pg_class AS sequence
  JOIN pg_namespace AS namespace ON namespace.oid = sequence.relnamespace
  JOIN pg_roles AS owner ON owner.oid = sequence.relowner
  CROSS JOIN LATERAL aclexplode(
      COALESCE(sequence.relacl, acldefault('S', sequence.relowner))
  ) AS acl
  LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
  LEFT JOIN pg_roles AS grantor ON grantor.oid = acl.grantor
 WHERE sequence.relkind = 'S'
   AND namespace.nspname <> 'information_schema'
   AND left(namespace.nspname, 3) <> 'pg_'
 ORDER BY namespace.nspname, sequence.relname, grantee, acl.privilege_type;

WITH inspected_roles(role_name) AS (
    VALUES ('gymos_dev'::name), ('gymos_runtime'::name),
           ('gymos_platform_runtime'::name), ('gymos_app'::name),
           ('gymos_platform_admin'::name), ('gymos_security_definer'::name),
           ('gymos_migrator'::name), ('anon'::name),
           ('authenticated'::name), ('service_role'::name)
), sequence_privileges(privilege_name) AS (
    VALUES ('USAGE'::text), ('SELECT'::text), ('UPDATE'::text)
)
SELECT inspected_roles.role_name,
       namespace.nspname AS schema_name,
       sequence.relname AS sequence_name,
       sequence_privileges.privilege_name,
       has_sequence_privilege(roles.rolname, sequence.oid, sequence_privileges.privilege_name) AS effective_privilege
  FROM inspected_roles
  JOIN pg_roles AS roles ON roles.rolname = inspected_roles.role_name
 CROSS JOIN pg_class AS sequence
  JOIN pg_namespace AS namespace ON namespace.oid = sequence.relnamespace
 CROSS JOIN sequence_privileges
 WHERE sequence.relkind = 'S'
   AND namespace.nspname <> 'information_schema'
   AND left(namespace.nspname, 3) <> 'pg_'
 ORDER BY inspected_roles.role_name, namespace.nspname, sequence.relname,
          sequence_privileges.privilege_name;

SELECT namespace.nspname AS schema_name,
       relation.relname AS table_name,
       attribute.attname AS column_name,
       CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE grantee.rolname::text END AS grantee,
       grantor.rolname AS grantor,
       acl.privilege_type,
       acl.is_grantable,
       CASE
         WHEN acl.grantee = 0 OR grantee.rolname IN ('anon','authenticated')
           THEN 'C3 REVOKES COLUMN PRIVILEGES; PRESENT GRANT NEEDS REVIEW'
         WHEN grantee.rolname = 'service_role'
           THEN 'C3 INTENTIONALLY LEAVES SERVICE_ROLE UNCHANGED; EXTERNAL EXPECTATION UNKNOWN'
         WHEN grantee.rolname IN ('gymos_app','gymos_platform_admin')
          AND namespace.nspname = 'public' AND relation.relname = 'users'
           THEN 'COMPARE WITH C3 USERS COLUMN PRIVILEGE CONTRACT'
         WHEN grantee.rolname IN (
             'gymos_app','gymos_platform_admin','gymos_runtime',
             'gymos_platform_runtime','gymos_security_definer'
         ) THEN 'C3 REVOKES UNMODELED COLUMN ACLS; PRESENT GRANT NEEDS REVIEW'
         ELSE 'UNKNOWN BY C3 SOURCE; REVIEW UNMODELED ROLE GRANT'
       END AS source_status
  FROM pg_attribute AS attribute
  JOIN pg_class AS relation ON relation.oid = attribute.attrelid
  JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
  LEFT JOIN LATERAL aclexplode(attribute.attacl) AS acl ON true
  LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
  LEFT JOIN pg_roles AS grantor ON grantor.oid = acl.grantor
 WHERE (
       (namespace.nspname = 'public' AND relation.relname IN (
            'alembic_version', 'gyms', 'users', 'gym_users', 'attendance',
            'audit_logs', 'expenses', 'member_memberships', 'members',
            'membership_plans', 'notifications', 'payments'
        ))
       OR (namespace.nspname = 'gymos_private' AND relation.relname = 'security_keys')
   )
   AND attribute.attnum > 0
   AND NOT attribute.attisdropped
   AND (
       (relation.relname = 'users' AND (attribute.attname = 'hashed_password' OR attribute.attacl IS NOT NULL))
       OR (relation.relname = 'security_keys' AND (attribute.attname = 'secret' OR attribute.attacl IS NOT NULL))
   )
 ORDER BY attribute.attname, grantee, acl.privilege_type;

SELECT namespace.nspname AS schema_name,
       owner.rolname AS schema_owner,
       CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE grantee.rolname::text END AS grantee,
       grantor.rolname AS grantor,
       acl.privilege_type,
       acl.is_grantable,
       CASE
         WHEN namespace.nspname = 'public' AND acl.privilege_type = 'CREATE'
          AND (acl.grantee = 0 OR grantee.rolname IN ('anon','authenticated'))
           THEN 'C3 REVOKES PUBLIC/CLIENT CREATE ON PUBLIC SCHEMA; PRESENT GRANT NEEDS REVIEW'
         WHEN grantee.rolname IN (
             'gymos_app','gymos_platform_admin','gymos_runtime','gymos_platform_runtime',
             'gymos_security_definer'
         ) THEN 'COMPARE WITH C3 SCHEMA PRIVILEGE CONTRACT'
         ELSE 'UNKNOWN BY C3 SOURCE; REVIEW UNMODELED SCHEMA ACL'
       END AS source_status
  FROM pg_namespace AS namespace
  CROSS JOIN LATERAL aclexplode(
      COALESCE(namespace.nspacl, acldefault('n', namespace.nspowner))
  ) AS acl
  LEFT JOIN pg_roles AS owner ON owner.oid = namespace.nspowner
  LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
  LEFT JOIN pg_roles AS grantor ON grantor.oid = acl.grantor
 WHERE namespace.nspname <> 'information_schema'
   AND left(namespace.nspname, 3) <> 'pg_'
 ORDER BY namespace.nspname, grantee, acl.privilege_type;

WITH inspected_roles(role_name) AS (
    VALUES ('gymos_dev'::name), ('gymos_runtime'::name),
           ('gymos_platform_runtime'::name), ('gymos_app'::name),
           ('gymos_platform_admin'::name), ('gymos_security_definer'::name),
           ('gymos_migrator'::name), ('anon'::name),
           ('authenticated'::name), ('service_role'::name)
)
SELECT inspected_roles.role_name,
       namespace.nspname AS schema_name,
       has_schema_privilege(roles.rolname, namespace.oid, 'USAGE') AS effective_usage,
       has_schema_privilege(roles.rolname, namespace.oid, 'CREATE') AS effective_create
  FROM inspected_roles
  JOIN pg_roles AS roles ON roles.rolname = inspected_roles.role_name
 CROSS JOIN pg_namespace AS namespace
 WHERE namespace.nspname <> 'information_schema'
   AND left(namespace.nspname, 3) <> 'pg_'
 ORDER BY inspected_roles.role_name, namespace.nspname;

WITH schema_contract(role_name, schema_name, expected_usage, expected_create, basis) AS (
    VALUES
      ('gymos_app'::name, 'public'::name, true, false, 'C3 explicit USAGE; no CREATE'),
      ('gymos_app'::name, 'gymos_private'::name, true, false, 'C3 explicit USAGE; no CREATE'),
      ('gymos_platform_admin'::name, 'public'::name, true, false, 'C3 explicit USAGE; no CREATE'),
      ('gymos_platform_admin'::name, 'gymos_private'::name, true, false, 'C3 explicit USAGE; no CREATE'),
      ('gymos_runtime'::name, 'public'::name, NULL::boolean, false, 'C3 strips direct ACLs and revokes PUBLIC CREATE; effective PUBLIC USAGE is not normalized'),
      ('gymos_runtime'::name, 'gymos_private'::name, false, false, 'C3 strips direct schema ACLs'),
      ('gymos_platform_runtime'::name, 'public'::name, NULL::boolean, false, 'C3 strips direct ACLs and revokes PUBLIC CREATE; effective PUBLIC USAGE is not normalized'),
      ('gymos_platform_runtime'::name, 'gymos_private'::name, false, false, 'C3 strips direct schema ACLs'),
      ('gymos_security_definer'::name, 'gymos_private'::name, true, true, 'Owns schema created by C3'),
      ('gymos_security_definer'::name, 'public'::name, true, false, 'C3 explicit USAGE; no CREATE')
)
SELECT contract.role_name,
       contract.schema_name,
       contract.expected_usage,
       contract.expected_create,
       roles.oid IS NOT NULL AS role_present,
       namespace.oid IS NOT NULL AS schema_present,
       CASE WHEN roles.oid IS NULL OR namespace.oid IS NULL THEN NULL
            ELSE has_schema_privilege(roles.rolname, namespace.oid, 'USAGE')
       END AS actual_usage,
       CASE WHEN roles.oid IS NULL OR namespace.oid IS NULL THEN NULL
            ELSE has_schema_privilege(roles.rolname, namespace.oid, 'CREATE')
       END AS actual_create,
       contract.basis,
       CASE
         WHEN roles.oid IS NULL THEN 'EXPECTED ROLE MISSING'
         WHEN namespace.oid IS NULL THEN 'EXPECTED SCHEMA MISSING'
         WHEN contract.expected_usage IS NULL
          AND has_schema_privilege(roles.rolname, namespace.oid, 'CREATE')
                IS DISTINCT FROM contract.expected_create THEN 'SCHEMA CREATE PRIVILEGE MISMATCH'
         WHEN contract.expected_usage IS NULL THEN 'USAGE NOT NORMALIZED BY C3; CREATE MATCHES'
         WHEN has_schema_privilege(roles.rolname, namespace.oid, 'USAGE')
                IS DISTINCT FROM contract.expected_usage
           OR has_schema_privilege(roles.rolname, namespace.oid, 'CREATE')
                IS DISTINCT FROM contract.expected_create THEN 'SCHEMA PRIVILEGE MISMATCH'
         ELSE 'MATCHES C3 CONTRACT'
       END AS contract_status
  FROM schema_contract AS contract
  LEFT JOIN pg_roles AS roles ON roles.rolname = contract.role_name
  LEFT JOIN pg_namespace AS namespace ON namespace.nspname = contract.schema_name
 ORDER BY contract.role_name, contract.schema_name;

WITH inspected_roles(role_name) AS (
    VALUES ('gymos_dev'::name), ('gymos_runtime'::name),
           ('gymos_platform_runtime'::name), ('gymos_app'::name),
           ('gymos_platform_admin'::name), ('gymos_security_definer'::name),
           ('gymos_migrator'::name), ('anon'::name),
           ('authenticated'::name), ('service_role'::name)
), privilege_names(privilege_name) AS (
    VALUES ('SELECT'::text), ('INSERT'::text), ('UPDATE'::text),
           ('DELETE'::text), ('TRUNCATE'::text), ('REFERENCES'::text),
           ('TRIGGER'::text)
)
SELECT inspected_roles.role_name,
       namespace.nspname AS schema_name,
       relation.relname AS table_name,
       privilege_names.privilege_name,
       has_table_privilege(roles.rolname, relation.oid, privilege_names.privilege_name) AS effective_privilege
  FROM inspected_roles
  JOIN pg_roles AS roles ON roles.rolname = inspected_roles.role_name
 CROSS JOIN pg_class AS relation
 JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
 CROSS JOIN privilege_names
 WHERE namespace.nspname = 'public'
   AND relation.relname IN (
       'alembic_version', 'gyms', 'users', 'gym_users', 'attendance',
       'audit_logs', 'expenses', 'member_memberships', 'members',
       'membership_plans', 'notifications', 'payments'
   )
   AND relation.relkind IN ('r', 'p')
 ORDER BY inspected_roles.role_name, relation.relname, privilege_names.privilege_name;

WITH inspected_tables(table_name) AS (
    VALUES ('alembic_version'::name), ('gyms'::name), ('users'::name),
           ('gym_users'::name), ('attendance'::name), ('audit_logs'::name),
           ('expenses'::name), ('member_memberships'::name), ('members'::name),
           ('membership_plans'::name), ('notifications'::name), ('payments'::name)
), inspected_privileges(privilege_name) AS (
    VALUES ('SELECT'::text), ('INSERT'::text), ('UPDATE'::text),
           ('DELETE'::text), ('TRUNCATE'::text), ('REFERENCES'::text), ('TRIGGER'::text)
), contract_roles(role_name) AS (
    VALUES ('gymos_app'::name), ('gymos_platform_admin'::name),
           ('gymos_runtime'::name), ('gymos_platform_runtime'::name),
           ('gymos_security_definer'::name), ('anon'::name), ('authenticated'::name)
), expected_privileges(role_name, table_name, privilege_name) AS (
    VALUES
      ('gymos_app'::name, 'gyms'::name, 'SELECT'::text),
      ('gymos_app'::name, 'gym_users'::name, 'SELECT'::text),
      ('gymos_app'::name, 'gym_users'::name, 'INSERT'::text),
      ('gymos_app'::name, 'gym_users'::name, 'UPDATE'::text),
      ('gymos_app'::name, 'attendance'::name, 'SELECT'::text),
      ('gymos_app'::name, 'attendance'::name, 'INSERT'::text),
      ('gymos_app'::name, 'attendance'::name, 'UPDATE'::text),
      ('gymos_app'::name, 'expenses'::name, 'SELECT'::text),
      ('gymos_app'::name, 'expenses'::name, 'INSERT'::text),
      ('gymos_app'::name, 'expenses'::name, 'UPDATE'::text),
      ('gymos_app'::name, 'member_memberships'::name, 'SELECT'::text),
      ('gymos_app'::name, 'member_memberships'::name, 'INSERT'::text),
      ('gymos_app'::name, 'member_memberships'::name, 'UPDATE'::text),
      ('gymos_app'::name, 'members'::name, 'SELECT'::text),
      ('gymos_app'::name, 'members'::name, 'INSERT'::text),
      ('gymos_app'::name, 'members'::name, 'UPDATE'::text),
      ('gymos_app'::name, 'membership_plans'::name, 'SELECT'::text),
      ('gymos_app'::name, 'membership_plans'::name, 'INSERT'::text),
      ('gymos_app'::name, 'membership_plans'::name, 'UPDATE'::text),
      ('gymos_app'::name, 'notifications'::name, 'SELECT'::text),
      ('gymos_app'::name, 'notifications'::name, 'INSERT'::text),
      ('gymos_app'::name, 'notifications'::name, 'UPDATE'::text),
      ('gymos_app'::name, 'payments'::name, 'SELECT'::text),
      ('gymos_app'::name, 'payments'::name, 'INSERT'::text),
      ('gymos_app'::name, 'payments'::name, 'UPDATE'::text),
      ('gymos_app'::name, 'audit_logs'::name, 'SELECT'::text),
      ('gymos_app'::name, 'audit_logs'::name, 'INSERT'::text),
      ('gymos_platform_admin'::name, 'gyms'::name, 'SELECT'::text),
      ('gymos_platform_admin'::name, 'gyms'::name, 'INSERT'::text),
      ('gymos_platform_admin'::name, 'gyms'::name, 'UPDATE'::text),
      ('gymos_platform_admin'::name, 'gym_users'::name, 'SELECT'::text),
      ('gymos_platform_admin'::name, 'gym_users'::name, 'INSERT'::text),
      ('gymos_security_definer'::name, 'gyms'::name, 'SELECT'::text),
      ('gymos_security_definer'::name, 'users'::name, 'SELECT'::text),
      ('gymos_security_definer'::name, 'gym_users'::name, 'SELECT'::text)
), comparisons AS (
    SELECT contract_roles.role_name,
           roles.oid IS NOT NULL AS role_present,
           inspected_tables.table_name,
           inspected_privileges.privilege_name,
           EXISTS (
               SELECT 1 FROM expected_privileges AS expected
                WHERE expected.role_name = contract_roles.role_name
                  AND expected.table_name = inspected_tables.table_name
                  AND expected.privilege_name = inspected_privileges.privilege_name
           ) AS expected_privilege,
           CASE WHEN roles.oid IS NULL OR relation.oid IS NULL THEN NULL
                ELSE has_table_privilege(roles.rolname, relation.oid, inspected_privileges.privilege_name)
           END AS actual_privilege
      FROM contract_roles
     CROSS JOIN inspected_tables
     CROSS JOIN inspected_privileges
      LEFT JOIN pg_roles AS roles ON roles.rolname = contract_roles.role_name
      LEFT JOIN pg_namespace AS namespace ON namespace.nspname = 'public'
      LEFT JOIN pg_class AS relation
        ON relation.relnamespace = namespace.oid
       AND relation.relname = inspected_tables.table_name
       AND relation.relkind IN ('r','p')
)
SELECT role_name,
       CASE WHEN bool_or(NOT role_present) THEN 'EXPECTED ROLE MISSING'
            WHEN count(*) FILTER (WHERE actual_privilege IS DISTINCT FROM expected_privilege) > 0
              THEN 'TABLE PRIVILEGE MISMATCH'
            ELSE 'MATCHES C3 TABLE PRIVILEGE CONTRACT'
       END AS contract_status,
       count(*) FILTER (WHERE actual_privilege IS DISTINCT FROM expected_privilege) AS mismatch_count,
       array_agg(
           table_name::text || '.' || privilege_name ||
           ' expected=' || expected_privilege::text ||
           ' actual=' || COALESCE(actual_privilege::text, 'NULL')
           ORDER BY table_name, privilege_name
       ) FILTER (WHERE actual_privilege IS DISTINCT FROM expected_privilege) AS mismatches
  FROM comparisons
 GROUP BY role_name
 ORDER BY role_name;

WITH checked_roles(role_name) AS (
    VALUES ('gymos_runtime'::name), ('gymos_platform_runtime'::name),
           ('gymos_app'::name), ('gymos_platform_admin'::name),
           ('gymos_security_definer'::name), ('anon'::name), ('authenticated'::name)
)
SELECT checked_roles.role_name,
       namespace.nspname AS schema_name,
       sequence.relname AS sequence_name,
       privilege_names.privilege_name,
       'C3 expects no effective sequence privileges for this role' AS expected_access,
       has_sequence_privilege(roles.rolname, sequence.oid, privilege_names.privilege_name) AS actual_access,
       'UNEXPECTED SEQUENCE PRIVILEGE' AS finding
  FROM checked_roles
  JOIN pg_roles AS roles ON roles.rolname = checked_roles.role_name
 CROSS JOIN pg_class AS sequence
  JOIN pg_namespace AS namespace ON namespace.oid = sequence.relnamespace
 CROSS JOIN (VALUES ('USAGE'::text), ('SELECT'::text), ('UPDATE'::text)) AS privilege_names(privilege_name)
 WHERE sequence.relkind = 'S'
   AND namespace.nspname <> 'information_schema'
   AND left(namespace.nspname, 3) <> 'pg_'
   AND has_sequence_privilege(roles.rolname, sequence.oid, privilege_names.privilege_name)
 ORDER BY checked_roles.role_name, namespace.nspname, sequence.relname,
          privilege_names.privilege_name;

SELECT namespace.nspname AS schema_name,
       procedure.proname AS function_name,
       pg_get_function_identity_arguments(procedure.oid) AS identity_arguments,
       owner.rolname AS function_owner,
       procedure.prosecdef AS is_security_definer,
       procedure.proconfig AS function_settings,
       CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE grantee.rolname::text END AS grantee,
       grantor.rolname AS grantor,
       acl.privilege_type,
       acl.is_grantable,
       CASE
         WHEN namespace.nspname = 'gymos_private'
          AND procedure.proname IN ('tenant_claim','platform_claim','registration_claim','lookup_login_account')
           THEN 'COMPARE WITH C3 SIGNED FUNCTION CONTRACT BELOW'
         ELSE 'UNKNOWN BY C3 SOURCE; REVIEW UNMODELED SECURITY DEFINER FUNCTION'
       END AS source_status
  FROM pg_proc AS procedure
  JOIN pg_namespace AS namespace ON namespace.oid = procedure.pronamespace
  LEFT JOIN pg_roles AS owner ON owner.oid = procedure.proowner
  CROSS JOIN LATERAL aclexplode(
      COALESCE(procedure.proacl, acldefault('f', procedure.proowner))
  ) AS acl
  LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
  LEFT JOIN pg_roles AS grantor ON grantor.oid = acl.grantor
 WHERE namespace.nspname <> 'information_schema'
   AND left(namespace.nspname, 3) <> 'pg_'
   AND procedure.prosecdef
 ORDER BY namespace.nspname, procedure.proname, identity_arguments, grantee;

WITH expected_security_functions(function_name, argument_types, app_execute, platform_execute) AS (
    VALUES
      ('tenant_claim'::name, 'text'::text, true, false),
      ('platform_claim'::name, 'text'::text, false, true),
      ('registration_claim'::name, 'text'::text, false, true),
      ('lookup_login_account'::name, 'text, text, integer, text, text'::text, false, true)
), actual_functions AS (
    SELECT expected.*,
           procedure.oid AS function_oid,
           procedure.proowner,
           procedure.prolang,
           procedure.prosecdef,
           procedure.provolatile,
           procedure.proconfig,
           procedure.prosrc,
           owner.rolname AS actual_owner,
           language.lanname AS language_name,
           app_role.oid AS app_role_oid,
           platform_role.oid AS platform_role_oid,
           runtime_login.oid AS runtime_login_oid,
           platform_login.oid AS platform_login_oid
      FROM expected_security_functions AS expected
      LEFT JOIN pg_namespace AS namespace ON namespace.nspname = 'gymos_private'
      LEFT JOIN pg_proc AS procedure
        ON procedure.pronamespace = namespace.oid
       AND procedure.proname = expected.function_name
       AND oidvectortypes(procedure.proargtypes) = expected.argument_types
      LEFT JOIN pg_roles AS owner ON owner.oid = procedure.proowner
      LEFT JOIN pg_language AS language ON language.oid = procedure.prolang
      LEFT JOIN pg_roles AS app_role ON app_role.rolname = 'gymos_app'
      LEFT JOIN pg_roles AS platform_role ON platform_role.rolname = 'gymos_platform_admin'
      LEFT JOIN pg_roles AS runtime_login ON runtime_login.rolname = 'gymos_runtime'
      LEFT JOIN pg_roles AS platform_login ON platform_login.rolname = 'gymos_platform_runtime'
)
SELECT function_name,
       argument_types,
       actual_owner,
       language_name,
       prosecdef AS is_security_definer,
       provolatile AS volatility_code,
       proconfig AS function_settings,
       CASE WHEN function_oid IS NULL THEN false
            ELSE proconfig @> ARRAY['search_path=pg_catalog, pg_temp']::text[]
       END AS safe_search_path,
       CASE WHEN function_oid IS NULL THEN false
            ELSE position('execute' IN lower(prosrc)) = 0
       END AS no_dynamic_execute_token,
       CASE function_name
         WHEN 'tenant_claim' THEN COALESCE(
              prosrc ILIKE '%tenant-v1|%'
              AND prosrc ILIKE '%current_setting%app.current_gym_id%'
              AND prosrc ILIKE '%pg_current_xact_id_if_assigned%'
              AND prosrc ILIKE '%hmac%', false)
         WHEN 'platform_claim' THEN COALESCE(
              prosrc ILIKE '%platform-v1|%'
              AND prosrc ILIKE '%app.platform_user_id%'
              AND prosrc ILIKE '%pg_current_xact_id_if_assigned%'
              AND prosrc ILIKE '%hmac%', false)
         WHEN 'registration_claim' THEN COALESCE(
              prosrc ILIKE '%platform-registration-v1|%'
              AND prosrc ILIKE '%app.platform_registration%'
              AND prosrc ILIKE '%app.registration_gym_id%'
              AND prosrc ILIKE '%app.registration_user_id%'
              AND prosrc ILIKE '%hmac%', false)
         WHEN 'lookup_login_account' THEN COALESCE(
              prosrc ILIKE '%auth-v1|%'
              AND prosrc ILIKE '%u.hashed_password%'
              AND prosrc ILIKE '%where lower(u.email) = v_email%'
              AND prosrc ILIKE '%limit 1%', false)
         ELSE false
       END AS source_shape_matches_without_returning_source,
       CASE WHEN function_oid IS NULL THEN NULL ELSE owner.rolname = 'gymos_security_definer' END AS expected_owner_matches,
       CASE WHEN function_oid IS NULL THEN NULL ELSE language_name = 'plpgsql' END AS expected_language_matches,
       CASE WHEN function_oid IS NULL THEN NULL ELSE prosecdef AND provolatile = 's' END AS expected_execution_mode_matches,
       CASE WHEN function_oid IS NULL THEN NULL
            ELSE EXISTS (
                SELECT 1 FROM aclexplode(
                    COALESCE(procedure.proacl, acldefault('f', procedure.proowner))
                ) AS function_acl
                WHERE function_acl.grantee = 0
                  AND function_acl.privilege_type = 'EXECUTE'
            )
       END AS public_execute_present,
       CASE WHEN function_oid IS NULL OR app_role_oid IS NULL THEN NULL
            ELSE has_function_privilege('gymos_app', function_oid, 'EXECUTE')
       END AS gymos_app_execute,
       CASE WHEN function_oid IS NULL OR platform_role_oid IS NULL THEN NULL
            ELSE has_function_privilege('gymos_platform_admin', function_oid, 'EXECUTE')
       END AS gymos_platform_admin_execute,
       CASE WHEN function_oid IS NULL OR runtime_login_oid IS NULL THEN NULL
            ELSE has_function_privilege('gymos_runtime', function_oid, 'EXECUTE')
       END AS gymos_runtime_login_execute,
       CASE WHEN function_oid IS NULL OR platform_login_oid IS NULL THEN NULL
            ELSE has_function_privilege('gymos_platform_runtime', function_oid, 'EXECUTE')
       END AS gymos_platform_runtime_login_execute,
       app_execute AS expected_app_execute,
       platform_execute AS expected_platform_execute,
       CASE
         WHEN function_oid IS NULL THEN 'EXPECTED SECURITY FUNCTION MISSING'
         WHEN app_role_oid IS NULL OR platform_role_oid IS NULL
           OR runtime_login_oid IS NULL OR platform_login_oid IS NULL THEN 'EXPECTED APPLICATION ROLE MISSING'
         WHEN owner.rolname IS DISTINCT FROM 'gymos_security_definer'
           OR language_name IS DISTINCT FROM 'plpgsql'
           OR NOT (prosecdef AND provolatile = 's')
           OR NOT (proconfig @> ARRAY['search_path=pg_catalog, pg_temp']::text[])
           OR NOT (position('execute' IN lower(prosrc)) = 0)
           OR EXISTS (
                SELECT 1 FROM aclexplode(
                    COALESCE(procedure.proacl, acldefault('f', procedure.proowner))
                ) AS function_acl
                WHERE function_acl.grantee = 0
                  AND function_acl.privilege_type = 'EXECUTE'
           )
           OR has_function_privilege('gymos_app', function_oid, 'EXECUTE') IS DISTINCT FROM app_execute
           OR has_function_privilege('gymos_platform_admin', function_oid, 'EXECUTE') IS DISTINCT FROM platform_execute
           OR has_function_privilege('gymos_runtime', function_oid, 'EXECUTE')
           OR has_function_privilege('gymos_platform_runtime', function_oid, 'EXECUTE')
           OR NOT (CASE function_name
                WHEN 'tenant_claim' THEN COALESCE(
                     prosrc ILIKE '%tenant-v1|%'
                     AND prosrc ILIKE '%current_setting%app.current_gym_id%'
                     AND prosrc ILIKE '%pg_current_xact_id_if_assigned%'
                     AND prosrc ILIKE '%hmac%', false)
                WHEN 'platform_claim' THEN COALESCE(
                     prosrc ILIKE '%platform-v1|%'
                     AND prosrc ILIKE '%app.platform_user_id%'
                     AND prosrc ILIKE '%pg_current_xact_id_if_assigned%'
                     AND prosrc ILIKE '%hmac%', false)
                WHEN 'registration_claim' THEN COALESCE(
                     prosrc ILIKE '%platform-registration-v1|%'
                     AND prosrc ILIKE '%app.platform_registration%'
                     AND prosrc ILIKE '%app.registration_gym_id%'
                     AND prosrc ILIKE '%app.registration_user_id%'
                     AND prosrc ILIKE '%hmac%', false)
                WHEN 'lookup_login_account' THEN COALESCE(
                     prosrc ILIKE '%auth-v1|%'
                     AND prosrc ILIKE '%u.hashed_password%'
                     AND prosrc ILIKE '%where lower(u.email) = v_email%'
                     AND prosrc ILIKE '%limit 1%', false)
                ELSE false
              END) THEN 'SECURITY FUNCTION CONTRACT MISMATCH'
         ELSE 'MATCHES SOURCE-DERIVED CONTRACT; FUNCTION SOURCE NOT OUTPUT'
       END AS function_status
  FROM actual_functions
  LEFT JOIN pg_proc AS procedure ON procedure.oid = function_oid
  LEFT JOIN pg_roles AS owner ON owner.oid = proowner
  LEFT JOIN pg_language AS language ON language.oid = prolang
 ORDER BY function_name;

WITH guarded_roles(role_name) AS (
    VALUES ('gymos_runtime'::name), ('gymos_platform_runtime'::name),
           ('gymos_app'::name), ('gymos_platform_admin'::name),
           ('gymos_security_definer'::name)
)
SELECT 'database' AS object_type,
       database.datname AS object_name,
       owner.rolname AS owner_role
  FROM pg_database AS database
  JOIN pg_roles AS owner ON owner.oid = database.datdba
 WHERE owner.rolname IN (SELECT role_name FROM guarded_roles)
UNION ALL
SELECT 'schema', namespace.nspname, owner.rolname
  FROM pg_namespace AS namespace
  JOIN pg_roles AS owner ON owner.oid = namespace.nspowner
 WHERE namespace.nspname <> 'information_schema'
   AND left(namespace.nspname, 3) <> 'pg_'
   AND owner.rolname IN (SELECT role_name FROM guarded_roles)
UNION ALL
SELECT 'relation', namespace.nspname || '.' || relation.relname, owner.rolname
  FROM pg_class AS relation
  JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
  JOIN pg_roles AS owner ON owner.oid = relation.relowner
 WHERE namespace.nspname <> 'information_schema'
   AND left(namespace.nspname, 3) <> 'pg_'
   AND owner.rolname IN (SELECT role_name FROM guarded_roles)
UNION ALL
SELECT 'function', namespace.nspname || '.' || procedure.proname, owner.rolname
  FROM pg_proc AS procedure
  JOIN pg_namespace AS namespace ON namespace.oid = procedure.pronamespace
  JOIN pg_roles AS owner ON owner.oid = procedure.proowner
 WHERE namespace.nspname <> 'information_schema'
   AND left(namespace.nspname, 3) <> 'pg_'
   AND owner.rolname IN (SELECT role_name FROM guarded_roles)
 ORDER BY object_type, object_name;

WITH expected_owner_contract(object_type, schema_name, object_name, identity_arguments, expected_owner, owner_basis) AS (
    VALUES
      ('schema'::text, 'gymos_private'::name, NULL::name, NULL::text,
       'gymos_security_definer'::name, 'C3 creates schema AUTHORIZATION gymos_security_definer'),
      ('table'::text, 'gymos_private'::name, 'security_keys'::name, NULL::text,
       'gymos_security_definer'::name, 'C3 explicitly changes table owner'),
      ('function'::text, 'gymos_private'::name, 'tenant_claim'::name, 'text'::text,
       'gymos_security_definer'::name, 'C3 explicitly changes function owner'),
      ('function'::text, 'gymos_private'::name, 'platform_claim'::name, 'text'::text,
       'gymos_security_definer'::name, 'C3 explicitly changes function owner'),
      ('function'::text, 'gymos_private'::name, 'registration_claim'::name, 'text'::text,
       'gymos_security_definer'::name, 'C3 explicitly changes function owner'),
      ('function'::text, 'gymos_private'::name, 'lookup_login_account'::name,
       'text, text, integer, text, text'::text,
       'gymos_security_definer'::name, 'C3 explicitly changes function owner')
), observed_owner_contract AS (
    SELECT 'schema'::text AS object_type,
           namespace.nspname AS schema_name,
           NULL::name AS object_name,
           NULL::text AS identity_arguments,
           owner.rolname AS actual_owner
      FROM pg_namespace AS namespace
      JOIN pg_roles AS owner ON owner.oid = namespace.nspowner
     WHERE namespace.nspname = 'gymos_private'
    UNION ALL
    SELECT 'table', namespace.nspname, relation.relname, NULL::text, owner.rolname
      FROM pg_class AS relation
      JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
      JOIN pg_roles AS owner ON owner.oid = relation.relowner
     WHERE namespace.nspname = 'gymos_private' AND relation.relname = 'security_keys'
    UNION ALL
    SELECT 'function', namespace.nspname, procedure.proname,
           oidvectortypes(procedure.proargtypes), owner.rolname
      FROM pg_proc AS procedure
      JOIN pg_namespace AS namespace ON namespace.oid = procedure.pronamespace
      JOIN pg_roles AS owner ON owner.oid = procedure.proowner
     WHERE namespace.nspname = 'gymos_private'
       AND procedure.proname IN ('tenant_claim','platform_claim','registration_claim','lookup_login_account')
)
SELECT expected.object_type,
       expected.schema_name,
       expected.object_name,
       expected.identity_arguments,
       expected.expected_owner,
       observed.actual_owner,
       expected.owner_basis,
       CASE WHEN observed.actual_owner IS NULL THEN 'EXPECTED OBJECT MISSING'
            WHEN observed.actual_owner = expected.expected_owner THEN 'MATCHES C3 OWNER'
            ELSE 'OWNER MISMATCH'
       END AS owner_status
  FROM expected_owner_contract AS expected
  LEFT JOIN observed_owner_contract AS observed
    ON observed.object_type = expected.object_type
   AND observed.schema_name = expected.schema_name
   AND observed.object_name IS NOT DISTINCT FROM expected.object_name
   AND observed.identity_arguments IS NOT DISTINCT FROM expected.identity_arguments
 ORDER BY expected.object_type, expected.schema_name, expected.object_name;

WITH protected_tables(table_name) AS (
    VALUES ('alembic_version'::name), ('gyms'::name), ('users'::name),
           ('gym_users'::name), ('attendance'::name), ('audit_logs'::name),
           ('expenses'::name), ('member_memberships'::name), ('members'::name),
           ('membership_plans'::name), ('notifications'::name), ('payments'::name)
)
SELECT protected.table_name,
       owner.rolname AS actual_owner,
       'C3 requires owner not be gymos_app, runtime login, platform group/login, or security helper; exact owner UNKNOWN' AS source_contract,
       CASE WHEN owner.rolname IN (
                    'gymos_app', 'gymos_runtime', 'gymos_platform_admin',
                    'gymos_platform_runtime', 'gymos_security_definer'
                ) THEN 'FORBIDDEN C3 OWNER'
            WHEN relation.oid IS NULL THEN 'TABLE MISSING'
            ELSE 'NOT A C3-FORBIDDEN OWNER; EXACT OWNER UNKNOWN'
       END AS owner_status
  FROM protected_tables AS protected
  LEFT JOIN pg_namespace AS namespace ON namespace.nspname = 'public'
  LEFT JOIN pg_class AS relation
    ON relation.relnamespace = namespace.oid
   AND relation.relname = protected.table_name
   AND relation.relkind IN ('r','p')
  LEFT JOIN pg_roles AS owner ON owner.oid = relation.relowner
 ORDER BY protected.table_name;

SELECT current_database() AS object_name,
       owner.rolname AS actual_owner,
       'Database owner is not established by C3 source' AS expected_owner,
       'UNKNOWN BY SOURCE' AS owner_status
  FROM pg_database AS database
  JOIN pg_roles AS owner ON owner.oid = database.datdba
 WHERE database.datname = current_database()
UNION ALL
SELECT namespace.nspname,
       owner.rolname,
       'Public schema owner is not established by C3 source',
       'UNKNOWN BY SOURCE'
  FROM pg_namespace AS namespace
  JOIN pg_roles AS owner ON owner.oid = namespace.nspowner
 WHERE namespace.nspname = 'public'
UNION ALL
SELECT namespace.nspname || '.' || relation.relname,
       owner.rolname,
       'Sequence ownership is not established by C3 source',
       'UNKNOWN BY SOURCE'
  FROM pg_class AS relation
  JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
  JOIN pg_roles AS owner ON owner.oid = relation.relowner
 WHERE relation.relkind = 'S'
   AND namespace.nspname <> 'information_schema'
   AND left(namespace.nspname, 3) <> 'pg_'
 ORDER BY object_name;

SELECT object_type,
       object_name,
       owner_role,
       'Unexpected additional ownership by the SECURITY DEFINER helper' AS owner_status
  FROM (
      SELECT 'schema'::text AS object_type, namespace.nspname AS object_name, owner.rolname AS owner_role
        FROM pg_namespace AS namespace
        JOIN pg_roles AS owner ON owner.oid = namespace.nspowner
       WHERE owner.rolname = 'gymos_security_definer'
         AND namespace.nspname <> 'gymos_private'
      UNION ALL
      SELECT 'relation', namespace.nspname || '.' || relation.relname, owner.rolname
        FROM pg_class AS relation
        JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
        JOIN pg_roles AS owner ON owner.oid = relation.relowner
       WHERE owner.rolname = 'gymos_security_definer'
         AND relation.relkind IN ('r','p','S','v','m','f')
         AND NOT (namespace.nspname = 'gymos_private' AND relation.relname = 'security_keys')
      UNION ALL
      SELECT 'function', namespace.nspname || '.' || procedure.proname || '(' || pg_get_function_identity_arguments(procedure.oid) || ')', owner.rolname
        FROM pg_proc AS procedure
        JOIN pg_namespace AS namespace ON namespace.oid = procedure.pronamespace
        JOIN pg_roles AS owner ON owner.oid = procedure.proowner
       WHERE owner.rolname = 'gymos_security_definer'
         AND NOT (
             namespace.nspname = 'gymos_private'
             AND ((procedure.proname IN ('tenant_claim','platform_claim','registration_claim')
                   AND oidvectortypes(procedure.proargtypes) = 'text')
                  OR (procedure.proname = 'lookup_login_account'
                      AND oidvectortypes(procedure.proargtypes) = 'text, text, integer, text, text'))
         )
  ) AS helper_owned_objects
 ORDER BY object_type, object_name;

SELECT owner.rolname AS default_acl_owner,
       namespace.nspname AS schema_name,
       default_acl.defaclobjtype AS object_type,
       CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE grantee.rolname::text END AS grantee,
       acl.privilege_type,
       acl.is_grantable,
       'UNKNOWN BY C3 SOURCE; DEFAULT PRIVILEGES ARE NOT NORMALIZED HERE' AS source_status
  FROM pg_default_acl AS default_acl
  CROSS JOIN LATERAL aclexplode(default_acl.defaclacl) AS acl
  JOIN pg_roles AS owner ON owner.oid = default_acl.defaclrole
  LEFT JOIN pg_namespace AS namespace ON namespace.oid = default_acl.defaclnamespace
  LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
 WHERE acl.grantee = 0
    OR grantee.rolname IN (
       'anon', 'authenticated', 'service_role', 'gymos_runtime',
       'gymos_platform_runtime', 'gymos_app', 'gymos_platform_admin',
       'gymos_security_definer'
   );

SELECT namespace.nspname AS schema_name,
       relation.relname AS table_name,
       owner.rolname AS table_owner,
       relation.relrowsecurity AS rls_enabled,
       relation.relforcerowsecurity AS rls_forced,
       acl.privilege_type,
       CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE grantee.rolname::text END AS grantee,
       acl.is_grantable
  FROM pg_class AS relation
  JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
  JOIN pg_roles AS owner ON owner.oid = relation.relowner
  LEFT JOIN LATERAL aclexplode(
      COALESCE(relation.relacl, acldefault('r', relation.relowner))
  ) AS acl ON true
  LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
 WHERE namespace.nspname = 'gymos_private'
   AND relation.relname = 'security_keys'
 ORDER BY acl.privilege_type, grantee;

SELECT policy.schemaname AS schema_name,
       policy.tablename AS table_name,
       policy.policyname AS policy_name,
       policy.permissive AS policy_mode,
       policy.cmd AS command,
       policy.roles AS target_roles,
       policy.qual AS using_expression,
       policy.with_check AS check_expression
  FROM pg_policies AS policy
 WHERE policy.schemaname = 'public'
   AND policy.tablename IN (
       'alembic_version', 'gyms', 'users', 'gym_users', 'attendance',
       'audit_logs', 'expenses', 'member_memberships', 'members',
       'membership_plans', 'notifications', 'payments'
   )
 ORDER BY policy.tablename, policy.policyname;

WITH tenant_tables(table_name, allow_update) AS (
    VALUES ('attendance'::text, true), ('audit_logs'::text, false),
           ('expenses'::text, true), ('member_memberships'::text, true),
           ('members'::text, true), ('membership_plans'::text, true),
           ('notifications'::text, true), ('payments'::text, true)
), expected_policies(table_name, policy_name, command, mode, target_roles, expression_class) AS (
    SELECT table_name, table_name || '_gym_guard', 'ALL', 'RESTRICTIVE', ARRAY['public']::name[], 'tenant_guard'
      FROM tenant_tables
    UNION ALL
    SELECT table_name, table_name || '_app_select', 'SELECT', 'PERMISSIVE', ARRAY['gymos_app']::name[], 'true_select'
      FROM tenant_tables
    UNION ALL
    SELECT table_name, table_name || '_app_insert', 'INSERT', 'PERMISSIVE', ARRAY['gymos_app']::name[], 'true_insert'
      FROM tenant_tables
    UNION ALL
    SELECT table_name, table_name || '_app_update', 'UPDATE', 'PERMISSIVE', ARRAY['gymos_app']::name[], 'true_update'
      FROM tenant_tables WHERE allow_update
    UNION ALL
    SELECT * FROM (VALUES
      ('gyms','gyms_gym_guard','ALL','RESTRICTIVE',ARRAY['gymos_app']::name[],'gym_guard_id'),
      ('gyms','gyms_app_select','SELECT','PERMISSIVE',ARRAY['gymos_app']::name[],'true_select'),
      ('gyms','gyms_app_update','UPDATE','PERMISSIVE',ARRAY['gymos_app']::name[],'true_update'),
      ('gyms','gyms_platform_select','SELECT','PERMISSIVE',ARRAY['gymos_platform_admin']::name[],'gyms_platform_select'),
      ('gyms','gyms_platform_insert','INSERT','PERMISSIVE',ARRAY['gymos_platform_admin']::name[],'gyms_platform_insert'),
      ('gyms','gyms_platform_update','UPDATE','PERMISSIVE',ARRAY['gymos_platform_admin']::name[],'platform_update'),
      ('gym_users','gym_users_gym_guard','ALL','RESTRICTIVE',ARRAY['gymos_app']::name[],'gym_guard_gym_id'),
      ('gym_users','gym_users_app_select','SELECT','PERMISSIVE',ARRAY['gymos_app']::name[],'true_select'),
      ('gym_users','gym_users_app_insert','INSERT','PERMISSIVE',ARRAY['gymos_app']::name[],'true_insert'),
      ('gym_users','gym_users_app_update','UPDATE','PERMISSIVE',ARRAY['gymos_app']::name[],'true_update'),
      ('gym_users','gym_users_app_insert_role_guard','INSERT','RESTRICTIVE',ARRAY['gymos_app']::name[],'role_guard_insert'),
      ('gym_users','gym_users_app_update_role_guard','UPDATE','RESTRICTIVE',ARRAY['gymos_app']::name[],'role_guard_update'),
      ('gym_users','gym_users_platform_select','SELECT','PERMISSIVE',ARRAY['gymos_platform_admin']::name[],'gym_users_platform_select'),
      ('gym_users','gym_users_platform_insert','INSERT','PERMISSIVE',ARRAY['gymos_platform_admin']::name[],'gym_users_platform_insert'),
      ('users','users_gym_select_guard','SELECT','RESTRICTIVE',ARRAY['gymos_app']::name[],'users_gym_select'),
      ('users','users_gym_insert_guard','INSERT','RESTRICTIVE',ARRAY['gymos_app']::name[],'users_gym_insert'),
      ('users','users_gym_update_guard','UPDATE','RESTRICTIVE',ARRAY['gymos_app']::name[],'users_gym_update'),
      ('users','users_platform_select_guard','SELECT','RESTRICTIVE',ARRAY['gymos_platform_admin']::name[],'users_platform_select_guard'),
      ('users','users_platform_insert','INSERT','PERMISSIVE',ARRAY['gymos_platform_admin']::name[],'users_platform_insert'),
      ('users','users_platform_select','SELECT','PERMISSIVE',ARRAY['gymos_platform_admin']::name[],'true_select'),
      ('users','users_app_select','SELECT','PERMISSIVE',ARRAY['gymos_app']::name[],'true_select'),
      ('users','users_app_insert','INSERT','PERMISSIVE',ARRAY['gymos_app']::name[],'true_insert'),
      ('users','users_app_update','UPDATE','PERMISSIVE',ARRAY['gymos_app']::name[],'true_update')
    ) AS core(table_name, policy_name, command, mode, target_roles, expression_class)
), actual_policies AS (
    SELECT * FROM pg_policies
     WHERE schemaname = 'public'
       AND tablename IN (
           'alembic_version', 'gyms', 'users', 'gym_users', 'attendance', 'audit_logs',
           'expenses', 'member_memberships', 'members', 'membership_plans', 'notifications', 'payments'
       )
), policy_comparison AS (
    SELECT expected.table_name AS expected_table,
           expected.policy_name AS expected_name,
           expected.command AS expected_command,
           expected.mode AS expected_mode,
           expected.target_roles AS expected_roles,
           expected.expression_class,
           actual.tablename AS actual_table,
           actual.policyname AS actual_name,
           actual.cmd AS actual_command,
           actual.permissive AS actual_mode,
           actual.roles AS actual_roles,
           actual.qual AS using_expression,
           actual.with_check AS check_expression,
           actual.policyname IS NOT NULL AS policy_present,
           CASE expected.expression_class
             WHEN 'tenant_guard' THEN
               COALESCE(actual.qual ILIKE '%tenant_claim%', false)
               AND COALESCE(actual.with_check ILIKE '%tenant_claim%', false)
               AND COALESCE(actual.qual ILIKE '%gym_id%' OR actual.tablename = 'gyms' AND actual.qual ILIKE '%id =%', false)
               AND COALESCE(actual.with_check ILIKE '%gym_id%' OR actual.tablename = 'gyms' AND actual.with_check ILIKE '%id =%', false)
               AND COALESCE(actual.qual !~* '(^|[[:space:]])OR([[:space:]]|$)', false)
               AND COALESCE(actual.with_check !~* '(^|[[:space:]])OR([[:space:]]|$)', false)
             WHEN 'gym_guard_id' THEN
               COALESCE(actual.qual ILIKE '%tenant_claim%' AND actual.with_check ILIKE '%tenant_claim%', false)
               AND COALESCE(actual.qual ILIKE '%id =%' AND actual.with_check ILIKE '%id =%', false)
             WHEN 'gym_guard_gym_id' THEN
               COALESCE(actual.qual ILIKE '%tenant_claim%' AND actual.with_check ILIKE '%tenant_claim%', false)
               AND COALESCE(actual.qual ILIKE '%gym_id%' AND actual.with_check ILIKE '%gym_id%', false)
             WHEN 'true_select' THEN COALESCE(actual.qual = 'true' AND actual.with_check IS NULL, false)
             WHEN 'true_insert' THEN COALESCE(actual.qual IS NULL AND actual.with_check = 'true', false)
             WHEN 'true_update' THEN COALESCE(actual.qual = 'true' AND actual.with_check = 'true', false)
             WHEN 'gyms_platform_select' THEN
                COALESCE(actual.qual ILIKE '%platform_claim%user_id%'
                  AND actual.qual ILIKE '%is_active = true%'
                  AND actual.qual ILIKE '%is_super_admin = true%'
                  AND actual.qual ILIKE '%registration_claim%gym_id%'
                  AND actual.with_check IS NULL, false)
             WHEN 'gyms_platform_insert' THEN
               COALESCE(actual.qual IS NULL AND actual.with_check ILIKE '%app.platform_registration%' AND actual.with_check ILIKE '%registration_claim%gym_id%', false)
             WHEN 'platform_update' THEN
                COALESCE(actual.qual ILIKE '%platform_claim%user_id%'
                  AND actual.qual ILIKE '%is_active = true%'
                  AND actual.qual ILIKE '%is_super_admin = true%'
                  AND actual.with_check ILIKE '%platform_claim%user_id%'
                  AND actual.with_check ILIKE '%is_active = true%'
                  AND actual.with_check ILIKE '%is_super_admin = true%', false)
             WHEN 'role_guard_insert' THEN
                COALESCE(actual.qual IS NULL
                  AND actual.with_check ILIKE '%tenant_claim%user_role%'
                  AND actual.with_check ILIKE '%owner%'
                  AND actual.with_check ILIKE '%manager%'
                  AND actual.with_check ILIKE '%receptionist%'
                  AND actual.with_check NOT ILIKE '%ARRAY%owner%'
                  AND actual.with_check NOT ILIKE '%ARRAY%super_admin%', false)
             WHEN 'role_guard_update' THEN
                COALESCE(actual.qual ILIKE '%tenant_claim%user_role%'
                  AND actual.qual ILIKE '%owner%'
                  AND actual.qual ILIKE '%manager%'
                  AND actual.qual ILIKE '%receptionist%'
                  AND actual.qual NOT ILIKE '%ARRAY%owner%'
                  AND actual.qual NOT ILIKE '%ARRAY%super_admin%'
                  AND actual.with_check ILIKE '%tenant_claim%user_role%'
                  AND actual.with_check ILIKE '%owner%'
                  AND actual.with_check ILIKE '%manager%'
                  AND actual.with_check ILIKE '%receptionist%'
                  AND actual.with_check NOT ILIKE '%ARRAY%owner%'
                  AND actual.with_check NOT ILIKE '%ARRAY%super_admin%', false)
             WHEN 'gym_users_platform_select' THEN
                COALESCE(actual.qual ILIKE '%platform_claim%user_id%'
                  AND actual.qual ILIKE '%is_active = true%'
                  AND actual.qual ILIKE '%is_super_admin = true%'
                  AND actual.qual ILIKE '%registration_claim%user_id%'
                  AND actual.qual ILIKE '%registration_claim%gym_id%'
                  AND actual.with_check IS NULL, false)
             WHEN 'gym_users_platform_insert' THEN
               COALESCE(actual.qual IS NULL AND actual.with_check ILIKE '%app.platform_registration%' AND actual.with_check ILIKE '%owner%' AND actual.with_check ILIKE '%registration_claim%gym_id%' AND actual.with_check ILIKE '%registration_claim%user_id%', false)
             WHEN 'users_gym_select' THEN
               COALESCE(actual.qual ILIKE '%tenant_claim%user_id%' AND actual.qual ILIKE '%tenant_claim%creating_user_id%' AND actual.qual ILIKE '%tenant_claim%gym_id%' AND actual.with_check IS NULL, false)
             WHEN 'users_gym_insert' THEN
                COALESCE(actual.qual IS NULL
                  AND actual.with_check ILIKE '%tenant_claim%creating_user_id%'
                  AND actual.with_check ILIKE '%is_super_admin = false%', false)
             WHEN 'users_gym_update' THEN
                COALESCE(actual.qual ILIKE '%tenant_claim%user_id%'
                  AND actual.qual ILIKE '%tenant_claim%gym_id%'
                  AND actual.qual ILIKE '%is_super_admin = false%'
                  AND actual.qual !~* '(^|[[:space:]])OR([[:space:]]|$)'
                  AND actual.with_check ILIKE '%tenant_claim%user_id%'
                  AND actual.with_check ILIKE '%tenant_claim%gym_id%'
                  AND actual.with_check ILIKE '%is_super_admin = false%'
                  AND actual.with_check !~* '(^|[[:space:]])OR([[:space:]]|$)', false)
             WHEN 'users_platform_select_guard' THEN
                COALESCE(actual.qual ILIKE '%platform_claim%user_id%'
                  AND actual.qual ILIKE '%registration_claim%user_id%'
                  AND actual.qual ILIKE '%is_active = true%'
                  AND actual.qual ILIKE '%is_super_admin = true%'
                  AND actual.with_check IS NULL, false)
             WHEN 'users_platform_insert' THEN
                COALESCE(actual.qual IS NULL
                  AND actual.with_check ILIKE '%app.platform_registration%'
                  AND actual.with_check ILIKE '%is_super_admin = false%'
                  AND actual.with_check ILIKE '%registration_claim%user_id%', false)
             ELSE false
           END AS expression_shape_matches
      FROM expected_policies AS expected
      FULL OUTER JOIN actual_policies AS actual
        ON actual.tablename = expected.table_name
       AND actual.policyname = expected.policy_name
)
SELECT COALESCE(expected_table, actual_table) AS table_name,
       COALESCE(expected_name, actual_name) AS policy_name,
       expected_command, actual_command,
       expected_mode, actual_mode,
       expected_roles, actual_roles,
       using_expression, check_expression,
       CASE
         WHEN expected_name IS NULL THEN 'UNEXPECTED POLICY'
         WHEN actual_name IS NULL THEN 'MISSING POLICY'
         WHEN actual_command IS DISTINCT FROM expected_command
           OR actual_mode IS DISTINCT FROM expected_mode
           OR actual_roles IS DISTINCT FROM expected_roles THEN 'POLICY METADATA MISMATCH'
         WHEN NOT expression_shape_matches THEN 'POLICY EXPRESSION MISMATCH'
         ELSE 'C3 POLICY SHAPE MATCH'
       END AS policy_status
  FROM policy_comparison
 ORDER BY table_name, policy_name;

SELECT extension.extname,
       extension.extversion,
       namespace.nspname AS extension_schema,
       procedure.proname AS function_name,
       oidvectortypes(procedure.proargtypes) AS argument_types,
       pg_get_function_result(procedure.oid) AS result_type,
       security_role.oid IS NOT NULL AS security_role_present,
       CASE WHEN security_role.oid IS NULL THEN NULL
            ELSE has_schema_privilege(security_role.rolname, namespace.oid, 'USAGE')
       END AS helper_schema_usage,
       CASE WHEN security_role.oid IS NULL OR procedure.oid IS NULL THEN NULL
            ELSE has_function_privilege(security_role.rolname, procedure.oid, 'EXECUTE')
       END AS helper_hmac_execute,
       CASE WHEN security_role.oid IS NULL OR procedure.oid IS NULL THEN 'MISSING ROLE OR HMAC FUNCTION'
            WHEN has_schema_privilege(security_role.rolname, namespace.oid, 'USAGE')
             AND has_function_privilege(security_role.rolname, procedure.oid, 'EXECUTE') THEN 'MATCHES C3 HMAC ACCESS'
            ELSE 'C3 HMAC ACCESS MISMATCH'
       END AS helper_access_status
  FROM pg_extension AS extension
  JOIN pg_namespace AS namespace ON namespace.oid = extension.extnamespace
  LEFT JOIN pg_roles AS security_role ON security_role.rolname = 'gymos_security_definer'
  LEFT JOIN pg_proc AS procedure
    ON procedure.pronamespace = namespace.oid
   AND procedure.proname = 'hmac'
   AND oidvectortypes(procedure.proargtypes) = 'bytea, bytea, text'
   AND procedure.pronargs = 3
 WHERE extension.extname = 'pgcrypto';

WITH expected_constraints(
    schema_name, table_name, constraint_name, constraint_type,
    local_columns, target_schema, target_table, target_columns, check_expression
) AS (
    VALUES
      ('public'::name, 'gym_users'::name, 'uq_gym_user'::name, 'u'::char,
       ARRAY['gym_id','user_id']::text[], NULL::name, NULL::name, NULL::text[], NULL::text),
      ('public'::name, 'members'::name, 'uq_members_gym_id_id'::name, 'u'::char,
       ARRAY['gym_id','id']::text[], NULL::name, NULL::name, NULL::text[], NULL::text),
      ('public'::name, 'membership_plans'::name, 'uq_membership_plans_gym_id_id'::name, 'u'::char,
       ARRAY['gym_id','id']::text[], NULL::name, NULL::name, NULL::text[], NULL::text),
      ('public'::name, 'member_memberships'::name, 'uq_member_memberships_gym_id_id'::name, 'u'::char,
       ARRAY['gym_id','id']::text[], NULL::name, NULL::name, NULL::text[], NULL::text),
      ('public'::name, 'member_memberships'::name, 'uq_member_memberships_gym_member_id'::name, 'u'::char,
       ARRAY['gym_id','member_id','id']::text[], NULL::name, NULL::name, NULL::text[], NULL::text),
      ('public'::name, 'member_memberships'::name, 'fk_member_memberships_gym_member'::name, 'f'::char,
       ARRAY['gym_id','member_id']::text[], 'public'::name, 'members'::name, ARRAY['gym_id','id']::text[], NULL::text),
      ('public'::name, 'member_memberships'::name, 'fk_member_memberships_gym_plan'::name, 'f'::char,
       ARRAY['gym_id','plan_id']::text[], 'public'::name, 'membership_plans'::name, ARRAY['gym_id','id']::text[], NULL::text),
      ('public'::name, 'payments'::name, 'fk_payments_gym_member'::name, 'f'::char,
       ARRAY['gym_id','member_id']::text[], 'public'::name, 'members'::name, ARRAY['gym_id','id']::text[], NULL::text),
      ('public'::name, 'payments'::name, 'fk_payments_gym_membership'::name, 'f'::char,
       ARRAY['gym_id','member_id','membership_id']::text[], 'public'::name, 'member_memberships'::name, ARRAY['gym_id','member_id','id']::text[], NULL::text),
      ('public'::name, 'attendance'::name, 'fk_attendance_gym_member'::name, 'f'::char,
       ARRAY['gym_id','member_id']::text[], 'public'::name, 'members'::name, ARRAY['gym_id','id']::text[], NULL::text),
      ('public'::name, 'expenses'::name, 'fk_expenses_gym_created_by'::name, 'f'::char,
       ARRAY['gym_id','created_by']::text[], 'public'::name, 'gym_users'::name, ARRAY['gym_id','user_id']::text[], NULL::text),
      ('public'::name, 'expenses'::name, 'fk_expenses_gym_approved_by'::name, 'f'::char,
       ARRAY['gym_id','approved_by']::text[], 'public'::name, 'gym_users'::name, ARRAY['gym_id','user_id']::text[], NULL::text),
      ('public'::name, 'expenses'::name, 'fk_expenses_gym_deleted_by'::name, 'f'::char,
       ARRAY['gym_id','deleted_by']::text[], 'public'::name, 'gym_users'::name, ARRAY['gym_id','user_id']::text[], NULL::text),
      ('gymos_private'::name, 'security_keys'::name, 'security_keys_pkey'::name, 'p'::char,
       ARRAY['key_name']::text[], NULL::name, NULL::name, NULL::text[], NULL::text),
      ('gymos_private'::name, 'security_keys'::name, 'security_keys_secret_check'::name, 'c'::char,
       ARRAY['secret']::text[], NULL::name, NULL::name, NULL::text[], 'lengthsecret>=32'::text)
), actual_constraints AS (
    SELECT expected.*,
           constraint_info.oid AS constraint_oid,
           constraint_info.contype AS actual_type,
           local_columns.column_names AS actual_local_columns,
           target_namespace.nspname AS actual_target_schema,
           target_relation.relname AS actual_target_table,
           target_columns.column_names AS actual_target_columns,
           pg_get_constraintdef(constraint_info.oid, false) AS actual_definition,
           CASE WHEN constraint_info.contype = 'c'
                THEN regexp_replace(lower(pg_get_expr(constraint_info.conbin, constraint_info.conrelid)), '[()[:space:]]', '', 'g')
           END AS actual_check_expression,
           constraint_info.convalidated,
           constraint_info.condeferrable,
           constraint_info.condeferred,
           constraint_info.confmatchtype,
           constraint_info.confupdtype,
           constraint_info.confdeltype,
           index_info.indisunique,
           index_info.indisvalid,
           index_info.indisready,
           trigger_info.trigger_count,
           trigger_info.all_triggers_enabled,
           trigger_info.trigger_states
      FROM expected_constraints AS expected
      LEFT JOIN pg_namespace AS local_namespace ON local_namespace.nspname = expected.schema_name
      LEFT JOIN pg_class AS local_relation
        ON local_relation.relnamespace = local_namespace.oid
       AND local_relation.relname = expected.table_name
      LEFT JOIN pg_constraint AS constraint_info
        ON constraint_info.conrelid = local_relation.oid
       AND constraint_info.conname = expected.constraint_name
      LEFT JOIN LATERAL (
          SELECT array_agg(attribute.attname::text ORDER BY key_column.ordinality) AS column_names
            FROM unnest(constraint_info.conkey) WITH ORDINALITY AS key_column(attnum, ordinality)
            JOIN pg_attribute AS attribute
              ON attribute.attrelid = local_relation.oid
             AND attribute.attnum = key_column.attnum
      ) AS local_columns ON true
      LEFT JOIN pg_namespace AS target_namespace
        ON target_namespace.oid = constraint_info.confrelid
      LEFT JOIN pg_class AS target_relation
        ON target_relation.oid = constraint_info.confrelid
      LEFT JOIN LATERAL (
          SELECT array_agg(attribute.attname::text ORDER BY key_column.ordinality) AS column_names
            FROM unnest(constraint_info.confkey) WITH ORDINALITY AS key_column(attnum, ordinality)
            JOIN pg_attribute AS attribute
              ON attribute.attrelid = constraint_info.confrelid
             AND attribute.attnum = key_column.attnum
      ) AS target_columns ON true
      LEFT JOIN pg_index AS index_info ON index_info.indexrelid = constraint_info.conindid
      LEFT JOIN LATERAL (
          SELECT count(*)::integer AS trigger_count,
                 COALESCE(bool_and(trigger.tgenabled IN ('O','A')), false) AS all_triggers_enabled,
                 string_agg(DISTINCT trigger.tgenabled::text, ',' ORDER BY trigger.tgenabled::text) AS trigger_states
            FROM pg_trigger AS trigger
           WHERE trigger.tgconstraint = constraint_info.oid
      ) AS trigger_info ON true
)
SELECT schema_name AS expected_schema,
       table_name AS expected_table,
       constraint_name,
       constraint_type AS expected_type,
       actual_type,
       local_columns AS expected_local_columns,
       actual_local_columns,
       CASE WHEN target_schema IS NULL THEN NULL ELSE target_schema || '.' || target_table END AS expected_target,
       CASE WHEN actual_target_schema IS NULL THEN NULL ELSE actual_target_schema || '.' || actual_target_table END AS actual_target,
       target_columns AS expected_target_columns,
       actual_target_columns,
       actual_definition,
       actual_check_expression,
       convalidated AS is_validated,
       CASE WHEN constraint_type = 'f' THEN trigger_count END AS foreign_key_trigger_count,
       CASE WHEN constraint_type = 'f' THEN all_triggers_enabled END AS foreign_key_triggers_enabled,
       trigger_states,
       CASE
         WHEN constraint_oid IS NULL THEN 'MISSING'
         WHEN actual_type IS DISTINCT FROM constraint_type
           OR actual_local_columns IS DISTINCT FROM local_columns
           OR actual_target_schema IS DISTINCT FROM target_schema
           OR actual_target_table IS DISTINCT FROM target_table
           OR actual_target_columns IS DISTINCT FROM target_columns
           OR (constraint_type = 'c' AND actual_check_expression IS DISTINCT FROM check_expression)
           OR (constraint_type = 'f' AND (confmatchtype <> 's' OR confupdtype <> 'a' OR confdeltype <> 'a'))
           OR (constraint_type IN ('u','p') AND (NOT COALESCE(indisunique, false) OR NOT COALESCE(indisvalid, false) OR NOT COALESCE(indisready, false)) )
           OR condeferrable OR condeferred THEN 'DEFINITION OR INDEX MISMATCH'
         WHEN NOT convalidated THEN 'NOT VALIDATED'
         WHEN constraint_type = 'f' AND (trigger_count <> 4 OR NOT all_triggers_enabled) THEN 'FOREIGN KEY TRIGGERS DISABLED OR INCOMPLETE'
         ELSE 'MATCHES C3 STRUCTURE'
       END AS constraint_status
  FROM actual_constraints
 ORDER BY schema_name, table_name, constraint_name;

SELECT namespace.nspname AS schema_name,
       relation.relname AS table_name,
       constraint_info.conname AS constraint_name,
       constraint_info.contype AS constraint_type,
       pg_get_constraintdef(constraint_info.oid, false) AS definition,
       'OTHER EXISTING CONSTRAINT; REVIEW AGAINST BASE MIGRATIONS' AS review_status
  FROM pg_constraint AS constraint_info
  JOIN pg_class AS relation ON relation.oid = constraint_info.conrelid
  JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
WHERE (
      (namespace.nspname = 'public' AND relation.relname IN (
           'gym_users', 'members', 'membership_plans', 'member_memberships',
           'payments', 'attendance', 'expenses', 'users', 'gyms', 'audit_logs',
           'notifications', 'alembic_version'
       ))
      OR (namespace.nspname = 'gymos_private' AND relation.relname = 'security_keys')
   )
   AND constraint_info.conname NOT IN (
        'uq_gym_user',
       'uq_members_gym_id_id', 'uq_membership_plans_gym_id_id',
       'uq_member_memberships_gym_id_id', 'uq_member_memberships_gym_member_id',
       'fk_member_memberships_gym_member', 'fk_member_memberships_gym_plan',
       'fk_payments_gym_member', 'fk_payments_gym_membership',
       'fk_attendance_gym_member', 'fk_expenses_gym_created_by',
       'fk_expenses_gym_approved_by', 'fk_expenses_gym_deleted_by',
       'security_keys_pkey', 'security_keys_secret_check'
   )
 ORDER BY namespace.nspname, relation.relname, constraint_info.conname;

WITH required_columns(table_name, column_name) AS (
    VALUES
      ('alembic_version'::name, 'version_num'::name),
      ('users'::name, 'id'::name),
      ('users'::name, 'full_name'::name),
      ('users'::name, 'email'::name),
      ('users'::name, 'hashed_password'::name),
      ('users'::name, 'is_active'::name),
      ('users'::name, 'is_super_admin'::name),
      ('users'::name, 'created_at'::name),
      ('gym_users'::name, 'gym_id'::name),
      ('gym_users'::name, 'user_id'::name),
      ('gym_users'::name, 'role'::name),
      ('members'::name, 'gym_id'::name),
      ('members'::name, 'id'::name),
      ('membership_plans'::name, 'gym_id'::name),
      ('membership_plans'::name, 'id'::name),
      ('member_memberships'::name, 'gym_id'::name),
      ('member_memberships'::name, 'id'::name),
      ('member_memberships'::name, 'member_id'::name),
      ('member_memberships'::name, 'plan_id'::name),
      ('payments'::name, 'gym_id'::name),
      ('payments'::name, 'member_id'::name),
      ('payments'::name, 'membership_id'::name),
      ('attendance'::name, 'gym_id'::name),
      ('attendance'::name, 'member_id'::name),
      ('expenses'::name, 'gym_id'::name),
      ('expenses'::name, 'created_by'::name),
      ('expenses'::name, 'approved_by'::name),
      ('expenses'::name, 'deleted_by'::name)
)
SELECT required.table_name,
       required.column_name,
       (attribute.attname IS NOT NULL) AS column_present
  FROM required_columns AS required
  LEFT JOIN pg_namespace AS namespace ON namespace.nspname = 'public'
  LEFT JOIN pg_class AS relation
    ON relation.relnamespace = namespace.oid
   AND relation.relname = required.table_name
  LEFT JOIN pg_attribute AS attribute
    ON attribute.attrelid = relation.oid
   AND attribute.attname = required.column_name
   AND attribute.attnum > 0
   AND NOT attribute.attisdropped
 ORDER BY required.table_name, required.column_name;

SELECT to_regclass('public.alembic_version') IS NOT NULL AS alembic_table_present
\gset
\if :alembic_table_present
WITH expected_chain(revision, ordinal) AS (
    VALUES ('c6bec6730eb5'::text, 1),
           ('25abe27afa76'::text, 2),
           ('1df81cd4bd5a'::text, 3),
           ('fb07c687260c'::text, 4),
           ('b4e3c2282069'::text, 5),
           ('89eb4e629053'::text, 6),
           ('994e3661315d'::text, 7),
           ('f2943746b0eb'::text, 8),
           ('aec8bda80b37'::text, 9),
           ('70efb18856d0'::text, 10),
           ('533f7c7167df'::text, 11),
           ('a1b2c3d4e5f6'::text, 12),
           ('b2c3d4e5f6a7'::text, 13),
           ('c3d4e5e6f6a8'::text, 14)
), revision_state AS (
    SELECT count(*)::integer AS revision_count,
           array_agg(version_num::text ORDER BY version_num) AS current_revisions,
           min(version_num::text) AS single_revision
      FROM public.alembic_version
), chain_state AS (
    SELECT max(ordinal) AS head_ordinal,
           max(revision) FILTER (WHERE ordinal = (SELECT max(ordinal) FROM expected_chain)) AS expected_head
      FROM expected_chain
)
SELECT revision_state.current_revisions,
       revision_state.revision_count,
       chain_state.expected_head,
        revision_state.revision_count = 1
          AND revision_state.single_revision = 'c3d4e5e6f6a8' AS c3_appears_applied,
       CASE
         WHEN revision_state.revision_count <> 1 THEN 'AMBIGUOUS: expected exactly one current revision'
         WHEN expected_chain.ordinal IS NULL THEN 'UNKNOWN: revision is disconnected, missing, or ahead of source head'
         WHEN expected_chain.ordinal = chain_state.head_ordinal THEN 'AT EXPECTED HEAD'
         WHEN expected_chain.ordinal < chain_state.head_ordinal THEN 'BEHIND EXPECTED HEAD'
         ELSE 'AHEAD OF EXPECTED SOURCE HEAD'
       END AS revision_status
  FROM revision_state
 CROSS JOIN chain_state
  LEFT JOIN expected_chain ON expected_chain.revision = revision_state.single_revision;
\else
\echo BLOCKED: public.alembic_version is missing; migration revision cannot be classified.
\endif

ROLLBACK;
\echo Read-only preflight transaction rolled back.
