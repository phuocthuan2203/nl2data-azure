"""Exercise the synthetic local product composition without Azure."""
import asyncio
import os

import pytest
from httpx import ASGITransport, AsyncClient

from app.product.dev import create_dev_app

URL = os.environ.get('T0_DEV_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='disposable local product database required')


def test_local_product_development_lifespan():
    assert URL.rsplit('/', 1)[-1] == 'product_dev_disposable'
    async def run():
        app = create_dev_app(URL)
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
                assert (await client.get('/api/me')).status_code == 401
                admin = {'X-Dev-Identity': 'admin'}
                user = {'X-Dev-Identity': 'user'}
                assert (await client.get('/api/me', headers=admin)).json()['role'] == 'ADMIN'
                assert (await client.patch('/api/admin/settings', headers=admin, json={
                    'admission_enabled': True, 'enabled_engines': ['fixture']})).status_code == 200
                assert (await client.get('/api/me', headers=user)).json()['credits'] == 30
                response = await client.post('/api/runs', headers=user | {'Idempotency-Key': 'dev'},
                    json={'engine': 'fixture', 'profile': 'fixture', 'target': 'financial', 'question': 'refuse'})
                assert response.status_code == 202
                async with asyncio.timeout(5):
                    while True:
                        view = await client.get('/api/runs/' + response.json()['run_id'], headers=user)
                        if view.json()['status'] == 'COMPLETED':
                            assert view.json()['terminal_action'] == 'REFUSE'
                            break
                        await asyncio.sleep(.01)
    asyncio.run(run())
