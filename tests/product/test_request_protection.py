"""Browser-origin protection and optional UI composition contract."""
from types import SimpleNamespace

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app.product.composition import configure_product
from app.product.request_protection import origin_of


def test_origin_parser_and_production_configuration():
    assert origin_of('https://example.test') == ('https', 'example.test', 443)
    assert origin_of('https://example.test:443') == origin_of('https://example.test')
    for value in ('null', '', 'https://example.test.evil', 'https://user@example.test',
                  'https://example.test:99999', 'https://example.test/path'):
        assert origin_of(value, origin_header=True) != origin_of('https://example.test')
    for origin in ('', 'http://example.test', 'https://example.test/path'):
        with pytest.raises(ValueError):
            configure_product(FastAPI(), SimpleNamespace(engines={}), None, browser_origin=origin)
    with pytest.raises(ValueError):
        configure_product(FastAPI(), SimpleNamespace(engines={}), None,
                          browser_origin='http://example.test', allow_insecure_local_origin=True)
    with pytest.raises(ValueError):
        configure_product(FastAPI(), SimpleNamespace(engines={}), None,
                          browser_origin='http://127.0.0.1:8098', allow_insecure_local_origin=True,
                          easy_auth_boundary_verified=True)


def test_origin_rejection_for_forms_json_htmx_and_optional_ui():
    app = FastAPI()
    router = APIRouter()
    seen = []
    @router.get('/')
    async def ui():
        return {'ui': 'mounted'}
    @router.post('/form')
    async def form():
        seen.append('mutation')
        return {'ok': True}
    configure_product(app, SimpleNamespace(engines={}), None,
                      browser_origin='https://example.test', ui_router=router)
    with TestClient(app, base_url='https://example.test') as client:
        assert client.get('/').json() == {'ui': 'mounted'}
        assert client.post('/form', headers={'Origin': 'https://example.test'}, data={'q': 'x'}).status_code == 200
        assert client.post('/form', headers={'Referer': 'https://example.test/page'}, json={}).status_code == 200
        assert client.post('/form', headers={'Origin': 'https://example.test', 'HX-Request': 'true'}, data={}).status_code == 200
        assert client.post('/form').status_code == 403
        assert client.post('/form', headers={'Origin': 'null', 'Referer': 'https://example.test/'}).status_code == 403
        assert client.post('/form', headers={'Origin': 'https://evil.test', 'Referer': 'https://example.test/'}).status_code == 403
        assert client.post('/form', headers={'Referer': 'https://example.test.evil/page'}).status_code == 403
        assert client.post('/form', headers={'Origin': 'https://example.test', 'X-Forwarded-Host': 'evil.test'}, json={}).status_code == 200
        assert client.post('/form', headers=[('Origin', 'https://example.test'), ('Origin', 'https://evil.test')]).status_code == 403
        assert len(seen) == 4


def test_product_startup_requires_https_origin(monkeypatch):
    from app.main import create_app
    monkeypatch.setenv('NL2DATA_RUNTIME_MODE', 'product')
    monkeypatch.setenv('NL2DATA_PRODUCT_IDENTITY_BOUNDARY', 'easy-auth-private-ingress')
    monkeypatch.delenv('NL2DATA_PRODUCT_ORIGIN', raising=False)
    with pytest.raises(ValueError, match='HTTPS product origin'):
        create_app()
    monkeypatch.setenv('NL2DATA_PRODUCT_ORIGIN', 'http://127.0.0.1:8098')
    with pytest.raises(ValueError, match='HTTPS product origin'):
        create_app()


def test_production_never_uses_development_identity(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from httpx import ASGITransport, AsyncClient
    from app import main

    monkeypatch.setenv('NL2DATA_RUNTIME_MODE', 'product')
    monkeypatch.setenv('NL2DATA_PRODUCT_IDENTITY_BOUNDARY', 'easy-auth-private-ingress')
    monkeypatch.setenv('NL2DATA_PRODUCT_ORIGIN', 'https://product.example')
    monkeypatch.setenv('NL2DATA_PRODUCT_DEV_DATABASE_URL', 'unused')
    monkeypatch.setenv('AZURE_CLIENT_ID', '00000000-0000-0000-0000-000000000001')
    monkeypatch.setenv('NL2DATA_FINANCIAL_AZURE_CLIENT_ID', '00000000-0000-0000-0000-000000000002')
    monkeypatch.setenv('NL2DATA_APP_DATABASE_URL', 'postgresql+psycopg://fixture@127.0.0.1/fixture?sslmode=verify-full')
    monkeypatch.setenv('NL2DATA_FINANCIAL_CONNINFO', 'host=localhost user=fixture dbname=financial sslmode=verify-full')
    monkeypatch.setenv('AZURE_OPENAI_ENDPOINT', 'https://fixture.invalid')
    monkeypatch.setenv('NL2DATA_SEARCH_MODE', 'hybrid')
    monkeypatch.setenv('NL2DATA_GRAPH_MODE', 'cosmos')
    monkeypatch.setenv('AZURE_SEARCH_ENDPOINT', 'https://fixture.invalid')
    monkeypatch.setenv('AZURE_SEARCH_INDEX', 'fixture')
    monkeypatch.setenv('NL2DATA_GREMLIN_CLIENT_FACTORY', 'app.integrations.gremlin.client:create_client')
    monkeypatch.setattr(main, 'AzureCliCredential', lambda: SimpleNamespace())
    monkeypatch.setattr(main, 'ManagedIdentityCredential', lambda **kwargs: SimpleNamespace())
    monkeypatch.setattr(main, 'SyncManagedIdentityCredential', lambda **kwargs: SimpleNamespace())
    monkeypatch.setattr(main, 'azure_client', lambda *args: SimpleNamespace())
    ui = APIRouter()
    @ui.get("/")
    async def shell():
        return {"shell": "fixture"}
    app = main.create_app(product_ui_router=ui)

    async def run():
        async with AsyncClient(transport=ASGITransport(app=app), base_url='https://product.example') as client:
            assert (await client.get('/')).json() == {'shell': 'fixture'}
            assert (await client.get('/api/me', headers={'X-Dev-Identity': 'admin'})).status_code == 401
            assert (await client.post('/runs', headers={'Origin': 'https://product.example'})).status_code == 404
    asyncio.run(run())


def test_product_rejects_fixture_graph_and_schema_only(monkeypatch):
    from app.main import create_app
    monkeypatch.setenv('NL2DATA_RUNTIME_MODE', 'product')
    monkeypatch.setenv('NL2DATA_PRODUCT_IDENTITY_BOUNDARY', 'easy-auth-private-ingress')
    monkeypatch.setenv('NL2DATA_PRODUCT_ORIGIN', 'https://product.example')
    for mode, graph in [('schema-only', 'disabled'), ('hybrid', 'fixture')]:
        monkeypatch.setenv('NL2DATA_SEARCH_MODE', mode)
        monkeypatch.setenv('NL2DATA_GRAPH_MODE', graph)
        with pytest.raises(ValueError, match='requires hybrid Search and Cosmos'):
            create_app()
