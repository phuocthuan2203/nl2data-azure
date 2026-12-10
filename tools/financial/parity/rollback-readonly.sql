-- Undo only the direct grants introduced by grant-readonly.sql.
-- Coordinate rollback with the application revision; take and verify a backup first.
\set ON_ERROR_STOP on
BEGIN;
SELECT pg_catalog.set_config('t4.runtime_role', :'runtime_role', true);
DO $preflight$
BEGIN
    IF current_database() <> 'financial' OR pg_catalog.to_regrole(pg_catalog.current_setting('t4.runtime_role')) IS NULL THEN
        RAISE EXCEPTION 'Unexpected database or missing runtime role';
    END IF;
END
$preflight$;
SELECT format('REVOKE SELECT ON TABLE public.account, public.card, public.client, public.disp, public.district, public.loan, public."order", public.trans FROM %I', :'runtime_role') \gexec
COMMIT;
