from uuid import uuid4

from fastapi import FastAPI
import asyncio

from httpx import ASGITransport, AsyncClient

from app.product.admin.api import current_principal, router
from app.product.contracts import AccountStatus, Principal, Role


def test_every_admin_route_rejects_non_admin_and_identity_fails_closed():
    app = FastAPI()
    app.include_router(router)
    paths = [("GET", "/api/admin/users"), ("GET", f"/api/admin/users/{uuid4()}"),
             ("PATCH", f"/api/admin/users/{uuid4()}"), ("GET", "/api/admin/settings"),
             ("PATCH", "/api/admin/settings"), ("GET", "/api/admin/prices"),
             ("POST", "/api/admin/prices"), ("GET", "/api/admin/runs"),
             ("GET", f"/api/admin/runs/{uuid4()}"), ("GET", "/api/admin/overview"),
             ("GET", "/api/admin/usage"), ("GET", "/api/admin/costs")]
    async def run():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/api/admin/users")).status_code == 503
            async def user():
                return Principal(uuid4(), Role.USER, AccountStatus.ACTIVE)
            app.dependency_overrides[current_principal] = user
            for method, path in paths:
                assert (await client.request(method, path, json={})).status_code == 403, path
    asyncio.run(run())


def test_money_serializes_as_decimal_strings():
    from decimal import Decimal
    from app.product.admin.api import monetary_response
    response = monetary_response({"cost": Decimal("0.1234567890123456789")})
    assert response.body == b'{"cost":"0.1234567890123456789"}'
