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
        assert "/.auth/login/google" in page.text
        assert "Wireframe preview" not in page.text
        assert client.get("/product-assets/product.css").status_code == 200
        script = client.get("/product-assets/product.js")
        assert script.status_code == 200
        assert "/api/me" in script.text
        assert "/api/admin/overview" in script.text
        assert client.get("/product-assets/other.js").status_code == 404


def test_account_fragment_requires_identity_and_escapes_values():
    from types import SimpleNamespace

    from app.product.identity.easy_auth import get_identity
    from app.product.users.api import current_principal, get_user_service

    app = FastAPI()
    app.include_router(router)
    app.state.product_easy_auth_trusted = True
    with TestClient(app) as client:
        assert client.get("/product/fragments/account").status_code == 401

    class Service:
        async def me(self, principal):
            return {
                "email": "<script>alert(1)</script>",
                "role": "USER",
                "status": "ACTIVE",
                "credits": 3,
            }

    app.dependency_overrides[get_identity] = lambda: SimpleNamespace(display_name="<img src=x>")
    app.dependency_overrides[current_principal] = lambda: object()
    app.dependency_overrides[get_user_service] = lambda: Service()
    with TestClient(app) as client:
        response = client.get("/product/fragments/account")
        assert response.status_code == 200
        assert "&lt;script&gt;" in response.text
        assert "&lt;img src=x&gt;" in response.text
        assert "<script>" not in response.text


def test_wireframe_styles_match_approved_references():
    from pathlib import Path
    import re

    root = Path(__file__).resolve().parents[3]
    references = root / "docs/design/t3-wireframes"
    templates = root / "app/web/templates/product"
    for template, reference in [
        ("index.html", "nl2data-login-wireframe.html"),
        ("user.html", "nl2data-user-wireframe.html"),
        ("admin.html", "nl2data-admin-wireframe.html"),
    ]:
        approved = re.search(r"<style>(.*?)</style>", (references / reference).read_text(), re.S)
        implemented = re.search(r"<style>(.*?)</style>", (templates / template).read_text(), re.S)
        assert approved and implemented
        assert implemented.group(1) == approved.group(1)
