"""Record a minimal product-only summary linked to an actual model invocation."""

import json

from app.integrations.llm.adapter import AzureModels
from app.product.evidence.presentation import _ids, _safe_queries, safe_sql

_ALLOWED_DECISIONS = {'answer', 'clarify', 'refuse', 'unavailable', 'PROCEED', 'CLARIFY',
                      'REFUSE', 'ACCEPT', 'REVISE', 'CANNOT_RESOLVE'}


class ProductEvidenceModels(AzureModels):
    async def _invoke(self, request, output_type):
        response = await super()._invoke(request, output_type)
        try:
            output = json.loads(response.content)
        except (ValueError, TypeError):
            return response
        if not isinstance(output, dict):
            return response
        decision = next((output.get(key) for key in ('action', 'decision', 'verdict')
                         if isinstance(output.get(key), str) and output[key] in _ALLOWED_DECISIONS), None)
        requirements = output.get('requirements')
        try:
            input_data = json.loads(request.content.rsplit('\n', 1)[-1])
        except (TypeError, ValueError):
            input_data = None
        input_fields = ('question', 'history', 'intent', 'schema', 'knowledge', 'sql',
                        'execution', 'feedback', 'correction_context', 'original_question',
                        'clarifications', 'structural_schema', 'business_knowledge', 'retrieval_limits')
        recorded_fields = [field for field in input_fields if isinstance(input_data, dict) and field in input_data]
        knowledge = input_data.get('knowledge', input_data.get('business_knowledge')) if isinstance(input_data, dict) else None
        if isinstance(knowledge, dict):
            knowledge = knowledge.get('items')
        input_ids = _ids([item.get('knowledge_id') for item in knowledge if isinstance(item, dict)]) if isinstance(knowledge, list) else []
        question = input_data.get('question', input_data.get('original_question')) if isinstance(input_data, dict) else None
        safe_question = _safe_queries([question])
        input_intent = input_data.get('intent') if isinstance(input_data, dict) else None
        input_needs = _safe_queries(input_intent.get('knowledge_needs')) if isinstance(input_intent, dict) else []
        if isinstance(input_intent, dict):
            input_intent = input_intent.get('intent')
        safe_input_intent = _safe_queries([input_intent])
        safe_intent = _safe_queries([output.get('intent')])
        safe_needs = _safe_queries(output.get('knowledge_needs'))
        allowed = ('SUPPORTED', 'UNMET', 'CONTRADICTED', 'MISSING_EVIDENCE')
        statuses = ({status: sum(isinstance(item, dict) and item.get('status') == status for item in requirements)
                     for status in allowed} if isinstance(requirements, list) else None)
        input_sql = input_data.get('sql') if isinstance(input_data, dict) else None
        input_sql = safe_sql(input_sql) if isinstance(input_sql, str) else None
        execution = input_data.get('execution') if isinstance(input_data, dict) else None
        execution_status = execution.get('status') if isinstance(execution, dict) else None
        if execution_status not in ('SUCCESS', 'SAFETY_REJECTED', 'EXECUTION_ERROR', 'TIMEOUT', 'RESOURCE_LIMIT'):
            execution_status = None
        sql = output.get('sql')
        sql = safe_sql(sql) if isinstance(sql, str) else None
        async with self.recorder.span('product.model_summary', parent_span_id=response.usage.span_id,
                                      attributes={'prompt_id': request.prompt_id}) as span:
            span.event('model_summary', {'decision': decision,
                       'requirement_count': len(requirements) if isinstance(requirements, list) else None,
                       'input_fields': recorded_fields, 'input_knowledge_ids': input_ids,
                       'input_question': safe_question[0] if safe_question else None,
                       'input_intent': safe_input_intent[0] if safe_input_intent else None, 'input_needs': input_needs,
                       'input_sql': input_sql, 'input_execution_status': execution_status,
                       'intent': safe_intent[0] if safe_intent else None,
                       'knowledge_needs': safe_needs, 'requirement_status_counts': statuses, 'public_sql': sql})
        return response
