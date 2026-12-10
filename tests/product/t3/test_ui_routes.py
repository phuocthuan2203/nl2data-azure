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
        assert "/.auth/login/google" in client.get("/product-assets/login-wireframe.js").text
        assert "Wireframe preview" not in page.text
        assert client.get("/product/user").status_code == 200
        assert client.get("/product/admin").status_code == 200
        user_script = client.get("/product-assets/user-wireframe.js")
        admin_script = client.get("/product-assets/admin-wireframe.js")
        assert user_script.status_code == admin_script.status_code == 200
        assert "/api/runs" in user_script.text
        assert "/api/admin/overview" in admin_script.text
        assert client.get("/product-assets/other.js").status_code == 404
        assert client.get("/product-assets/product.js").status_code == 404
        assert "X-T3-Local-Review" not in client.get("/product-assets/wireframe-common.js").text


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
        approved_css = approved.group(1)
        if template == "admin.html":
            for width in ("62%", "16%", "12%", "10%"):
                approved_css = approved_css.replace("width:" + width, "width:0%", 1)
        assert implemented.group(1) == approved_css


def test_product_templates_keep_product_controls_without_preview_utilities():
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "app/web/templates/product"
    login = (root / "index.html").read_text()
    user = (root / "user.html").read_text()
    admin = (root / "admin.html").read_text()
    assert 'id="google"' in login and 'id="role"' not in login
    assert 'id="question-form"' in user and 'id="trace-toggle"' in user
    assert 'id="quota-dialog"' in admin and 'id="account-dialog"' in admin
    for document in (login, user, admin):
        assert '<div class="preview">' not in document
        assert "Interactive wireframe" not in document
        assert "Wireframe only" not in document


def test_embedded_evidence_css_matches_approved_wireframe():
    import json
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    source = (root / "docs/design/t3-wireframes/nl2data-user-wireframe.html").read_text()
    encoded = source.split("frame.srcdoc=", 1)[1]
    original, _ = json.JSONDecoder().raw_decode(encoded)
    template = (root / "app/web/static/product/evidence-template.html").read_text()
    approved_css = re.search(r"<style>(.*?)</style>", original, re.S).group(1)
    for flex in ("0.12", "4.86", "1.44"):
        approved_css = approved_css.replace("flex:" + flex + " 1 0", "flex:0 0 0", 1)
    assert approved_css == re.search(r"<style>(.*?)</style>", template, re.S).group(1)
