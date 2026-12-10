"""Project recorded evidence without publishing arbitrary internal payloads."""

import math
import re
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from app.contracts.typed_values import decode_value
from app.product.evidence.catalog import public_knowledge
from pglast import ast, parse_sql

from app.integrations.sql.executor import _walk, validate_sql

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
    'product.model_summary': ('Model output', 'Records a safe summary of the model response.'),
}
_PURPOSES = {'baseline.direct': 'Generate a SQL decision', 'interpreter': 'Interpret the question',
             'planner': 'Plan a SQL candidate', 'validator': 'Validate the candidate result'}
_ID = re.compile(r'^K[0-9]{1,6}$')


def answer_message(result):
    """Describe a complete delivered scalar without inventing interpretation."""
    if result.is_complete and len(result.rows) == 1 and len(result.columns) == 1:
        name = result.columns[0].name
        value = decode_value(result.rows[0][0])
        if name in _LABELS and type(value) is int and value >= 0:
            return f"The number of {_LABELS[name]} is {value:,}."
        if value is None:
            rendered = 'no value (NULL)'
        elif type(value) is bool:
            rendered = 'true' if value else 'false'
        elif type(value) is int:
            rendered = f'{value:,}'
        elif isinstance(value, Decimal):
            parts = value.as_tuple()
            rendered = format(value, ',f') if len(parts.digits) + abs(parts.exponent) <= 1000 else str(value)
        elif type(value) is float:
            rendered = str(value)
        elif isinstance(value, (date, datetime)):
            rendered = value.isoformat()
        elif isinstance(value, str):
            rendered = value
        else:
            rendered = None
        if rendered is not None:
            label = name.replace('_', ' ').strip() if re.fullmatch(r'[A-Za-z][A-Za-z0-9_ ]{0,79}', name) else ''
            if label and label.casefold() not in ('unknown', 'value', 'result'):
                return f'{label[0].upper() + label[1:]}: {rendered}.'
            return f'The result is {rendered}.'
    count = result.row_count
    if not result.is_complete:
        return f"The query returned {count:,} {'row' if count == 1 else 'rows'}; the result is incomplete."
    if result.rows and 1 <= len(result.columns) <= 4:
        summaries = []
        for row in result.rows[:3]:
            values = []
            for column, cell in zip(result.columns, row, strict=True):
                value = decode_value(cell)
                if value is None:
                    rendered = 'NULL'
                elif isinstance(value, (str, int, float, Decimal, date, datetime, bool)):
                    rendered = str(value)
                else:
                    return f"The query returned {count:,} {'row' if count == 1 else 'rows'}. See the result table for details."
                if len(rendered) > 80 or any(ord(ch) < 32 for ch in rendered):
                    return f"The query returned {count:,} {'row' if count == 1 else 'rows'}. See the result table for details."
                label = column.name.replace('_', ' ') if re.fullmatch(r'[A-Za-z][A-Za-z0-9_ ]{0,79}', column.name) else 'value'
                values.append(f'{label}: {rendered}')
            summaries.append(', '.join(values))
        return f"The query returned {count:,} {'row' if count == 1 else 'rows'}: {'; '.join(summaries)}. See the result table for details."
    return f"The query returned {count:,} {'row' if count == 1 else 'rows'}. See the result table for details."


def safe_sql(sql):
    if not isinstance(sql, str) or len(sql) > 100_000 or '--' in sql or '/*' in sql or '*/' in sql:
        return None
    if re.search(r'(?i)password|passwd|secret|credential|token|benchmark|api[_-]?key|bearer|private[_-]?key|\b\d{12,}\b', sql):
        return None
    try:
        validate_sql(sql)
        for node in _walk(parse_sql(sql)):
            if isinstance(node, ast.A_Const) and isinstance(node.val, ast.String):
                value = node.val.sval
                safe_words = {'a', 'b', 'c', 'd', 'm', 'f', 'classic', 'gold', 'junior',
                              'owner', 'disponent', 'monthly', 'weekly', 'yearly',
                              'year', 'month', 'day', 'quarter', 'week', 'hour', 'minute', 'second',
                              'yyyy', 'yy', 'mm', 'dd', 'yyyy-mm', 'yyyy-mm-dd'}
                if not (value.casefold() in safe_words
                        or re.fullmatch(r'\d{4}-\d{2}-\d{2}', value)):
                    return None
    except (ValueError, TypeError):
        return None
    return sql


