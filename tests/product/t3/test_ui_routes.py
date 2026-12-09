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


def test_wireframe_markup_structure_matches_approved_references():
    from html.parser import HTMLParser
    from pathlib import Path

    class Tags(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tags = []
            self.in_script = False

        def handle_starttag(self, tag, attrs):
            if tag == "script":
                self.in_script = True
            elif not self.in_script:
                self.tags.append(("start", tag))

        def handle_endtag(self, tag):
            if tag == "script":
                self.in_script = False
            elif not self.in_script:
                self.tags.append(("end", tag))

    root = Path(__file__).resolve().parents[3]
    for template, reference in [
        ("index.html", "nl2data-login-wireframe.html"),
        ("user.html", "nl2data-user-wireframe.html"),
        ("admin.html", "nl2data-admin-wireframe.html"),
    ]:
        approved, actual = Tags(), Tags()
        approved.feed((root / "docs/design/t3-wireframes" / reference).read_text())
        actual.feed((root / "app/web/templates/product" / template).read_text())
        assert actual.tags == approved.tags


def test_embedded_evidence_css_matches_approved_wireframe():
    import json
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    source = (root / "docs/design/t3-wireframes/nl2data-user-wireframe.html").read_text()
    encoded = source.split("frame.srcdoc=", 1)[1]
    original, _ = json.JSONDecoder().raw_decode(encoded)
    template = (root / "app/web/static/product/evidence-template.html").read_text()
    assert re.search(r"<style>(.*?)</style>", original, re.S).group(1) == re.search(
        r"<style>(.*?)</style>", template, re.S
    ).group(1)
