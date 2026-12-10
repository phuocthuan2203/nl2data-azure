import asyncio
import os
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.contracts.models import ExecutionStatus, SqlRequest
from app.product.financial_guard import PublicFinancialExecutor


def test_guard_accepts_only_fixed_cells():
    class Delegate:
        async def execute(self, request):
            return 'executed'

    executor = PublicFinancialExecutor(Delegate())
    for sql in ('SELECT * FROM public_financial.accounts',
                'select customer_count from public_financial.customers;',
                'SELECT transaction_count FROM public_financial.transactions',
                'SELECT loan_count FROM public_financial.loans'):
        assert asyncio.run(executor.execute(SimpleNamespace(sql=sql))) == 'executed'
    for sql in ('SELECT * FROM public.client',
                'SELECT * FROM public_financial.accounts WHERE account_count > 20',
                'SELECT sum(account_count) FROM public_financial.accounts',
                'SELECT account_count - 1 FROM public_financial.accounts',
                'SELECT * FROM public_financial.accounts JOIN public_financial.loans ON true',
                'SELECT * FROM (SELECT * FROM public_financial.accounts) x',
                'SELECT * FROM public_financial.accounts; SELECT * FROM public.client',
                'SELECT * FROM public_financial.accounts -- comment',
                'SELECT customer_count FROM public_financial.accounts',
                'SELECT * FROM public_financial.accounts TABLESAMPLE SYSTEM (1)',
                'SELECT * FROM public_financial.accounts UNION SELECT * FROM public_financial.loans'):
        result = asyncio.run(executor.execute(SimpleNamespace(sql=sql)))
        assert result.status == ExecutionStatus.SAFETY_REJECTED
        assert 'client' not in result.error.message


@pytest.mark.skipif(not os.getenv('T4_TEST_CONNINFO'), reason='disposable Financial snapshot not configured')
def test_fixed_cells_execute_with_real_runtime_role():
    from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor
    executor = PublicFinancialExecutor(PostgresSqlExecutor(ExecutorConfig(
        target='financial', conninfo=os.environ['T4_TEST_CONNINFO'], public_financial_only=True)))
    for asset in ('accounts', 'customers', 'transactions', 'loans'):
        result = asyncio.run(executor.execute(SqlRequest(run_id=uuid4(), target='financial',
            sql=f'SELECT * FROM public_financial.{asset}', timeout_seconds=20)))
        assert result.status == ExecutionStatus.SUCCESS, result.error
        assert result.result.row_count == 1
        assert len(result.result.columns) == 1


@pytest.mark.skipif(not os.getenv('T4_TEST_CONNINFO'), reason='disposable Financial snapshot not configured')
def test_runtime_database_denies_raw_reads():
    import psycopg
    with psycopg.connect(os.environ['T4_TEST_CONNINFO'], autocommit=True) as conn:
        for sql in ('SELECT * FROM public.client', 'SELECT birth_date FROM public.client',
                    'SELECT * FROM public.account', 'SELECT * FROM public.trans',
                    'SELECT * FROM public.loan'):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(sql)
