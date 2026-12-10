-- psql -v runtime_role=<existing isolated Financial identity> -f grant-readonly.sql
-- Back up and validate the current database before applying.
\set ON_ERROR_STOP on
BEGIN;
SELECT pg_catalog.set_config('t4.runtime_role', :'runtime_role', true);
DO $preflight$
DECLARE
    role_oid oid := pg_catalog.to_regrole(pg_catalog.current_setting('t4.runtime_role'));
    relation_count integer;
BEGIN
    IF current_database() <> 'financial' OR role_oid IS NULL THEN
        RAISE EXCEPTION 'Unexpected database or missing runtime role';
    END IF;
    IF EXISTS (SELECT FROM pg_catalog.pg_roles WHERE oid = role_oid AND
               (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
       OR EXISTS (SELECT FROM pg_catalog.pg_auth_members WHERE member = role_oid)
       OR NOT pg_catalog.has_schema_privilege(role_oid, 'public', 'USAGE')
       OR pg_catalog.has_schema_privilege(role_oid, 'public', 'CREATE') THEN
        RAISE EXCEPTION 'Runtime role requires review';
    END IF;
    SELECT count(*) INTO relation_count FROM pg_catalog.pg_class c
      JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='public' AND c.relkind IN ('r','p')
        AND c.relname = ANY (ARRAY['account','card','client','disp','district','loan','order','trans']);
    IF relation_count <> 8 THEN
        RAISE EXCEPTION 'Expected Financial tables missing';
    END IF;
    IF EXISTS (SELECT FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
               WHERE n.nspname='public' AND c.relname = ANY
                 (ARRAY['account','card','client','disp','district','loan','order','trans'])
                 AND (c.relowner = role_oid OR pg_catalog.has_any_column_privilege(role_oid,c.oid,'SELECT')
                      OR pg_catalog.has_table_privilege(role_oid,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES')
                      OR pg_catalog.has_any_column_privilege(role_oid,c.oid,'INSERT,UPDATE,REFERENCES'))) THEN
        RAISE EXCEPTION 'Existing Financial privileges differ from expected rollback baseline';
    END IF;
END
$preflight$;
SELECT format('GRANT SELECT ON TABLE public.account, public.card, public.client, public.disp, public.district, public.loan, public."order", public.trans TO %I', :'runtime_role') \gexec
COMMIT;
