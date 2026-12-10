"""Install owner-verified initial price records into the product database."""

import argparse
import asyncio
import os
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from app.product.admin.cost import Price
from app.product.admin.schema import PriceRecord
from app.product.admin.service import AdminService, _audit
from app.product.contracts import AccountStatus, Principal, Role

SET = 'azure-global-standard-20261209-v1'
COMMON = dict(provider='azure', currency='USD', billing_unit_tokens=1000,
              source='https://prices.azure.com/api/retail/prices', region='koreacentral',
              deployment_type='GlobalStandard', pricing_set=SET, verified_on='2026-12-09')
INITIAL_PRICES = (
    Price(**COMMON, model='gpt-4.1-mini', model_version='2025-04-14',
          deployment='gpt-4.1-mini', category='chat', version=SET + '-chat',
          effective_at=datetime(2025, 4, 1, tzinfo=UTC), input_rate=Decimal('0.0004'),
          cached_input_rate=Decimal('0.0001'), output_rate=Decimal('0.0016'),
          verification_status='region_verified', reference_region='koreacentral',
          meter_ids=('14ca4bf1-4076-5640-8b3c-09fba8685117',
                     'da3f3796-49dd-58f6-9b44-02cc28732bd9',
                     '34fd2b05-c77b-5cb3-b82f-191cc3c7600d'),
          verification_note='Korea Central consumption meters: input, cached input, output.'),
    Price(**COMMON, model='text-embedding-3-small', model_version='1',
          deployment='text-embedding-3-small', category='embedding', version=SET + '-embedding',
          effective_at=datetime(2024, 6, 1, tzinfo=UTC), input_rate=Decimal('0.00002'),
          cached_input_rate=None, output_rate=None, verification_status='cross_region_reference',
          reference_region='japaneast', meter_ids=('57bf3713-b8b7-53c3-b09a-615dd27bf8e2',),
          verification_note='Global Standard reference; 18 regional meters share this rate; no Korea Central meter returned.'),
)


async def install_initial_prices(engine, actor_id: UUID) -> int:
    service = AdminService(engine, ())
    actor = Principal(actor_id, Role.ADMIN, AccountStatus.ACTIVE)
    inserted = 0
    async with service.sessions.begin() as session:
        await service._lock_settings(session)
        await service._actor(session, actor, lock=True)
        for price in INITIAL_PRICES:
            values = asdict(price)
            if values['meter_ids'] is not None:
                values['meter_ids'] = list(values['meter_ids'])
            existing = await session.get(PriceRecord, price.version)
            if existing is not None:
                if any(getattr(existing, key) != value for key, value in values.items()):
                    raise ValueError('existing price version differs from approved configuration')
                continue
            conflicting = await session.scalar(select(PriceRecord.version).where(
                PriceRecord.provider == price.provider, PriceRecord.model == price.model,
                PriceRecord.deployment == price.deployment, PriceRecord.category == price.category,
                PriceRecord.effective_at == price.effective_at))
            if conflicting:
                raise ValueError('an existing price conflicts with approved historical version')
            later = await session.scalar(select(PriceRecord.version).where(
                PriceRecord.provider == price.provider, PriceRecord.model == price.model,
                PriceRecord.deployment == price.deployment, PriceRecord.category == price.category).limit(1))
            if later:
                raise ValueError('existing price history must be reconciled before initialization')
            session.add(PriceRecord(**values))
            _audit(session, actor, 'admin.price.initialize', details={'version': price.version})
            inserted += 1
    return inserted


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
        print(f'Initialized {await install_initial_prices(engine, actor_id)} approved price records')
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
