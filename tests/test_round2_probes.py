"""Offline checks for the owner-operated Round 2 probe catalog."""
import importlib.util
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

from pglast import parse_sql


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
