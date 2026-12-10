"""Conservative product query boundary for unapproved Financial records."""
from app.contracts.models import ErrorInfo, ExecutionStatus, SqlOutcome

class PublicFinancialExecutor:
    def __init__(self, delegate):
        self.delegate = delegate

    async def execute(self, request):
        # No aggregates have yet been reviewed for distinct-person thresholds
        # and complementary disclosure. Keep this boundary closed until they are.
        return SqlOutcome(status=ExecutionStatus.SAFETY_REJECTED,
            error=ErrorInfo(code='public_data_restricted',
                message='Public Financial aggregates are not yet available.', stage='validate'))
