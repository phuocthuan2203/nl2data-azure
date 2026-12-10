import asyncio
from types import SimpleNamespace

from app.contracts.models import ExecutionStatus
from app.product.financial_guard import PublicFinancialExecutor


def test_product_guard_blocks_queries_until_aggregates_are_reviewed():
    class Delegate:
        async def execute(self, request):
            return 'executed'
    executor = PublicFinancialExecutor(Delegate())
    for sql in ('SELECT count(*) FROM public.account', 'select count(*) as n from "order";',
                'select * from client', 'select count(*) from client where client_id=1',
                'select count(*) from client group by birth_number',
                'select count(*) from client; select * from client',
                'select count(*) from client -- comment',
                'select count(*) from public.client join account on true'):
        assert asyncio.run(executor.execute(SimpleNamespace(sql=sql))).status == ExecutionStatus.SAFETY_REJECTED
