"""Run only against a backed-up disposable local product database."""

import os
import time
from uuid import uuid4

import pytest
from fastapi import Header
from fastapi.testclient import TestClient

from app.product.contracts import VerifiedIdentity
from app.product.dev import create_dev_app
from app.product.identity.easy_auth import IdentityProfile, get_identity
from app.product.ui.routes import router

URL = os.environ.get("T3_UI_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="disposable product database required")


def test_ui_and_owner_run_lifecycle():
    assert URL.rsplit("/", 1)[-1] == "product_dev_disposable"
    app = create_dev_app(URL, ui_router=router)
    local_identity = app.dependency_overrides[get_identity]

    async def identity(x_dev_identity: str = Header(default="")):
        if x_dev_identity == "cross":
            return IdentityProfile(
                VerifiedIdentity("google", "t3-cross", "cross@example.test", True), None
            )
        return await local_identity(x_dev_identity)

    app.dependency_overrides[get_identity] = identity
    admin, user, other = ({"X-Dev-Identity": x} for x in ("admin", "user", "cross"))
    with TestClient(app, base_url="http://127.0.0.1:8098",
                    headers={"Origin": "http://127.0.0.1:8098"}) as client:
        assert client.get("/", headers=user).status_code == 200
        assert client.get("/product/fragments/account", headers=user).status_code == 200
        assert client.get("/api/admin/users", headers=user).status_code == 403
        config = client.patch(
            "/api/admin/settings",
            headers=admin,
            json={"admission_enabled": True, "enabled_engines": ["fixture"]},
        )
        assert config.status_code == 200
        before = client.get("/api/me", headers=user).json()["credits"]
        key = str(uuid4())
        headers = user | {"Idempotency-Key": key}
        payload = {
            "engine": "fixture",
            "profile": "fixture",
            "target": "financial",
            "question": "clarify",
        }
        first = client.post("/api/runs", headers=headers, json=payload)
        assert first.status_code == 202
        run_id = first.json()["run_id"]
        assert client.post("/api/runs", headers=headers, json=payload).json()["run_id"] == run_id

        def wait_for(status):
            for _ in range(100):
                result = client.get(f"/api/runs/{run_id}", headers=user)
                if result.json()["status"] == status:
                    return
                time.sleep(0.05)
            pytest.fail(f"Run did not reach {status}")

        wait_for("WAITING")
        assert client.get("/api/me", headers=user).json()["credits"] == before - 1
        assert (
            client.post(
                f"/api/runs/{run_id}/clarifications", headers=user, json={"reply": "yes"}
            ).status_code
            == 202
        )
        wait_for("COMPLETED")
        assert client.get("/api/me", headers=user).json()["credits"] == before - 1
        assert (
            client.get(f"/api/runs/{run_id}/result", headers=user).json()["result"]["row_count"]
            == 105
        )
        assert client.get(f"/api/runs/{run_id}/usage", headers=user).status_code == 200
        assert client.get(f"/api/runs/{run_id}", headers=other).status_code == 404
