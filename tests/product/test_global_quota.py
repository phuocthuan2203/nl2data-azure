"""Verify global lifetime admission under competing transactions."""
import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import ExecutionProfile, StartRequest
from app.persistence.schema import Run
from app.persistence.store import Store
from app.product.admission.service import AdmissionClosed, ProductAdmission
from app.product.admin.schema import AdminSettings
from app.product.admin.service import AdminService
from app.product.contracts import AccountStatus, Principal, Role
from app.product.schema import Admission, Settings, User

URL = os.environ.get('T0_GLOBAL_QUOTA_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='disposable quota PostgreSQL required')


def test_last_global_slot_is_atomic():
    assert URL.rsplit('/', 1)[-1] == 'quota_test'
    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        user_ids = [uuid4(), uuid4()]
        admin_id = uuid4()
        now = datetime.now(UTC)
        async with store.sessions.begin() as s:
            s.add(Settings(id=1, admission_enabled=True))
            s.add(AdminSettings(id=1, initial_credits=30, enabled_engines=['baseline', 'proposed']))
            s.add(User(id=admin_id, provider='google', subject=str(admin_id), role='ADMIN', status='ACTIVE', credits=30, created_at=now))
            for uid in user_ids:
                s.add(User(id=uid, provider='google', subject=str(uid), role='USER', status='ACTIVE', credits=30, created_at=now))
            await s.flush()
            for i in range(299):
                rid = uuid4()
                s.add(Run(run_id=rid, owner_id=str(user_ids[0]), status='COMPLETED', context={}, created_at=now))
                await s.flush()
                s.add(Admission(user_id=user_ids[0], key=f'old-{i}', request_hash='old', run_id=rid))
        profile = ExecutionProfile(name='test', version='1', model='test', max_clarification_turns=1,
            max_correction_attempts=1, sql_timeout_seconds=1, processing_timeout_seconds=5,
            knowledge_version='1', data_version='1', prompt_version='1')
        manager = RunManager(store, {'baseline': object(), 'proposed': object()}, {'test': profile})
        service = ProductAdmission(manager)
        request = StartRequest(engine='baseline', target='financial', question='Question?', profile='test')
        principals = [Principal(uid, Role.USER, AccountStatus.ACTIVE) for uid in user_ids]
        results = await asyncio.gather(*(service._persist(p, request.model_copy(update={'engine': engine}), 'new', 'same', True)
            for p, engine in zip(principals, ('baseline', 'proposed'))), return_exceptions=True)
        assert sum(isinstance(r, AdmissionClosed) for r in results) == 1
        assert sum(isinstance(r, tuple) for r in results) == 1
        winner = principals[next(i for i, r in enumerate(results) if isinstance(r, tuple))]
        duplicate = await service._persist(winner, request, 'new', 'same', True)
        assert duplicate[1] is False
        async with store.sessions() as s:
            assert await s.scalar(select(func.count()).select_from(Admission)) == 300
            assert sum((await s.scalars(select(User.credits).where(User.id.in_(user_ids)))).all()) == 59
        admin = Principal(admin_id, Role.ADMIN, AccountStatus.ACTIVE)
        settings = AdminService(db, {'baseline', 'proposed'})
        assert (await settings.settings(admin))['admission_consumed'] == 300
        await settings.change_settings(admin, admission_limit=301)
        assert (await service._persist(winner, request, 'next', 'same', True))[1] is True
        with pytest.raises(Exception) as denied:
            await settings.change_settings(admin, admission_limit=300)
        assert denied.value.status_code == 422
        await db.dispose()
    asyncio.run(run())
