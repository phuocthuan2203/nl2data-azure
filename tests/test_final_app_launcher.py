"""Offline checks for the owner-operated confined application launcher."""
import importlib.util
from pathlib import Path

import pytest


def launcher():
    spec = importlib.util.spec_from_file_location('final_app_launcher', Path('scripts/final_app_launcher.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_only_runtime_configuration_is_inherited():
    module = launcher()
    original = {'NL2DATA_GRAPH_MODE': 'cosmos', 'PGPASSFILE': 'file',
                'COSMOS_GREMLIN_KEY': 'synthetic', 'AZURE_OPENAI_ENDPOINT': 'synthetic',
                'HOME': 'excluded', 'UNRELATED_SECRET': 'excluded'}
    assert module.allowed_environment(original) == {key: original[key] for key in (
        'NL2DATA_GRAPH_MODE', 'PGPASSFILE', 'COSMOS_GREMLIN_KEY', 'AZURE_OPENAI_ENDPOINT')}


def test_private_root_and_symlink_are_rejected(tmp_path, monkeypatch):
    module = launcher()
    private = tmp_path / 'private'
    private.mkdir()
    (private / 'sentinel').write_text('synthetic')
    alias = tmp_path / 'alias'
    alias.symlink_to(private, target_is_directory=True)
    monkeypatch.setattr(module, 'PRIVATE_ROOT', private)
    with pytest.raises(ValueError):
        module.safe_path(alias / 'sentinel', kind='source')
    assert module.safe_path(tmp_path, kind='source') == tmp_path


def test_probe_output_requires_private_directory(tmp_path):
    module = launcher()
    output = tmp_path / 'results'
    output.mkdir(mode=0o700)
    assert module.probe_output_dir(output) == output
    output.chmod(0o755)
    with pytest.raises(ValueError):
        module.probe_output_dir(output)
