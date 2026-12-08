#!/usr/bin/env python3
"""Bounded owner-run probes against an explicitly started application, never a benchmark."""
import argparse
import json
import os
import time
from datetime import date, datetime
from decimal import Decimal
from urllib.error import HTTPError
from urllib.request import Request, urlopen

# Independent SQL oracles operate only on the engineering-owned Financial database.
PROBES = (
    ("control-count", "How many accounts are recorded?", "SELECT count(*) FROM account", None),
    ("grounded-code", "How many loan contracts are finished and not paid?",
     "SELECT count(*) FROM loan WHERE status = 'B'", None),
    ("relationship", "How many distinct accounts have at least one loan?",
     "SELECT count(DISTINCT account_id) FROM loan WHERE account_id IS NOT NULL", None),
    ("denominator", "Among finished loans, what percentage are unpaid? Return one numeric value rounded to two decimal places.",
     "SELECT round(100.0 * count(*) FILTER (WHERE status = 'B') / NULLIF(count(*),0), 2) FROM loan WHERE status IN ('A','B')", None),
    ("null-order", "For accounts with a known district ID, show the first three district IDs in ascending order and the number of accounts in each.",
     "SELECT district_id, count(*) FROM account WHERE district_id IS NOT NULL GROUP BY district_id ORDER BY district_id LIMIT 3", None),
    ("ties", "List the first five loans by duration descending, breaking ties by loan ID ascending. Return loan ID and duration.",
     "SELECT loan_id, duration FROM loan ORDER BY duration DESC, loan_id ASC LIMIT 5", None),
    ("date-type", "For January through March 1998, show the sum of outgoing transaction amounts by month. Use the first day of each month as a date, ordered ascending.",
     "SELECT date_trunc('month',date)::date, sum(amount) FROM trans WHERE type='VYDAJ' AND date >= DATE '1998-01-01' AND date < DATE '1998-04-01' GROUP BY 1 ORDER BY 1", "date"),
    ("ambiguous-district", "Count clients by district. I could mean their home district or the district of their account; ask me which.",
     "SELECT district_id, count(*) FROM client WHERE district_id IS NOT NULL GROUP BY district_id ORDER BY district_id", None),
)

# Synthetic engineering probes for the final changes, independent of the
# evaluator's Development cases. Keep the historical Round 2 suite unchanged.
FINAL_PROBES = (
    PROBES[0],
    ('date-type', PROBES[6][1],
     "SELECT date_trunc('month',date)::date, sum(amount) FROM trans "
     "WHERE (type='VYDAJ' OR (type='VYBER' AND operation='VYBER')) "
     "AND date >= DATE '1998-01-01' AND date < DATE '1998-04-01' "
     'GROUP BY 1 ORDER BY 1', 'date'),
    PROBES[7],
) + (
    ('peer-average',
     'For the first five loans by ID whose account district is known and has at least one other loan, '
     'show loan ID and the average amount of the other loans in that district. Order by loan ID.',
     'SELECT l.loan_id, (SELECT avg(peer.amount) FROM loan peer '
     'JOIN account pa ON pa.account_id=peer.account_id '
     'WHERE pa.district_id=a.district_id AND peer.loan_id<>l.loan_id) '
     'FROM loan l JOIN account a ON a.account_id=l.account_id '
     'WHERE a.district_id IS NOT NULL AND EXISTS '
     '(SELECT 1 FROM loan peer JOIN account pa ON pa.account_id=peer.account_id '
     'WHERE pa.district_id=a.district_id AND peer.loan_id<>l.loan_id) '
     'ORDER BY l.loan_id LIMIT 5', None),
    ('repeated-groups',
     'For each account with standing orders, count destination pairs used by more than one order. '
     'A destination is the bank and recipient account pair; exclude incomplete pairs. '
     'Include only accounts with at least one repeated destination; show the first five account IDs '
     'and counts in ascending account ID order.',
     'SELECT account_id, count(*) FROM (SELECT account_id, bank_to, account_to '
     'FROM public."order" WHERE account_id IS NOT NULL AND bank_to IS NOT NULL '
     "AND bank_to <> '' AND account_to IS NOT NULL "
     'GROUP BY account_id, bank_to, account_to HAVING count(*)>1) repeated '
     'GROUP BY account_id ORDER BY account_id LIMIT 5', None),
    ('standing-insurance',
     'How many distinct accounts have an insurance standing order? Count recorded orders, not payments.',
     'SELECT count(DISTINCT account_id) FROM public."order" '
     "WHERE k_symbol='POJISTNE' AND account_id IS NOT NULL", None),
)


