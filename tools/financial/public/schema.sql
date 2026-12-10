-- Public Financial release: one fixed whole-snapshot cell per asset.
-- Use only SELECT * FROM public_financial.<asset> or select its listed column.
-- No WHERE, JOIN, subquery, aggregation, expression, alias or other SQL clause.
-- Each cell is absent when fewer than 20 distinct customers contribute.
-- Counts do not establish anonymity; no other breakdowns are available.
-- Accounts: distinct accounts linked through a disposition to a customer.
CREATE TABLE public_financial.accounts (account_count bigint);
-- Customers: all distinct customers in the snapshot.
CREATE TABLE public_financial.customers (customer_count bigint);
-- Transactions: distinct transactions on accounts linked to a customer.
CREATE TABLE public_financial.transactions (transaction_count bigint);
-- Loans: distinct loans on accounts linked to a customer.
CREATE TABLE public_financial.loans (loan_count bigint);
