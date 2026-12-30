


SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;


COMMENT ON SCHEMA "public" IS 'standard public schema';



CREATE EXTENSION IF NOT EXISTS "pg_stat_statements" WITH SCHEMA "extensions";






CREATE EXTENSION IF NOT EXISTS "pgcrypto" WITH SCHEMA "extensions";






CREATE EXTENSION IF NOT EXISTS "supabase_vault" WITH SCHEMA "vault";






CREATE EXTENSION IF NOT EXISTS "uuid-ossp" WITH SCHEMA "extensions";





SET default_tablespace = '';

SET default_table_access_method = "heap";


CREATE TABLE IF NOT EXISTS "public"."alembic_version" (
    "version_num" character varying(32) NOT NULL
);


ALTER TABLE "public"."alembic_version" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."attendance" (
    "id" "uuid" NOT NULL,
    "gym_id" "uuid" NOT NULL,
    "member_id" "uuid" NOT NULL,
    "check_in" timestamp with time zone NOT NULL,
    "check_out" timestamp with time zone,
    "status" character varying(30) NOT NULL
);


ALTER TABLE "public"."attendance" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."audit_logs" (
    "id" "uuid" NOT NULL,
    "gym_id" "uuid" NOT NULL,
    "user_id" "uuid",
    "action" character varying(100) NOT NULL,
    "entity_type" character varying(100) NOT NULL,
    "entity_id" character varying(100),
    "description" "text",
    "created_at" timestamp with time zone NOT NULL
);


ALTER TABLE "public"."audit_logs" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."expenses" (
    "id" "uuid" NOT NULL,
    "gym_id" "uuid" NOT NULL,
    "title" character varying(150) NOT NULL,
    "category" character varying(100) NOT NULL,
    "amount" numeric(10,2) NOT NULL,
    "description" "text",
    "expense_date" timestamp with time zone NOT NULL,
    "created_at" timestamp with time zone NOT NULL
);


ALTER TABLE "public"."expenses" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."gym_users" (
    "id" "uuid" NOT NULL,
    "gym_id" "uuid" NOT NULL,
    "user_id" "uuid" NOT NULL,
    "role" character varying(30) NOT NULL,
    "created_at" timestamp with time zone NOT NULL
);


ALTER TABLE "public"."gym_users" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."gyms" (
    "id" "uuid" NOT NULL,
    "name" character varying(150) NOT NULL,
    "email" character varying(255) NOT NULL,
    "phone" character varying(20),
    "address" character varying(255),
    "logo_url" character varying(500),
    "is_active" boolean NOT NULL,
    "created_at" timestamp with time zone NOT NULL
);


ALTER TABLE "public"."gyms" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."member_memberships" (
    "id" "uuid" NOT NULL,
    "gym_id" "uuid" NOT NULL,
    "member_id" "uuid" NOT NULL,
    "plan_id" "uuid" NOT NULL,
    "start_date" timestamp with time zone NOT NULL,
    "end_date" timestamp with time zone NOT NULL,
    "price" numeric(10,2) NOT NULL,
    "status" character varying(30) NOT NULL,
    "created_at" timestamp with time zone NOT NULL
);


ALTER TABLE "public"."member_memberships" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."members" (
    "id" "uuid" NOT NULL,
    "gym_id" "uuid" NOT NULL,
    "full_name" character varying(150) NOT NULL,
    "email" character varying(255),
    "phone" character varying(20) NOT NULL,
    "gender" character varying(20),
    "date_of_birth" timestamp with time zone,
    "address" "text",
    "emergency_contact" character varying(20),
    "is_active" boolean NOT NULL,
    "joined_at" timestamp with time zone NOT NULL
);


ALTER TABLE "public"."members" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."membership_plans" (
    "id" "uuid" NOT NULL,
    "gym_id" "uuid" NOT NULL,
    "name" character varying(100) NOT NULL,
    "duration_days" integer NOT NULL,
    "price" numeric(10,2) NOT NULL,
    "description" "text",
    "is_active" boolean NOT NULL,
    "created_at" timestamp with time zone NOT NULL
);


ALTER TABLE "public"."membership_plans" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."notifications" (
    "id" "uuid" NOT NULL,
    "gym_id" "uuid" NOT NULL,
    "user_id" "uuid",
    "title" character varying(150) NOT NULL,
    "message" "text" NOT NULL,
    "notification_type" character varying(50) NOT NULL,
    "is_read" boolean NOT NULL,
    "created_at" timestamp with time zone NOT NULL
);


