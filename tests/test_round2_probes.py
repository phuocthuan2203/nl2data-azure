"""Offline checks for the owner-operated Round 2 probe catalog."""
import importlib.util
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

from pglast import parse_sql
import psycopg
import pytest


def load_probes():
    spec = importlib.util.spec_from_file_location('round2_probe', Path('tools/round2/probe.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_catalog_is_bounded_and_has_independent_sql():
    module = load_probes()
    assert len(module.PROBES) == 8
    assert len({probe[0] for probe in module.PROBES}) == 8
    assert all(probe[2].startswith('SELECT ') for probe in module.PROBES)
    assert {'grounded-code', 'relationship', 'denominator', 'null-order', 'ties',
            'date-type', 'ambiguous-district'} <= {p[0] for p in module.PROBES}


def test_oracle_compares_order_and_numeric_values_without_hiding_errors():
    module = load_probes()
    assert module.compare_rows([(Decimal('2.00'),), (3,)], [(2,), (Decimal('3.0'),)])
    assert not module.compare_rows([(3,), (2,)], [(2,), (3,)])
    assert not module.compare_rows([(None,)], [(0,)])


def test_probe_entrypoints_default_to_no_live_calls(tmp_path):
    for name in ('probe.py', 'validator_probe.py'):
        output = tmp_path / f'{name}.json'
        subprocess.run([sys.executable, f'tools/round2/{name}', '--output', str(output)],
                       check=True, capture_output=True, text=True)
        assert not output.exists()


def test_final_probes_are_bounded_and_oracles_parse(tmp_path):
    module = load_probes()
    assert {p[0] for p in module.FINAL_PROBES} == {
        'control-count', 'date-type', 'ambiguous-district',
        'peer-average', 'repeated-groups', 'standing-insurance',
    }
    for _, _, sql, _ in module.FINAL_PROBES:
        assert len(parse_sql(sql)) == 1
    date_oracle = next(p[2] for p in module.FINAL_PROBES if p[0] == 'date-type')
    assert "type='VYBER' AND operation='VYBER'" in date_oracle
    output = tmp_path / 'final.json'
    result = subprocess.run([sys.executable, 'tools/round2/probe.py', '--suite', 'final',
                             '--output', str(output)], check=True, capture_output=True, text=True)
    assert '"max_initial_runs": 12' in result.stdout
    assert not output.exists()


@pytest.mark.skipif(not os.environ.get('NL2DATA_PROBE_TEST_CONNINFO'),
                    reason='disposable PostgreSQL required for synthetic oracle fixtures')
def test_final_oracles_on_discriminating_synthetic_data():
    module = load_probes()
    oracles = {name: sql for name, _, sql, _ in module.FINAL_PROBES}
    repeated = (
        "WITH fixture_orders(account_id,bank_to,account_to) AS (VALUES "
        "(10,'A',1),(10,'A',1),(10,'A',1),(10,'B',2),(10,'B',2),"
        "(10,'C',3),(20,'D',4),(30,NULL,5)) "
        + oracles['repeated-groups'].replace('public."order"', 'fixture_orders')
    )
    dates = (
        "WITH fixture_trans(date,type,operation,amount) AS (VALUES "
        "(DATE '1998-01-10','VYDAJ','OTHER',10),"
        "(DATE '1998-01-11','VYBER','VYBER',5),"
        "(DATE '1998-01-12','VYBER','OTHER',100),"
        "(DATE '1998-02-01','PRIJEM','OTHER',100),"
        "(DATE '1998-03-01','VYDAJ','OTHER',7)) "
        + oracles['date-type'].replace('FROM trans ', 'FROM fixture_trans ')
    )
    with psycopg.connect(os.environ['NL2DATA_PROBE_TEST_CONNINFO'],
                         options='-c default_transaction_read_only=on') as conn:
        assert conn.execute(repeated).fetchall() == [(10, 2)]
        result = conn.execute(dates)
        assert result.description[0].type_code == 1082  # PostgreSQL DATE
        assert [(str(day), amount) for day, amount in result.fetchall()] == [
            ('1998-01-01', 15), ('1998-03-01', 7),
        ]