def _ids(value):
    return [item for item in value if isinstance(item, str) and _ID.fullmatch(item)][:100] if isinstance(value, (list, tuple)) else []


_SAFE_QUERY_WORDS = frozenset(['account', 'accounts', 'client', 'clients', 'customer', 'customers', 'loan', 'loans', 'transaction', 'transactions', 'bank', 'financial', 'number', 'count', 'total', 'of', 'the', 'a', 'an', 'and', 'or', 'for', 'in', 'by', 'how', 'many', 'are', 'is', 'what', 'which', 'with', 'all', 'show', 'give', 'me', 'amount', 'amounts', 'average', 'balance', 'balances', 'sum', 'minimum', 'maximum', 'correction', 'knowledge', 'need', 'interest', 'rate', 'rates', 'payment', 'payments', 'fee', 'fees', 'monthly', 'yearly', 'year', 'years', 'distribution', 'deposit', 'deposits', 'withdrawal', 'withdrawals', 'district', 'districts', 'region', 'regions', 'status', 'card', 'cards', 'owner', 'owners', 'frequency', 'type', 'duration', 'debit', 'credit', 'initial', 'first', 'last', 'final'])


def _safe_queries(queries):
    if not isinstance(queries, (list, tuple)):
        return []
    result = []
    for query in queries[:20]:
        if not isinstance(query, str) or len(query) > 160 or not re.fullmatch(r'[A-Za-z \t\r\n?:.]+', query):
            continue
        words = re.findall(r'[A-Za-z]+', query)
        if words and all(word.casefold() in _SAFE_QUERY_WORDS for word in words):
            result.append(query)
    return result


def _items(payload, catalog):
    items = payload.get('items')
    items = items if isinstance(items, (list, tuple)) else ()
    by_id = {item.get('knowledge_id'): item for item in items[:100]
             if isinstance(item, dict) and isinstance(item.get('knowledge_id'), str)}
    ids = _ids(payload.get('ids', payload.get('knowledge_ids')))
    ids = list(dict.fromkeys((*ids, *_ids(list(by_id)))))
    result = []
    for key in ids[:100]:
        item = by_id.get(key, {})
        score = item.get('score')
        score = float(score) if type(score) in (int, float) and math.isfinite(score) else None
        rank = item.get('rank')
        rank = rank if type(rank) is int and 0 < rank <= 10000 else None
        result.append({**catalog.get(key, {'id': key, 'title': None, 'statement': None, 'source': None}),
                       'availability': 'available' if key in catalog else 'unavailable',
                       'score': score, 'rank': rank})
    return result


