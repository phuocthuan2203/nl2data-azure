from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.contracts.models import Action, EvidenceView, ExecutionProfile, RunStatus, RunView, TraceEvent, TraceSpan
from app.product.evidence.outcome import outcome_category, outcome_summary
from app.product.evidence.presentation import project_evidence


def test_retrieval_has_details_or_explicit_unavailability():
    now, run = datetime.now(UTC), uuid4()
    profile = ExecutionProfile(name='x', version='1', model='x', max_clarification_turns=0,
        max_correction_attempts=0, sql_timeout_seconds=1, processing_timeout_seconds=2,
        knowledge_version='i1-financial-v1', data_version='1', prompt_version='1')
    span = TraceSpan(span_id=uuid4(), run_id=run, operation='retrieval', component='retrieval',
        status='success', started_at=now, events=(TraceEvent(name='retrieval', occurred_at=now,
        payload={'ids': ['K074', 'K093', 'K052', 'K999'], 'items': [
            {'knowledge_id': 'K074', 'score': 0.8, 'rank': 1}]}),))
    view = EvidenceView(run_id=run, owner_id='owner', spans=(span,), usage=(), profile=profile)
    items = project_evidence(view)['timeline'][0]['events'][0]['data']['items']
    assert [x['id'] for x in items] == ['K074', 'K093', 'K052', 'K999']
    assert items[0]['availability'] == 'available' and 'many-to-many' in items[0]['statement']
    assert items[0]['rank'] == 1 and items[0]['score'] == 0.8
    assert items[-1]['availability'] == 'unavailable' and items[-1]['statement'] is None


def test_outcome_semantics_and_recorded_cause():
    run = uuid4()
    def view(status, action=None, reason=None):
        return RunView(run_id=run, owner_id='owner', status=status, terminal_action=action, outcome_reason=reason)
    assert outcome_category(view(RunStatus.COMPLETED, Action.ANSWER)) == 'ANSWERED'
    assert outcome_category(view(RunStatus.WAITING)) == 'NEEDS_CLARIFICATION'
    assert outcome_category(view(RunStatus.COMPLETED, Action.REFUSE)) == 'REFUSED'
    assert outcome_category(view(RunStatus.FAILED, reason='clarification_limit')) == 'NEEDS_CLARIFICATION'
    assert outcome_category(view(RunStatus.FAILED, reason='execution_error')) == 'FAILED'
    timeline = [{'id': 's1', 'component': 'SQL execution', 'events': [
        {'kind': 'sql_execution', 'data': {'status': 'EXECUTION_ERROR'}}]}]
    failure = outcome_summary(view(RunStatus.FAILED, reason='sql_execution_failed'), timeline)
    assert failure['span_id'] == 's1' and failure['supporting_evidence'][0]['disposition'] == 'terminal'
    recovered = outcome_summary(view(RunStatus.COMPLETED, Action.ANSWER), timeline)
    assert recovered['span_id'] is None and recovered['supporting_evidence'][0]['disposition'] == 'recovered'
    unknown = outcome_summary(view(RunStatus.FAILED, reason='execution_error'), [])
    assert unknown['span_id'] is None and unknown['component'] is None


@pytest.mark.anyio
async def test_research_sql_capability_on_disposable_financial_snapshot():
    import os
    from app.contracts.models import SqlRequest, ExecutionStatus
    from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor

    conninfo = os.getenv('T1_PARITY_FINANCIAL_CONNINFO')
    if not conninfo:
        pytest.skip('requires disposable Financial snapshot')
    executor = PostgresSqlExecutor(ExecutorConfig(target='financial', conninfo=conninfo))
    for sql in (
        'SELECT frequency, count(*) FROM public.account GROUP BY frequency ORDER BY frequency',
        'SELECT count(*) FROM public.account a JOIN public.disp d ON d.account_id = a.account_id WHERE a.account_id IN (SELECT account_id FROM public.loan)',
    ):
        result = await executor.execute(SqlRequest(run_id=uuid4(), target='financial', sql=sql, timeout_seconds=20))
        assert result.status == ExecutionStatus.SUCCESS and result.result.is_complete
    result = await executor.execute(SqlRequest(run_id=uuid4(), target='financial', sql='DELETE FROM public.loan', timeout_seconds=20))
    assert result.status == ExecutionStatus.SAFETY_REJECTED
