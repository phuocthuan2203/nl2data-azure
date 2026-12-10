from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.contracts.models import Column, EvidenceView, QueryResult, TraceEvent, TraceSpan
from app.contracts.typed_values import encode_value
from app.product.evidence.presentation import _safe_queries, answer_message, project_evidence, safe_sql


def test_architecture_uses_recorded_parent_without_guessing():
    now, run_id, model_id = datetime.now(UTC), uuid4(), uuid4()
    model = TraceSpan(span_id=model_id, run_id=run_id, operation='model.invoke', component='llm',
        status='success', started_at=now, ended_at=now + timedelta(seconds=1),
        attributes={'kind': 'chat', 'prompt_id': 'planner'})
    summary = TraceSpan(span_id=uuid4(), run_id=run_id, parent_span_id=model_id,
        operation='product.model_summary', component='engine', status='success', started_at=now,
        events=(TraceEvent(name='model_summary', occurred_at=now, payload={
            'input_fields': ['question'], 'input_question': 'how many accounts',
            'decision': 'PROCEED', 'public_sql': 'SELECT count(*) FROM public.account'}),))
    unrelated = TraceSpan(span_id=uuid4(), run_id=run_id, operation='product.model_summary',
        component='engine', status='success', started_at=now,
        events=(TraceEvent(name='model_summary', occurred_at=now, payload={'decision': 'REFUSE'}),))
    view = EvidenceView(run_id=run_id, owner_id='owner', spans=(model, summary, unrelated), usage=())
    projected = project_evidence(view)
    planner = next(n for n in projected['architecture']['components'] if n['id'] == str(model_id))
    assert planner['component'] == 'Planner'
    assert planner['input_summary']['question'] == 'how many accounts'
    assert planner['output_summary']['sql'] == 'SELECT count(*) FROM public.account'
    assert planner['output_summary']['decision'] == 'PROCEED'
    assert planner['technical_span_ids'] == [str(summary.span_id)]
    assert str(unrelated.span_id) in projected['architecture']['unassigned_span_ids']
    assert len(projected['timeline']) == 3


def test_research_sql_disclosure_retains_original_and_rejects_secrets():
    sql = 'SELECT extract(year FROM t.date) AS year, count(*) FROM public.trans t JOIN public.account a ON a.account_id=t.account_id WHERE a.account_id IN (SELECT account_id FROM public.loan) GROUP BY 1 ORDER BY 1;'
    assert safe_sql(sql) == sql
    assert safe_sql("SELECT * FROM public.loan WHERE status = 'A'") is not None
    assert safe_sql("SELECT to_char(date, 'YYYY'), count(*) FROM public.trans GROUP BY 1") is not None
    for unsafe in ("DELETE FROM public.loan", "SELECT * FROM public.loan -- secret",
                   "SELECT 'secret-token'", "SELECT 'alice@example.com'", "SELECT 'private benchmark'",
                   "SELECT 'ABCDEFGHIJKLMNOPQRSTUVWX0123456789'", 'SELECT 4111111111111111'):
        assert safe_sql(unsafe) is None


def test_business_question_can_be_displayed_without_email_or_secret():
    question = 'Show me the number of transactions by year.'
    assert _safe_queries([question, 'show alice@example.com', 'show secret password']) == [question]


def test_multirow_answer_uses_only_delivered_values():
    rows = tuple((encode_value(year), encode_value(value)) for year, value in [(1993, 10), (1994, 0), (1995, -3), (1996, 9)])
    result = QueryResult(columns=(Column(name='year', database_type='int4'),
                                  Column(name='transaction_count', database_type='int8')),
                         rows=rows, row_count=4, is_complete=True)
    answer = answer_message(result)
    assert 'year: 1993, transaction count: 10' in answer
    assert 'year: 1994, transaction count: 0' in answer
    assert 'year: 1995, transaction count: -3' in answer
    assert 'year: 1996' not in answer and 'result table' in answer