def api(base, suffix, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(base.rstrip('/') + '/api/runs' + suffix, data=data,
                      headers={'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=15) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f'application HTTP {exc.code}') from None


def normalized(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return str(Decimal(str(value)).normalize())
    if isinstance(value, list):
        return [normalized(x) for x in value]
    return value


def compare_rows(rows, expected):
    return [[normalized(x) for x in row] for row in rows] == [
        [normalized(x) for x in row] for row in expected]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true', help='Run up to 16 real engine requests')
    parser.add_argument('--base', default='http://127.0.0.1:18710')
    parser.add_argument('--output', required=True, help='Owner-controlled JSON output path')
    parser.add_argument('--profile', default='owner-live')
    parser.add_argument('--suite', choices=('round2', 'final'), default='round2')
    args = parser.parse_args()
    probes = FINAL_PROBES if args.suite == 'final' else PROBES
    if not args.execute:
        print(json.dumps({'probes': [p[0] for p in probes], 'engines': ['baseline', 'proposed'],
                          'max_initial_runs': len(probes) * 2, 'live_calls': 0}))
        return
    import psycopg
    from app.contracts.typed_values import decode_value
    dsn = os.environ['NL2DATA_FINANCIAL_CONNINFO']
    report = {'runs': [], 'notice': 'Independent SQL oracle; validator verdict is not an oracle.'}
    with psycopg.connect(dsn, autocommit=True) as conn:
        with conn.transaction():
            conn.execute('SET TRANSACTION READ ONLY')
            for engine in ('baseline', 'proposed'):
                for name, question, oracle, required_type in probes:
                    expected = conn.execute(oracle).fetchall() if oracle else None
                    run = api(args.base, '', {'engine': engine, 'target': 'financial',
                              'question': question, 'profile': args.profile})
                    run_id = run['run_id']
                    end = time.monotonic() + 90
                    while True:
                        run = api(args.base, '/' + run_id)
                        if run['status'] in ('COMPLETED', 'FAILED', 'WAITING'):
                            break
                        if time.monotonic() >= end:
                            raise TimeoutError('Run did not reach a terminal or waiting state')
                        time.sleep(1)
                    evidence = api(args.base, '/' + run_id + '/evidence')
                    entry = {'probe': name, 'engine': engine, 'run_id': run_id,
                             'status': run['status'], 'initial_action': run.get('initial_action'),
                             'terminal_action': run.get('terminal_action'),
                             'reason': run.get('outcome_reason'), 'profile': evidence.get('profile'),
                             'usage': evidence.get('usage_summary'), 'spans': evidence.get('spans')}
                    if name == 'ambiguous-district':
                        clarified = run['status'] == 'WAITING' and run.get('initial_action') == 'CLARIFY'
                        entry['clarification'] = (run.get('response') or {}).get('message')
                        entry['manual_check'] = 'Check that the question distinguishes home from account district.'
                        if clarified:
                            api(args.base, '/' + run_id + '/clarifications', {'reply': 'Use home district; exclude unknown districts and order by district ID.'})
                            end = time.monotonic() + 90
                            while True:
                                run = api(args.base, '/' + run_id)
                                if run['status'] in ('COMPLETED', 'FAILED', 'WAITING'):
                                    break
                                if time.monotonic() >= end:
                                    raise TimeoutError('Continuation did not reach a terminal state')
                                time.sleep(1)
                            evidence = api(args.base, '/' + run_id + '/evidence')
                            entry.update({'status': run['status'], 'terminal_action': run.get('terminal_action'),
                                          'profile': evidence.get('profile'), 'usage': evidence.get('usage_summary'),
                                          'spans': evidence.get('spans')})
                        entry['clarification_requested'] = clarified
                    if run['status'] == 'COMPLETED' and run.get('terminal_action') == 'ANSWER':
                        result = api(args.base, '/' + run_id + '/result')['result']
                        rows = [[decode_value(cell) for cell in row] for row in result['rows']]
                        same = compare_rows(rows, expected)
                        types_ok = required_type is None or result['columns'][0]['database_type'] == required_type
                        entry.update({'passed': same and types_ok and result['is_complete'],
                                      'rows_match': same, 'output_type_matches': types_ok,
                                      'result_id': evidence.get('delivered_result_id'),
                                      'selected_matches_delivered': evidence.get('selected_result_id') == evidence.get('delivered_result_id'),
                                      'response_message': run['response']['message'], 'result': result})
                        entry['passed'] = entry['passed'] and bool(entry['result_id']) and entry['selected_matches_delivered']
                        if name == 'ambiguous-district':
                            entry['passed'] = entry['passed'] and entry['clarification_requested']
                    else:
                        entry['passed'] = False
                    report['runs'].append(entry)
                    with open(args.output, 'w', encoding='utf-8') as out:
                        json.dump(report, out, ensure_ascii=False, indent=2)
                    print(f"{engine} {name}: {'PASS' if entry['passed'] else 'FAIL'} ({run_id})", flush=True)
    print('Review clarification wording, grounding, validator and correction trace separately.')


if __name__ == '__main__':
    main()