ALTER TABLE "public"."notifications" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."payments" (
    "id" "uuid" NOT NULL,
    "gym_id" "uuid" NOT NULL,
    "member_id" "uuid" NOT NULL,
    "membership_id" "uuid",
    "amount" numeric(10,2) NOT NULL,
    "payment_method" character varying(30) NOT NULL,
    "transaction_reference" character varying(150),
    "status" character varying(30) NOT NULL,
    "notes" "text",
    "paid_at" timestamp with time zone NOT NULL,
    "created_at" timestamp with time zone NOT NULL
);


ALTER TABLE "public"."payments" OWNER TO "postgres";


CREATE TABLE IF NOT EXISTS "public"."users" (
    "id" "uuid" NOT NULL,
    "full_name" character varying(150) NOT NULL,
    "email" character varying(255) NOT NULL,
    "hashed_password" character varying(255) NOT NULL,
    "is_active" boolean NOT NULL,
    "created_at" timestamp with time zone NOT NULL
);


ALTER TABLE "public"."users" OWNER TO "postgres";


ALTER TABLE ONLY "public"."alembic_version"
    ADD CONSTRAINT "alembic_version_pkc" PRIMARY KEY ("version_num");



ALTER TABLE ONLY "public"."attendance"
    ADD CONSTRAINT "attendance_pkey" PRIMARY KEY ("id");



ALTER TABLE ONLY "public"."audit_logs"
    ADD CONSTRAINT "audit_logs_pkey" PRIMARY KEY ("id");



ALTER TABLE ONLY "public"."expenses"
    ADD CONSTRAINT "expenses_pkey" PRIMARY KEY ("id");



ALTER TABLE ONLY "public"."gym_users"
    ADD CONSTRAINT "gym_users_pkey" PRIMARY KEY ("id");



ALTER TABLE ONLY "public"."gyms"
    ADD CONSTRAINT "gyms_pkey" PRIMARY KEY ("id");



ALTER TABLE ONLY "public"."member_memberships"
    ADD CONSTRAINT "member_memberships_pkey" PRIMARY KEY ("id");



ALTER TABLE ONLY "public"."members"
    ADD CONSTRAINT "members_pkey" PRIMARY KEY ("id");



ALTER TABLE ONLY "public"."membership_plans"
    ADD CONSTRAINT "membership_plans_pkey" PRIMARY KEY ("id");



ALTER TABLE ONLY "public"."notifications"
    ADD CONSTRAINT "notifications_pkey" PRIMARY KEY ("id");



ALTER TABLE ONLY "public"."payments"
    ADD CONSTRAINT "payments_pkey" PRIMARY KEY ("id");



ALTER TABLE ONLY "public"."gym_users"
    ADD CONSTRAINT "uq_gym_user" UNIQUE ("gym_id", "user_id");



ALTER TABLE ONLY "public"."users"
    ADD CONSTRAINT "users_pkey" PRIMARY KEY ("id");



CREATE INDEX "ix_attendance_gym_id" ON "public"."attendance" USING "btree" ("gym_id");



CREATE INDEX "ix_attendance_member_id" ON "public"."attendance" USING "btree" ("member_id");



CREATE INDEX "ix_audit_logs_gym_id" ON "public"."audit_logs" USING "btree" ("gym_id");



CREATE INDEX "ix_audit_logs_user_id" ON "public"."audit_logs" USING "btree" ("user_id");



CREATE INDEX "ix_expenses_gym_id" ON "public"."expenses" USING "btree" ("gym_id");



CREATE INDEX "ix_gym_users_gym_id" ON "public"."gym_users" USING "btree" ("gym_id");



CREATE INDEX "ix_gym_users_user_id" ON "public"."gym_users" USING "btree" ("user_id");



CREATE UNIQUE INDEX "ix_gyms_email" ON "public"."gyms" USING "btree" ("email");



CREATE INDEX "ix_member_memberships_gym_id" ON "public"."member_memberships" USING "btree" ("gym_id");



CREATE INDEX "ix_member_memberships_member_id" ON "public"."member_memberships" USING "btree" ("member_id");



CREATE INDEX "ix_member_memberships_plan_id" ON "public"."member_memberships" USING "btree" ("plan_id");



CREATE INDEX "ix_members_gym_id" ON "public"."members" USING "btree" ("gym_id");



CREATE INDEX "ix_membership_plans_gym_id" ON "public"."membership_plans" USING "btree" ("gym_id");



CREATE INDEX "ix_notifications_gym_id" ON "public"."notifications" USING "btree" ("gym_id");