def _events(span, catalog):
    events = []
    for event in span.events:
        payload, data = event.payload, {}
        if event.name in ('knowledge', 'retrieval'):
            data['retrieved_ids'] = _ids(payload.get('ids', payload.get('knowledge_ids')))
            data['items'] = _items(payload, catalog)
            data['queries'] = _safe_queries(payload.get('queries'))
        elif event.name == 'model_summary':
            decision = payload.get('decision')
            data['decision'] = decision if decision in ('answer', 'clarify', 'refuse', 'unavailable',
                                                         'PROCEED', 'CLARIFY', 'REFUSE', 'ACCEPT',
                                                         'REVISE', 'CANNOT_RESOLVE') else None
            count = payload.get('requirement_count')
            data['requirement_count'] = count if type(count) is int and 0 <= count <= 1000 else None
            fields = payload.get('input_fields')
            permitted = {'question', 'history', 'intent', 'schema', 'knowledge', 'sql', 'execution',
                         'feedback', 'correction_context', 'original_question', 'clarifications',
                         'structural_schema', 'business_knowledge', 'retrieval_limits'}
            data['input_fields'] = [field for field in fields if isinstance(field, str) and field in permitted] if isinstance(fields, list) else []
            data['input_knowledge_ids'] = _ids(payload.get('input_knowledge_ids'))
            for key in ('input_question', 'input_intent', 'intent'):
                safe = _safe_queries([payload.get(key)])
                data[key] = safe[0] if safe else None
            data['knowledge_needs'] = _safe_queries(payload.get('knowledge_needs'))
            data['input_needs'] = _safe_queries(payload.get('input_needs'))
            counts = payload.get('requirement_status_counts')
            allowed = ('SUPPORTED', 'UNMET', 'CONTRADICTED', 'MISSING_EVIDENCE')
            data['requirement_status_counts'] = ({key: counts[key] for key in allowed
                if type(counts.get(key)) is int and 0 <= counts[key] <= 1000}
                if isinstance(counts, dict) else None)
            input_sql = payload.get('input_sql')
            data['input_sql'] = safe_sql(input_sql) if isinstance(input_sql, str) else None
            input_status = payload.get('input_execution_status')
            data['input_execution_status'] = input_status if input_status in ('SUCCESS', 'SAFETY_REJECTED', 'EXECUTION_ERROR', 'TIMEOUT', 'RESOURCE_LIMIT') else None
            sql = payload.get('public_sql')
            data['public_sql'] = safe_sql(sql) if isinstance(sql, str) else None
        elif event.name == 'knowledge_reused':
            data['reused_ids'] = _ids(payload.get('knowledge_ids'))
        elif event.name == 'graph_retrieval':
            data['selected_ids'] = _ids(payload.get('selected_ids'))
            data['selected_items'] = [catalog[key] for key in data['selected_ids'] if key in catalog]
            data['queries'] = _safe_queries(payload.get('queries'))
            paths = payload.get('paths')
            data['recorded_path_count'] = len(paths) if isinstance(paths, (list, tuple)) else None
            paths = paths if isinstance(paths, (list, tuple)) else ()
            relations = {'DEPENDS_ON', 'REFERENCES', 'HAS_COLUMN', 'USES_COLUMN'}
            steps = [step for path in paths if isinstance(path, dict) and isinstance(path.get('path'), list)
                     for step in path['path'] if isinstance(step, dict)]
            data['relations'] = sorted({step.get('relation') for step in steps
                if isinstance(step.get('relation'), str) and step.get('relation') in relations})
            data['knowledge_edges'] = []
            for step in steps[:100]:
                source, target = step.get('source'), step.get('target')
                if (step.get('relation') == 'DEPENDS_ON' and isinstance(source, str) and isinstance(target, str)
                        and _ID.fullmatch(source.rsplit(':', 1)[-1]) and _ID.fullmatch(target.rsplit(':', 1)[-1])):
                    data['knowledge_edges'].append({'source_id': source.rsplit(':', 1)[-1],
                        'target_id': target.rsplit(':', 1)[-1], 'relation': 'DEPENDS_ON'})
        elif event.name in ('sql_execution', 'execution'):
            status = payload.get('status')
            data['status'] = status if isinstance(status, str) and status in {'SUCCESS', 'SAFETY_REJECTED', 'EXECUTION_ERROR', 'TIMEOUT', 'RESOURCE_LIMIT'} else None
        elif event.name == 'validation':
            assessment = payload.get('assessment')
            verdict = assessment.get('verdict') if isinstance(assessment, dict) else None
            data['verdict'] = verdict if isinstance(verdict, str) and verdict in {'ACCEPT', 'REVISE', 'CLARIFY', 'CANNOT_RESOLVE'} else None
            requirements = assessment.get('requirements') if isinstance(assessment, dict) else None
            if isinstance(requirements, list):
                allowed = ('SUPPORTED', 'UNMET', 'CONTRADICTED', 'MISSING_EVIDENCE')
                data['requirement_status_counts'] = {status: sum(isinstance(item, dict) and item.get('status') == status for item in requirements) for status in allowed}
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
        for key in ('candidate_id', 'result_id', 'invocation_id'):
            try:
                if payload.get(key) is not None:
                    data[key] = str(UUID(str(payload[key])))
            except (TypeError, ValueError, AttributeError):
                pass
        events.append({'kind': event.name, 'occurred_at': event.occurred_at, 'data': data})
    return events


