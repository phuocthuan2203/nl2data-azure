"""Contract tests for the composition-ready product UI shell."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.product.ui.routes import router


def test_ui_shell_and_allowlisted_assets():
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert "Continue with Google" in page.text
        assert '/.auth/login/google' in page.text
        assert 'Wireframe preview' not in page.text
        assert client.get('/product-assets/product.css').status_code == 200
        script = client.get('/product-assets/product.js')
        assert script.status_code == 200
        assert '/api/me' in script.text
        assert '/api/admin/overview' in script.text
        assert client.get('/product-assets/other.js').status_code == 404
