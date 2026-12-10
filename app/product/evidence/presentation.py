"""Project recorded evidence without publishing arbitrary internal payloads."""

import re
from datetime import datetime
from uuid import UUID

from app.contracts.typed_values import decode_value
from app.product.financial_guard import _COLUMNS, _QUERY

_LABELS = {'customer_count': 'customers', 'account_count': 'accounts',
           'transaction_count': 'transactions', 'loan_count': 'loans'}
_COMPONENTS = {
    'baseline': ('Baseline', 'Coordinates retrieval, SQL generation and execution.'),
    'proposed.workflow': ('Proposed workflow', 'Coordinates interpretation, planning, validation and correction.'),
    'retrieval': ('Knowledge retrieval', 'Retrieves knowledge relevant to the question.'),
    'graph_retrieval': ('Graph retrieval', 'Expands and selects relevant knowledge.'),
    'search.transport': ('Search', 'Queries the knowledge index.'),
    'sql.execute': ('SQL execution', 'Executes the candidate query.'),
    'model.invoke': ('Model invocation', 'Runs a recorded model request.'),
}
_PURPOSES = {'baseline.direct': 'Generate a SQL decision', 'interpreter': 'Interpret the question',
             'planner': 'Plan a SQL candidate', 'validator': 'Validate the candidate result'}
_ID = re.compile(r'^K[0-9]{1,6}$')


def answer_message(result):
    """Render only verified, fixed public aggregate counts as a sentence."""
    if result.is_complete and len(result.rows) == 1 and len(result.columns) == 1:
        name = result.columns[0].name
        value = decode_value(result.rows[0][0])
        if name in _LABELS and type(value) is int and value >= 0:
            return f"The number of {_LABELS[name]} is {value:,}."
    count = result.row_count
    return f"The query returned {count:,} {'row' if count == 1 else 'rows'}. See the result table for details."


def safe_sql(sql):
    match = _QUERY.fullmatch(sql or '')
    if not match or (match['column'] != '*' and
                     match['column'].lower() != _COLUMNS[match['asset'].lower()]):
        return None
    return f"SELECT {match['column'].lower()} FROM public_financial.{match['asset'].lower()}"


def _ids(value):
    return [item for item in value if isinstance(item, str) and _ID.fullmatch(item)][:100] if isinstance(value, (list, tuple)) else []


def _events(span):
    events = []
    for event in span.events:
        payload, data = event.payload, {}
        if event.name in ('knowledge', 'retrieval'):
            data['retrieved_ids'] = _ids(payload.get('ids', payload.get('knowledge_ids')))
        elif event.name == 'knowledge_reused':
            data['reused_ids'] = _ids(payload.get('knowledge_ids'))
        elif event.name == 'graph_retrieval':
            data['selected_ids'] = _ids(payload.get('selected_ids'))
            paths = payload.get('paths')
            data['recorded_path_count'] = len(paths) if isinstance(paths, (list, tuple)) else None
            paths = paths if isinstance(paths, (list, tuple)) else ()
            relations = {'DEPENDS_ON', 'REFERENCES', 'HAS_COLUMN', 'USES_COLUMN'}
            data['relations'] = sorted({step.get('relation') for path in paths or ()
                if isinstance(path, dict) and isinstance(path.get('path'), list)
                for step in path['path'] if isinstance(step, dict) and isinstance(step.get('relation'), str) and step.get('relation') in relations})
        elif event.name in ('sql_execution', 'execution'):
            status = payload.get('status')
            data['status'] = status if isinstance(status, str) and status in {'SUCCESS', 'SAFETY_REJECTED', 'EXECUTION_ERROR', 'TIMEOUT', 'RESOURCE_LIMIT'} else None
        elif event.name == 'validation':
            assessment = payload.get('assessment')
            verdict = assessment.get('verdict') if isinstance(assessment, dict) else None
            data['verdict'] = verdict if isinstance(verdict, str) and verdict in {'ACCEPT', 'REVISE', 'CLARIFY', 'CANNOT_RESOLVE'} else None
        elif event.name == 'correction':
            attempt, source = payload.get('attempt'), payload.get('source')
            data['attempt'] = attempt if type(attempt) is int and 0 <= attempt <= 100 else None
            data['source'] = source if source in ('executor', 'validator') else None
        elif event.name == 'interpretation':
            assessment = payload.get('assessment')
            decision = assessment.get('decision') if isinstance(assessment, dict) else None
            data['decision'] = decision if decision in ('PROCEED', 'CLARIFY', 'REFUSE') else None
        elif event.name == 'plan':
            decision = payload.get('decision')
            data['decision'] = decision if decision in ('PROCEED', 'CLARIFY', 'REFUSE') else None
            attempt = payload.get('correction_attempt')
            data['attempt'] = attempt if type(attempt) is int and 0 <= attempt <= 100 else None
        elif event.name == 'attempt':
            attempt, status = payload.get('attempt'), payload.get('status')
            data['attempt'] = attempt if type(attempt) is int and 0 <= attempt <= 100 else None
            data['status'] = status if status in ('success', 'error', 'failed') else None
        elif event.name == 'decision':
            action = payload.get('action')
            data['action'] = action if action in ('answer', 'clarify', 'refuse', 'unavailable') else None
        else:
            continue
        for key in ('candidate_id', 'result_id'):
            try:
                if payload.get(key) is not None:
                    data[key] = str(UUID(str(payload[key])))
            except (TypeError, ValueError, AttributeError):
                pass
        events.append({'kind': event.name, 'occurred_at': event.occurred_at, 'data': data})
    return events