CREATE INDEX "ix_notifications_user_id" ON "public"."notifications" USING "btree" ("user_id");



CREATE INDEX "ix_payments_gym_id" ON "public"."payments" USING "btree" ("gym_id");



CREATE INDEX "ix_payments_member_id" ON "public"."payments" USING "btree" ("member_id");



CREATE INDEX "ix_payments_membership_id" ON "public"."payments" USING "btree" ("membership_id");



CREATE UNIQUE INDEX "ix_users_email" ON "public"."users" USING "btree" ("email");



ALTER TABLE ONLY "public"."attendance"
    ADD CONSTRAINT "attendance_gym_id_fkey" FOREIGN KEY ("gym_id") REFERENCES "public"."gyms"("id");



ALTER TABLE ONLY "public"."attendance"
    ADD CONSTRAINT "attendance_member_id_fkey" FOREIGN KEY ("member_id") REFERENCES "public"."members"("id");



ALTER TABLE ONLY "public"."audit_logs"
    ADD CONSTRAINT "audit_logs_gym_id_fkey" FOREIGN KEY ("gym_id") REFERENCES "public"."gyms"("id");



ALTER TABLE ONLY "public"."audit_logs"
    ADD CONSTRAINT "audit_logs_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id");



ALTER TABLE ONLY "public"."expenses"
    ADD CONSTRAINT "expenses_gym_id_fkey" FOREIGN KEY ("gym_id") REFERENCES "public"."gyms"("id");



ALTER TABLE ONLY "public"."gym_users"
    ADD CONSTRAINT "gym_users_gym_id_fkey" FOREIGN KEY ("gym_id") REFERENCES "public"."gyms"("id");



ALTER TABLE ONLY "public"."gym_users"
    ADD CONSTRAINT "gym_users_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id");



ALTER TABLE ONLY "public"."member_memberships"
    ADD CONSTRAINT "member_memberships_gym_id_fkey" FOREIGN KEY ("gym_id") REFERENCES "public"."gyms"("id");



ALTER TABLE ONLY "public"."member_memberships"
    ADD CONSTRAINT "member_memberships_member_id_fkey" FOREIGN KEY ("member_id") REFERENCES "public"."members"("id");



ALTER TABLE ONLY "public"."member_memberships"
    ADD CONSTRAINT "member_memberships_plan_id_fkey" FOREIGN KEY ("plan_id") REFERENCES "public"."membership_plans"("id");



ALTER TABLE ONLY "public"."members"
    ADD CONSTRAINT "members_gym_id_fkey" FOREIGN KEY ("gym_id") REFERENCES "public"."gyms"("id");



ALTER TABLE ONLY "public"."membership_plans"
    ADD CONSTRAINT "membership_plans_gym_id_fkey" FOREIGN KEY ("gym_id") REFERENCES "public"."gyms"("id");



ALTER TABLE ONLY "public"."notifications"
    ADD CONSTRAINT "notifications_gym_id_fkey" FOREIGN KEY ("gym_id") REFERENCES "public"."gyms"("id");



ALTER TABLE ONLY "public"."notifications"
    ADD CONSTRAINT "notifications_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id");



ALTER TABLE ONLY "public"."payments"
    ADD CONSTRAINT "payments_gym_id_fkey" FOREIGN KEY ("gym_id") REFERENCES "public"."gyms"("id");



ALTER TABLE ONLY "public"."payments"
    ADD CONSTRAINT "payments_member_id_fkey" FOREIGN KEY ("member_id") REFERENCES "public"."members"("id");



ALTER TABLE ONLY "public"."payments"
    ADD CONSTRAINT "payments_membership_id_fkey" FOREIGN KEY ("membership_id") REFERENCES "public"."member_memberships"("id");



ALTER TABLE "public"."attendance" ENABLE ROW LEVEL SECURITY;


CREATE POLICY "attendance_tenant_isolation" ON "public"."attendance" TO "gymos_app" USING (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid")) WITH CHECK (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid"));



ALTER TABLE "public"."audit_logs" ENABLE ROW LEVEL SECURITY;


CREATE POLICY "audit_logs_tenant_isolation" ON "public"."audit_logs" TO "gymos_app" USING (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid")) WITH CHECK (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid"));



ALTER TABLE "public"."expenses" ENABLE ROW LEVEL SECURITY;


CREATE POLICY "expenses_tenant_isolation" ON "public"."expenses" TO "gymos_app" USING (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid")) WITH CHECK (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid"));



ALTER TABLE "public"."member_memberships" ENABLE ROW LEVEL SECURITY;


