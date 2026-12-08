#!/usr/bin/env python3
"""Owner-only, four-call validator and correction probe; no benchmark inputs."""
import argparse
import asyncio
import json
import os
from uuid import uuid4

from app.contracts.models import ExecutionStatus, SqlRequest
from app.engines.proposed.agents import make_agents, make_validator
from app.integrations.llm.adapter import AzureModels, azure_client
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor
from app.observability.recorder import EvidenceRecorder


class MemoryEvidence:
    def __init__(self):
        self.spans, self.usage = {}, []

    async def save_span(self, span):
        self.spans[span.span_id] = span

    async def save_usage(self, usage):
        self.usage.append(usage)


async def execute(args):
    from azure.identity.aio import AzureCliCredential
    run = uuid4()
    evidence = MemoryEvidence()
    cred = AzureCliCredential()
    client = azure_client(os.environ['AZURE_OPENAI_ENDPOINT'], cred, timeout=30)
    model = AzureModels(client, EvidenceRecorder(evidence, run), max_attempts=1, timeout=30)
    validator = make_validator(model, run)
    _, planner = make_agents(model, run)
    sql = PostgresSqlExecutor(ExecutorConfig(target='financial', conninfo=os.environ['NL2DATA_FINANCIAL_CONNINFO']))
    question = 'Count finished loan contracts that were not paid.'
    schema = 'CREATE TABLE loan (loan_id bigint PRIMARY KEY, status text);'
    knowledge = {'items': [{'knowledge_id': 'SYNTHETIC', 'content':
        'A = finished, no problems; B = finished, not paid; C = running, OK; D = running, in debt.',
        'rank': 1, 'provenance': 'synthetic', 'relationships': []}], 'queries': [], 'limits_reached': []}
    intent = {'decision': 'PROCEED', 'intent': question, 'knowledge_needs': [], 'reason': 'Clear'}
    wrong = "SELECT count(*) AS unpaid FROM loan WHERE status = 'D'"
    right = "SELECT count(*) AS unpaid FROM loan WHERE status = 'B'"

    async def run_sql(statement):
        outcome = await sql.execute(SqlRequest(run_id=run, target='financial', sql=statement, timeout_seconds=20))
        if outcome.status != ExecutionStatus.SUCCESS or outcome.result is None or not outcome.result.is_complete:
            raise RuntimeError('SQL probe failed or was incomplete')
        return outcome.result

    def validation_input(statement, result):
        return {'question': question, 'history': [], 'intent': intent, 'schema': schema,
                'knowledge': knowledge, 'sql': statement, 'execution': {'status': 'SUCCESS',
                'result': result.model_dump(mode='json'), 'rows_included': result.row_count, 'rows_omitted': 0}}

    try:
        wrong_result, right_result = await run_sql(wrong), await run_sql(right)
        bad = await validator.run(validation_input(wrong, wrong_result))
        control = await validator.run(validation_input(right, right_result))
        result = {'wrong_verdict': bad.verdict.value, 'control_verdict': control.verdict.value,
                  'correction_checked': False, 'usage': []}
        if bad.verdict.value == 'REVISE':
            planner_input = {'question': question, 'history': [], 'intent': intent, 'schema': schema,
                             'knowledge': knowledge, 'previous_sql': wrong,
                             'feedback': {'source': 'validator', 'candidate_id': str(uuid4()),
                                'result_id': str(uuid4()), 'issue': bad.reason, 'evidence': bad.evidence,
                                'instruction': bad.correction, 'missing_knowledge': list(bad.missing_knowledge)}}
            plan = await planner.run(planner_input)
            result['planner_decision'] = plan.decision.value
            if plan.sql:
                corrected = await run_sql(plan.sql)
                checked = await validator.run(validation_input(plan.sql, corrected))
                result.update({'correction_checked': True, 'corrected_sql': plan.sql,
                    'corrected_verdict': checked.verdict.value,
                    'matches_independent_result': corrected.rows == right_result.rows,
                    'manual_check': 'Confirm the corrected predicate uses the supplied B mapping; matching rows alone is insufficient.'})
        result['usage'] = [x.model_dump(mode='json') for x in evidence.usage]
        with open(args.output, 'w', encoding='utf-8') as out:
            json.dump(result, out, indent=2)
        print(json.dumps({k: v for k, v in result.items() if k not in ('usage', 'corrected_sql')}))
    finally:
        await client.close()
        await cred.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    if args.execute:
        asyncio.run(execute(args))
    else:
        print('Dry run: wrong candidate, correct control, correction and revalidation; maximum four model calls.')


if __name__ == '__main__':
    main()
