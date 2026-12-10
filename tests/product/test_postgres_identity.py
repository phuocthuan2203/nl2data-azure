"""Managed identity is scoped and injected without persisting credentials."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from app.product.postgres_identity import POSTGRES_SCOPE, configure_postgres_identity, validate_product_database_config


def test_product_database_configuration_requires_tls_and_no_password():
    app = 'postgresql+psycopg://identity@database.example/app?sslmode=verify-full'
    financial = 'host=database.example user=identity dbname=financial sslmode=verify-full'
    validate_product_database_config(app, financial)
    for bad in ('postgresql+psycopg://identity@database.example/app',
                'postgresql+psycopg://identity:fixture@database.example/app?sslmode=verify-full'):
        with pytest.raises(ValueError):
            validate_product_database_config(bad, financial)
    with pytest.raises(ValueError):
        validate_product_database_config(app, 'host=database.example user=identity dbname=financial')


def test_token_is_requested_for_each_new_application_connection():
    value = uuid4().hex
    calls = []
    class Credential:
        def get_token(self, scope):
            calls.append(scope)
            return SimpleNamespace(token=value)
    engine = create_async_engine('postgresql+psycopg://identity@localhost/test')
    configure_postgres_identity(engine, Credential())
    options = {}
    engine.sync_engine.dialect.dispatch.do_connect(engine.sync_engine.dialect, None, [], options)
    assert options['password'] == value and calls == [POSTGRES_SCOPE]


def test_financial_executor_requests_token_without_embedding_it_in_conninfo(monkeypatch):
    import asyncio
    import psycopg
    from app.contracts.models import SqlRequest
    from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor

    value = uuid4().hex
    observed = {}
    class Credential:
        async def get_token(self, scope):
            observed['scope'] = scope
            return SimpleNamespace(token=value)
    async def connect(conninfo, **kwargs):
        observed['no_password_in_conninfo'] = value not in conninfo
        observed['injected'] = kwargs.get('password') == value
        raise psycopg.OperationalError('synthetic failure')
    monkeypatch.setattr(psycopg.AsyncConnection, 'connect', connect)
    executor = PostgresSqlExecutor(ExecutorConfig(target='financial', conninfo='dbname=financial'),
                                   credential=Credential())
    outcome = asyncio.run(executor.execute(SqlRequest(run_id=uuid4(), target='financial', sql='SELECT 1', timeout_seconds=2)))
    assert outcome.error.code == 'connection_error'
    assert observed == {'scope': POSTGRES_SCOPE, 'no_password_in_conninfo': True, 'injected': True}
