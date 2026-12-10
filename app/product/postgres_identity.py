"""Inject refreshed managed identity tokens into PostgreSQL connections."""

from sqlalchemy import event
from sqlalchemy.engine import make_url
from psycopg.conninfo import conninfo_to_dict

POSTGRES_SCOPE = 'https://ossrdbms-aad.database.windows.net/.default'


def validate_product_database_config(application_url: str, financial_conninfo: str) -> None:
    application = make_url(application_url)
    financial = conninfo_to_dict(financial_conninfo)
    if (application.password is not None or application.query.get('sslmode') != 'verify-full'
            or not application.host or not application.username):
        raise ValueError('Product application database requires passwordless verify-full TLS')
    if (financial.get('password') is not None or financial.get('sslmode') != 'verify-full'
            or not financial.get('host') or not financial.get('user')):
        raise ValueError('Product Financial database requires passwordless verify-full TLS')


def configure_postgres_identity(engine, credential):
    @event.listens_for(engine.sync_engine, 'do_connect')
    def authenticate(dialect, connection_record, cargs, cparams):
        cparams['password'] = credential.get_token(POSTGRES_SCOPE).token
