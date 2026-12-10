"""Project lifecycle outcomes without inferring unrecorded causes."""


def outcome_category(view):
    if view.outcome_reason == 'clarification_limit':
        return 'NEEDS_CLARIFICATION'
    if view.status == 'FAILED':
        return 'FAILED'
    if view.status == 'WAITING':
        return 'NEEDS_CLARIFICATION'
    if view.status == 'COMPLETED':
        return {'ANSWER': 'ANSWERED', 'REFUSE': 'REFUSED'}.get(view.terminal_action)
    return None


def outcome_summary(view, timeline):
    category = outcome_category(view)
    if category is None:
        return None
    reasons = {'ANSWERED': 'The query produced an answer.',
               'NEEDS_CLARIFICATION': 'Further clarification is required.',
               'REFUSED': 'The request was refused.',
               'FAILED': 'The request failed during processing.'}
    supporting = []
    for step in timeline:
        for event in step['events']:
            data, kind = event['data'], event['kind']
            action = data.get('action') or data.get('decision')
            is_outcome = ((category == 'REFUSED' and action in ('refuse', 'REFUSE')) or
                          (category == 'NEEDS_CLARIFICATION' and action in ('clarify', 'CLARIFY')))
            failed_sql = kind in ('sql_execution', 'execution') and data.get('status') in (
                'SAFETY_REJECTED', 'EXECUTION_ERROR', 'TIMEOUT', 'RESOURCE_LIMIT')
            if is_outcome or failed_sql:
                disposition = ('recovered' if failed_sql and category == 'ANSWERED' else
                               'terminal' if is_outcome or (failed_sql and category == 'FAILED'
                                   and view.outcome_reason == 'sql_execution_failed') else 'recorded')
                supporting.append({'span_id': step['id'], 'component': step['component'],
                                   'kind': kind, 'data': data, 'disposition': disposition})
    terminal = next((item for item in reversed(supporting) if item['disposition'] == 'terminal'), None)
    reason = reasons[category]
    if view.outcome_reason == 'clarification_limit':
        reason = 'Further clarification is required, but the clarification limit was reached.'
    elif category == 'FAILED' and terminal and terminal['data'].get('status'):
        reason = 'SQL execution did not complete: ' + terminal['data']['status'].replace('_', ' ').lower() + '.'
    return {'category': category, 'reason': reason,
            'component': terminal['component'] if terminal else None,
            'span_id': terminal['span_id'] if terminal else None,
            'supporting_evidence': supporting}
