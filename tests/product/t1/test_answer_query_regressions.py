from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.contracts.models import Column, EvidenceView, QueryResult, TraceEvent, TraceSpan
from app.contracts.typed_values import encode_value
from app.product.evidence.presentation import answer_message, project_evidence


@pytest.mark.parametrize(('label', 'value', 'expected'), [
    ('total', 5, 'Total: 5.'),
    ('total_amount', Decimal('12345678901234567890.0100'), 'Total amount: 12,345,678,901,234,567,890.0100.'),
    ('total', 0, 'Total: 0.'),
    ('net_balance', -17, 'Net balance: -17.'),
    ('average', None, 'Average: no value (NULL).'),
    ('customer_count', 5369, 'The number of customers is 5,369.'),
])
def test_scalar_answer_keeps_value_and_meaning(label, value, expected):
    result = QueryResult(columns=(Column(name=label, database_type='numeric'),),
                         rows=((encode_value(value),),), row_count=1, is_complete=True)
    assert answer_message(result) == expected


def test_recorded_business_queries_reach_public_evidence():
    now, run_id = datetime.now(UTC), uuid4()
    span = TraceSpan(span_id=uuid4(), run_id=run_id, operation='retrieval',
        component='retrieval', status='success', started_at=now, events=(
            TraceEvent(name='retrieval', occurred_at=now,
                payload={'queries': ['amount', 'correction\nKnowledge need: amount']}),))
    view = EvidenceView(run_id=run_id, owner_id='synthetic', spans=(span,), usage=())
    assert project_evidence(view)['timeline'][0]['events'][0]['data']['queries'] == [
        'amount', 'correction\nKnowledge need: amount']


def test_public_queries_keep_privacy_boundary():
    from app.product.evidence.presentation import _safe_queries

    assert _safe_queries([
        'amount', 'average account balance', 'average loan amount by district', 'correction\nKnowledge need: amount',
        'amount 123456', 'amount alice@example.com', 'amount secretpassword',
        'bearer abcdefghijklmnopqrstuvwxyz', 'benchmark private',
        'amount; select password', '  ',
    ]) == ['amount', 'average account balance', 'average loan amount by district', 'correction\nKnowledge need: amount']


def test_scalar_fallback_preserves_precision_and_avoids_serialized_result():
    for label, value, expected in [
        ('?column?', Decimal('-0.0000100'), 'The result is -0.0000100.'),
        ('unknown', 5, 'The result is 5.'),
        ('flag', False, 'Flag: false.'),
        ('total', 1.25, 'Total: 1.25.'),
    ]:
        result = QueryResult(columns=(Column(name=label, database_type='numeric'),),
                             rows=((encode_value(value),),), row_count=1, is_complete=True)
        assert answer_message(result) == expected
        assert '"rows"' not in answer_message(result)
    value = Decimal('1E+10000')
    result = QueryResult(columns=(Column(name='total', database_type='numeric'),),
                         rows=((encode_value(value),),), row_count=1, is_complete=True)
    assert answer_message(result) == 'Total: 1E+10000.'