def project_evidence(evidence, raw_spans=None, results=()):
    ordered = sorted(raw_spans if raw_spans is not None else evidence.spans, key=lambda s: (s.started_at, str(s.span_id)))
    timeline, legacy = [], []
    for index, span in enumerate(ordered):
        name, responsibility = _COMPONENTS.get(span.operation, ('Recorded operation', 'An operation was recorded.'))
        end, start = span.ended_at, span.started_at
        duration = max(0, (end - start).total_seconds() * 1000) if isinstance(end, datetime) else None
        events = _events(span)
        prompt_id = span.attributes.get('prompt_id')
        purpose = _PURPOSES.get(prompt_id) if span.operation == 'model.invoke' and isinstance(prompt_id, str) else None
        if span.operation == 'model.invoke' and span.attributes.get('kind') == 'embedding':
            purpose = 'Generate embeddings for knowledge retrieval'
        input_summary = None
        for recorded in span.events:
            queries = recorded.payload.get('queries')
            if recorded.name in ('retrieval', 'knowledge', 'graph_retrieval') and isinstance(queries, list):
                input_summary = {'query_count': len(queries)}
                break
        output_summary = None
        if any(event['kind'] in ('knowledge', 'retrieval') for event in events):
            output_summary = {'retrieved_count': sum(len(event['data'].get('retrieved_ids', []))
                for event in events if event['kind'] in ('knowledge', 'retrieval'))}
        if any(event['kind'] == 'graph_retrieval' for event in events):
            output_summary = {'selected_count': sum(len(event['data'].get('selected_ids', []))
                for event in events if event['kind'] == 'graph_retrieval')}
        entry = {'id': str(span.span_id), 'parent_id': str(span.parent_span_id) if span.parent_span_id else None,
                 'sequence': index + 1, 'component': name, 'responsibility': responsibility,
                 'operation': span.operation if span.operation in _COMPONENTS else 'other',
                 'status': span.status if span.status in ('running', 'success', 'error') else 'unknown',
                 'started_at': start, 'ended_at': end, 'duration_ms': duration,
                 'model_purpose': purpose, 'input_summary': input_summary, 'output_summary': output_summary, 'events': events}
        timeline.append(entry)
        legacy.append({'span_id': str(span.span_id), 'parent_span_id': entry['parent_id'],
                       'operation': entry['operation'], 'component': name, 'status': entry['status'],
                       'started_at': start, 'ended_at': end, 'events': [], 'attributes': {}, 'error': None})
    counts = {str(r.result_id): r.outcome.result.row_count if r.outcome.result else None for r in results}
    candidates = [{'row_count': counts.get(str(c.result_id)), 'candidate_id': str(c.candidate_id), 'result_id': str(c.result_id),
                   'sql': safe_sql(c.sql), 'status': c.status.value,
                   'is_final_candidate': c.is_final_candidate, 'is_selected': c.is_selected,
                   'is_delivered': c.is_delivered} for c in evidence.candidates]
    return {'run_id': evidence.run_id, 'owner_id': evidence.owner_id, 'engine': evidence.engine if evidence.engine in ('baseline', 'proposed', 'fixture') else None,
            'target': evidence.target if evidence.target == 'financial' else None, 'spans': legacy, 'timeline': timeline,
            'usage': [], 'usage_summary': _usage_summary(evidence.usage_summary), 'durations': evidence.durations,
            'elapsed_seconds': evidence.elapsed_seconds,
            'selected_candidate_id': evidence.selected_candidate_id,
            'selected_result_id': evidence.selected_result_id,
            'delivered_result_id': evidence.delivered_result_id,
            'selected_sql': safe_sql(evidence.selected_sql), 'candidates': candidates}


def _usage_summary(summary):
    if summary is None:
        return None
    return {key: value for key, value in summary.model_dump().items()
            if key != 'pricing_versions'} | {'pricing_versions': []}