CREATE POLICY "member_memberships_tenant_isolation" ON "public"."member_memberships" TO "gymos_app" USING (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid")) WITH CHECK (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid"));



ALTER TABLE "public"."members" ENABLE ROW LEVEL SECURITY;


CREATE POLICY "members_tenant_isolation" ON "public"."members" TO "gymos_app" USING (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid")) WITH CHECK (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid"));



ALTER TABLE "public"."membership_plans" ENABLE ROW LEVEL SECURITY;


CREATE POLICY "membership_plans_tenant_isolation" ON "public"."membership_plans" TO "gymos_app" USING (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid")) WITH CHECK (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid"));



ALTER TABLE "public"."notifications" ENABLE ROW LEVEL SECURITY;


CREATE POLICY "notifications_tenant_isolation" ON "public"."notifications" TO "gymos_app" USING (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid")) WITH CHECK (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid"));



ALTER TABLE "public"."payments" ENABLE ROW LEVEL SECURITY;


CREATE POLICY "payments_tenant_isolation" ON "public"."payments" TO "gymos_app" USING (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid")) WITH CHECK (("gym_id" = (NULLIF("current_setting"('app.current_gym_id'::"text", true), ''::"text"))::"uuid"));





ALTER PUBLICATION "supabase_realtime" OWNER TO "postgres";


GRANT USAGE ON SCHEMA "public" TO "postgres";
GRANT USAGE ON SCHEMA "public" TO "anon";
GRANT USAGE ON SCHEMA "public" TO "authenticated";
GRANT USAGE ON SCHEMA "public" TO "service_role";
GRANT USAGE ON SCHEMA "public" TO "gymos_app";





































































































































































GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."alembic_version" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."alembic_version" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."alembic_version" TO "service_role";
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE "public"."alembic_version" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."attendance" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."attendance" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."attendance" TO "service_role";
GRANT SELECT,INSERT,UPDATE ON TABLE "public"."attendance" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."audit_logs" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."audit_logs" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."audit_logs" TO "service_role";
GRANT SELECT,INSERT ON TABLE "public"."audit_logs" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."expenses" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."expenses" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."expenses" TO "service_role";
GRANT SELECT,INSERT,UPDATE ON TABLE "public"."expenses" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."gym_users" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."gym_users" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."gym_users" TO "service_role";
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE "public"."gym_users" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."gyms" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."gyms" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."gyms" TO "service_role";
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE "public"."gyms" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."member_memberships" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."member_memberships" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."member_memberships" TO "service_role";
GRANT SELECT,INSERT,UPDATE ON TABLE "public"."member_memberships" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."members" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."members" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."members" TO "service_role";
GRANT SELECT,INSERT,UPDATE ON TABLE "public"."members" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."membership_plans" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."membership_plans" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."membership_plans" TO "service_role";
GRANT SELECT,INSERT,UPDATE ON TABLE "public"."membership_plans" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."notifications" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."notifications" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."notifications" TO "service_role";
GRANT SELECT,INSERT,UPDATE ON TABLE "public"."notifications" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."payments" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."payments" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."payments" TO "service_role";
GRANT SELECT,INSERT,UPDATE ON TABLE "public"."payments" TO "gymos_app";



GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."users" TO "anon";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."users" TO "authenticated";
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE "public"."users" TO "service_role";
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE "public"."users" TO "gymos_app";









ALTER DEFAULT PRIVILEGES FOR ROLE "postgres" IN SCHEMA "public" GRANT ALL ON SEQUENCES TO "postgres";
ALTER DEFAULT PRIVILEGES FOR ROLE "postgres" IN SCHEMA "public" GRANT SELECT,USAGE ON SEQUENCES TO "gymos_app";






ALTER DEFAULT PRIVILEGES FOR ROLE "postgres" IN SCHEMA "public" GRANT ALL ON FUNCTIONS TO "postgres";






ALTER DEFAULT PRIVILEGES FOR ROLE "postgres" IN SCHEMA "public" GRANT ALL ON TABLES TO "postgres";
ALTER DEFAULT PRIVILEGES FOR ROLE "postgres" IN SCHEMA "public" GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLES TO "anon";
ALTER DEFAULT PRIVILEGES FOR ROLE "postgres" IN SCHEMA "public" GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLES TO "authenticated";
ALTER DEFAULT PRIVILEGES FOR ROLE "postgres" IN SCHEMA "public" GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLES TO "service_role";
ALTER DEFAULT PRIVILEGES FOR ROLE "postgres" IN SCHEMA "public" GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO "gymos_app";































