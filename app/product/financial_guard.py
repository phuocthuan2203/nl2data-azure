"""Closed grammar for the fixed public Financial release."""
import re

from app.contracts.models import ErrorInfo, ExecutionStatus, SqlOutcome

# No expressions, aliases, filters, joins, subqueries or further aggregation.
# These cells are immutable for a release, so repeated requests reveal no new cell.
_QUERY = re.compile(
    r"\s*SELECT\s+(?P<column>\*|account_count|customer_count|transaction_count|loan_count)"
    r"\s+FROM\s+public_financial\.(?P<asset>accounts|customers|transactions|loans)\s*;?\s*",
    re.IGNORECASE | re.ASCII,
)
_COLUMNS = {"accounts": "account_count", "customers": "customer_count",
            "transactions": "transaction_count", "loans": "loan_count"}


class PublicFinancialExecutor:
    def __init__(self, delegate):
        self.delegate = delegate

    async def execute(self, request):
        match = _QUERY.fullmatch(request.sql)
        if (match is None or (match['column'] != '*' and
                match['column'].lower() != _COLUMNS[match['asset'].lower()])):
            return SqlOutcome(status=ExecutionStatus.SAFETY_REJECTED,
                error=ErrorInfo(code='public_data_restricted',
                    message='Query is outside the public Financial release.', stage='validate'))
        return await self.delegate.execute(request)
