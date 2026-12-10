-- Execute with psql -v runtime_role=<existing isolated role> as an authorized owner.
-- Take and verify a restorable backup before executing this transaction.
\set ON_ERROR_STOP on
BEGIN;
CREATE SCHEMA public_financial;
REVOKE ALL ON SCHEMA public_financial FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
SELECT format('REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I', :'runtime_role') \gexec
SELECT format('REVOKE ALL ON SCHEMA public FROM %I', :'runtime_role') \gexec

-- Only records linked to at least one customer contribute. Never expose the
-- contributor count; each release is a single fixed, indivisible whole-snapshot cell.
CREATE MATERIALIZED VIEW public_financial.accounts AS
SELECT count(DISTINCT a.account_id)::bigint AS account_count
FROM public.account a JOIN public.disp d ON d.account_id = a.account_id
JOIN public.client c ON c.client_id = d.client_id
HAVING count(DISTINCT c.client_id) >= 20;
CREATE MATERIALIZED VIEW public_financial.customers AS
SELECT count(*)::bigint AS customer_count FROM public.client
HAVING count(DISTINCT client_id) >= 20;
CREATE MATERIALIZED VIEW public_financial.transactions AS
SELECT count(DISTINCT t.trans_id)::bigint AS transaction_count
FROM public.trans t JOIN public.disp d ON d.account_id = t.account_id
JOIN public.client c ON c.client_id = d.client_id
HAVING count(DISTINCT c.client_id) >= 20;
CREATE MATERIALIZED VIEW public_financial.loans AS
SELECT count(DISTINCT l.loan_id)::bigint AS loan_count
FROM public.loan l JOIN public.disp d ON d.account_id = l.account_id
JOIN public.client c ON c.client_id = d.client_id
HAVING count(DISTINCT c.client_id) >= 20;
SELECT format('GRANT USAGE ON SCHEMA public_financial TO %I', :'runtime_role') \gexec
SELECT format('GRANT SELECT ON ALL TABLES IN SCHEMA public_financial TO %I', :'runtime_role') \gexec
COMMIT;
