"""The product migration runner accepts an externally authenticated connection."""
import os
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

URL = os.environ.get('T0_MIGRATION_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='disposable migration database required')


def test_external_connection_migration_commits():
    assert URL.rsplit('/', 1)[-1] == 'product_migration_test'
    engine = create_engine(URL)
    try:
        config = Config()
        config.set_main_option('script_location', 'migrations')
        with engine.begin() as connection:
            config.attributes['connection'] = connection
            command.upgrade(config, 'head')
        with engine.connect() as connection:
            assert connection.scalar(text('select version_num from alembic_version')) == '0050_user_display_name'
    finally:
        engine.dispose()