def project_evidence(evidence, raw_spans=None, results=()):
    ordered = sorted((s for s in (raw_spans if raw_spans is not None else evidence.spans)
                      if s.operation != 'run.transition'), key=lambda s: (s.started_at, str(s.span_id)))
    timeline, legacy = [], []
    version = getattr(evidence.profile, 'knowledge_version', None) if evidence.profile else None
    catalog = public_knowledge() if version == 'i1-financial-v1' else {}
    for index, span in enumerate(ordered):
        name, responsibility = _COMPONENTS.get(span.operation, ('Recorded operation', 'An operation was recorded.'))
        end, start = span.ended_at, span.started_at
        duration = max(0, (end - start).total_seconds() * 1000) if isinstance(end, datetime) else None
        events = _events(span, catalog)
        prompt_id = span.attributes.get('prompt_id')
        purpose = _PURPOSES.get(prompt_id) if span.operation == 'model.invoke' and isinstance(prompt_id, str) else None
        if span.operation == 'product.model_summary' and isinstance(prompt_id, str):
            purpose = _PURPOSES.get(prompt_id)
        if span.operation == 'model.invoke' and span.attributes.get('kind') == 'embedding':
            purpose = 'Generate embeddings for knowledge retrieval'
        if span.operation == 'model.invoke' and isinstance(prompt_id, str) and prompt_id in ('interpreter', 'planner', 'validator'):
            name = prompt_id.title()
            responsibility = purpose
        if span.operation == 'model.invoke' and prompt_id == 'baseline.direct':
            name, responsibility = 'SQL generation', purpose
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
        if span.operation == 'product.model_summary':
            summary = next((event['data'] for event in events if event['kind'] == 'model_summary'), None)
            if summary:
                if any((summary['input_fields'], summary['input_knowledge_ids'], summary['input_question'],
                        summary['input_intent'], summary['input_needs'], summary['input_sql'],
                        summary['input_execution_status'])):
                    input_summary = {'fields': summary['input_fields'], 'knowledge_ids': summary['input_knowledge_ids'],
                                     'question': summary['input_question'], 'intent': summary['input_intent'],
                                     'knowledge_needs': summary['input_needs'], 'sql': summary['input_sql'],
                                     'execution_status': summary['input_execution_status']}
                if any((summary['decision'], summary['intent'], summary['knowledge_needs'], summary['public_sql'],
                        summary['requirement_count'] is not None, summary['requirement_status_counts'])):
                    output_summary = {'decision': summary['decision'], 'intent': summary['intent'],
                                      'knowledge_needs': summary['knowledge_needs'], 'sql': summary['public_sql'],
                                      'requirement_count': summary['requirement_count'],
                                      'requirement_status_counts': summary['requirement_status_counts']}
        entry = {'id': str(span.span_id), 'parent_id': str(span.parent_span_id) if span.parent_span_id else None,
                 'sequence': index + 1, 'component': name, 'responsibility': responsibility,
                 'operation': span.operation if span.operation in _COMPONENTS else 'other',
                 'status': span.status if span.status in ('running', 'success', 'error') else 'unknown',
                 'started_at': start, 'ended_at': end, 'duration_ms': duration,
                 'model_purpose': purpose, 'input_summary': input_summary, 'output_summary': output_summary, 'events': events}
        timeline.append(entry)
        legacy.append({'span_id': str(span.span_id), 'parent_span_id': entry['parent_id'],
                       'operation': entry['operation'], 'component': name, 'status': entry['status'],
                       'started_at': start, 'ended_at': end, 'events': [],
                       'attributes': {'kind': span.attributes.get('kind')} if span.operation == 'model.invoke' and span.attributes.get('kind') in ('chat', 'embedding') else {}, 'error': None})
    counts = {str(r.result_id): r.outcome.result.row_count if r.outcome.result else None for r in results}
    candidates = [{'row_count': counts.get(str(c.result_id)), 'candidate_id': str(c.candidate_id), 'result_id': str(c.result_id),
                   'sql': safe_sql(c.sql), 'status': c.status.value,
                   'is_final_candidate': c.is_final_candidate, 'is_selected': c.is_selected,
                   'is_delivered': c.is_delivered} for c in evidence.candidates]
    return {'run_id': evidence.run_id, 'owner_id': evidence.owner_id, 'engine': evidence.engine if evidence.engine in ('baseline', 'proposed', 'fixture') else None,
            'target': evidence.target if evidence.target == 'financial' else None, 'spans': legacy, 'timeline': timeline,
            'architecture': _architecture(timeline, ordered, candidates),
            'usage': _usage(evidence.usage, ordered), 'usage_summary': evidence.usage_summary, 'durations': evidence.durations,
            'elapsed_seconds': evidence.elapsed_seconds,
            'selected_candidate_id': evidence.selected_candidate_id,
            'selected_result_id': evidence.selected_result_id,
            'delivered_result_id': evidence.delivered_result_id,
            'selected_sql': safe_sql(evidence.selected_sql), 'candidates': candidates}


