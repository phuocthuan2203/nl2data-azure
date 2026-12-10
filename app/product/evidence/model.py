"""Record a minimal product-only summary linked to an actual model invocation."""

import json

from app.integrations.llm.adapter import AzureModels
from app.product.evidence.presentation import _ids, safe_sql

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
        sql = output.get('sql')
        sql = safe_sql(sql) if isinstance(sql, str) else None
        async with self.recorder.span('product.model_summary', parent_span_id=response.usage.span_id,
                                      attributes={'prompt_id': request.prompt_id}) as span:
            span.event('model_summary', {'decision': decision,
                       'requirement_count': len(requirements) if isinstance(requirements, list) else None,
                       'input_fields': recorded_fields, 'input_knowledge_ids': input_ids, 'public_sql': sql})
        return response
