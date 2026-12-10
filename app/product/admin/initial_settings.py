"""Initialize product settings once after verified administrator bootstrap."""
import argparse
import asyncio
import os
from uuid import UUID

from sqlalchemy.ext.asyncio import create_async_engine

from app.product.admin.schema import AdminSettings
from app.product.admin.service import AdminService, _audit
from app.product.contracts import AccountStatus, Principal, Role


async def initialize_settings(engine, actor_id: UUID) -> bool:
    service = AdminService(engine, {'baseline', 'proposed'})
    actor = Principal(actor_id, Role.ADMIN, AccountStatus.ACTIVE)
    async with service.sessions.begin() as session:
        shared = await service._lock_settings(session)
        await service._actor(session, actor, lock=True)
        if await session.get(AdminSettings, 1) is not None:
            return False
        session.add(AdminSettings(id=1, initial_credits=30, enabled_engines=['baseline', 'proposed']))
        shared.admission_enabled = False
        _audit(session, actor, 'admin.settings.initialize', details={
            'initial_credits': 30, 'enabled_engines': ['baseline', 'proposed'],
            'admission_enabled': False})
    return True


async def _run(actor_id):
    from azure.identity import ManagedIdentityCredential
    from app.product.postgres_identity import configure_postgres_identity, validate_product_database_config

    credential = None
    engine = create_async_engine(os.environ['NL2DATA_APP_DATABASE_URL'])
    if os.environ.get('NL2DATA_RUNTIME_MODE') == 'product':
        validate_product_database_config(os.environ['NL2DATA_APP_DATABASE_URL'],
                                         os.environ['NL2DATA_FINANCIAL_CONNINFO'])
        credential = ManagedIdentityCredential(client_id=os.environ['AZURE_CLIENT_ID'])
        configure_postgres_identity(engine, credential)
    try:
        print('Settings initialized' if await initialize_settings(engine, actor_id) else 'Settings already exist')
    finally:
        await engine.dispose()
        if credential is not None:
            credential.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--actor-id', type=UUID, required=True)
    args = parser.parse_args()
    asyncio.run(_run(args.actor_id))


if __name__ == '__main__':
    main()