def _architecture(timeline, spans, candidates):
    """Group only explicitly linked spans; retain the original timeline separately."""
    entries = {item['id']: item for item in timeline}
    raw = {str(span.span_id): span for span in spans}
    operations = {'baseline', 'proposed.workflow', 'retrieval', 'graph_retrieval', 'sql.execute'}
    components = []
    for item in timeline:
        span = raw[item['id']]
        prompt = span.attributes.get('prompt_id')
        model_component = span.operation == 'model.invoke' and isinstance(prompt, str) and prompt in _PURPOSES
        if span.operation not in operations and not model_component:
            continue
        children = [child for child in timeline if child['parent_id'] == item['id']]
        summaries = [child for child in children if child['operation'] == 'product.model_summary']
        node = {**item, 'technical_span_ids': [child['id'] for child in children],
                'model_summaries': [{'span_id': child['id'], 'input_summary': child['input_summary'],
                                     'output_summary': child['output_summary']} for child in summaries]}
        if len(summaries) == 1:
            node['input_summary'] = summaries[0]['input_summary']
            node['output_summary'] = summaries[0]['output_summary']
        if span.operation == 'sql.execute':
            ids = {(event['data'].get('candidate_id'), event['data'].get('result_id')) for event in item['events']
                   if event['kind'] == 'sql_execution'}
            matches = [candidate for candidate in candidates if (candidate['candidate_id'], candidate['result_id']) in ids]
            if len(matches) == 1:
                node['input_summary'] = {'sql': matches[0]['sql']} if matches[0]['sql'] else None
                node['output_summary'] = {'status': matches[0]['status'], 'row_count': matches[0]['row_count']}
        components.append(node)
    component_ids = {node['id'] for node in components}
    return {'components': components,
            'unassigned_span_ids': [item['id'] for item in timeline if item['id'] not in component_ids
                and item['parent_id'] not in component_ids and item['parent_id'] not in entries]}


def _usage(usages, spans):
    by_id = {span.span_id: span for span in spans if span.operation == 'model.invoke'}
    out = []
    for item in usages:
        span = by_id.get(item.span_id)
        if span is None:
            continue
        kind = span.attributes.get('kind')
        prompt = span.attributes.get('prompt_id')
        model = item.model if re.fullmatch(r'(gpt-4[.]1-mini|text-embedding-3-small)(-[0-9]{4}-[0-9]{2}-[0-9]{2})?', item.model) else None
        out.append({'invocation_id': str(item.invocation_id), 'span_id': str(item.span_id),
                    'kind': kind if kind in ('chat', 'embedding') else None,
                    'purpose': ('Generate embeddings for knowledge retrieval' if kind == 'embedding' else _PURPOSES.get(prompt) if isinstance(prompt, str) else None),
                    'model': model, 'status': item.status if item.status in ('success', 'error', 'unknown') else 'unknown',
                    'input_tokens': item.input_tokens, 'output_tokens': item.output_tokens,
                    'cached_tokens': item.cached_tokens, 'duration_ms': item.duration_ms,
                    'estimated_cost': item.estimated_cost})
    return out
