"""Migrate product storage after an operator-created backup, using Entra identity."""
import argparse
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from azure.identity import DefaultAzureCredential
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url

from app.product.postgres_identity import POSTGRES_SCOPE


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--backup-file', required=True)
    args = parser.parse_args()
    backup = Path(args.backup_file)
    if not backup.is_file() or backup.stat().st_size == 0:
        raise SystemExit('A non-empty database backup is required')
    url = make_url(os.environ['NL2DATA_APP_DATABASE_URL'])
    if url.password is not None or not url.host or not url.username or url.query.get('sslmode') != 'verify-full':
        raise SystemExit('Database requires passwordless verify-full TLS')
    credential = DefaultAzureCredential(exclude_interactive_browser_credential=True)
    engine = create_engine(url)

    @event.listens_for(engine, 'do_connect')
    def authenticate(dialect, connection_record, cargs, cparams):
        cparams['password'] = credential.get_token(POSTGRES_SCOPE).token

    try:
        config = Config()
        config.set_main_option('script_location', 'migrations')
        with engine.begin() as connection:
            config.attributes['connection'] = connection
            command.upgrade(config, 'head')
    finally:
        engine.dispose()
        credential.close()


if __name__ == '__main__':
    main()
