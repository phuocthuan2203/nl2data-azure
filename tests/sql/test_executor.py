"""Integration tests require the assignment-owned Financial PostgreSQL."""
import asyncio
import os
from decimal import Decimal
from uuid import uuid4

import pytest

from app.contracts.models import ExecutionStatus, SqlRequest
from app.contracts.typed_values import decode_value
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor, validate_sql


@pytest.mark.parametrize('sql', [
    'DELETE FROM account', 'SELECT 1; SELECT 2',
    'WITH x AS (DELETE FROM account RETURNING *) SELECT * FROM x',
    'SELECT * INTO temp_table FROM account', 'SELECT * FROM account FOR UPDATE',
    'SELECT pg_catalog.set_config(\'role\',\'postgres\',false)',
    'SELECT public.count(*) FROM account', 'COPY account TO STDOUT',
])
def test_rejections(sql):
    with pytest.raises(ValueError):
        validate_sql(sql)


@pytest.fixture
def conninfo():
    value = os.environ.get('WP03_TEST_CONNINFO')
    if not value:
        pytest.skip('WP03_TEST_CONNINFO not configured')
    return value


def execute(conninfo, sql, *, target='financial', timeout=5, **limits):
    executor = PostgresSqlExecutor(ExecutorConfig(target='financial', conninfo=conninfo, **limits))
    return asyncio.run(executor.execute(SqlRequest(run_id=uuid4(), target=target, sql=sql, timeout_seconds=timeout)))


def test_snapshot_query_and_types(conninfo):
    result = execute(conninfo, "SELECT count(*) FROM trans").result
    assert result.is_complete and decode_value(result.rows[0][0]) == 1056320
    result = execute(conninfo, "SELECT 42::int, 12.30::numeric, DATE '2020-01-02', NULL, ARRAY[1,2], true UNION ALL SELECT 42, 12.30, DATE '2020-01-02', NULL, ARRAY[1,2], true").result
    assert result.is_complete and result.row_count == 2 and result.rows[0] == result.rows[1]
    assert decode_value(result.rows[0][1]) == Decimal('12.30')
    assert decode_value(result.rows[0][4]) == [1, 2]


def test_outcomes(conninfo):
    assert execute(conninfo, 'SELECT 1', target='other').status == ExecutionStatus.SAFETY_REJECTED
    assert execute(conninfo, 'SELECT * FROM absent_table').status == ExecutionStatus.EXECUTION_ERROR
    assert execute(conninfo, 'SELECT pg_sleep(1)', timeout=.05).status == ExecutionStatus.TIMEOUT
    outcome = execute(conninfo, 'SELECT * FROM account', max_rows=2)
    assert outcome.status == ExecutionStatus.RESOURCE_LIMIT
    assert not outcome.result.is_complete and outcome.result.row_count == 2
    outcome = execute(conninfo, "SELECT 'long text'", max_bytes=1)
    assert outcome.status == ExecutionStatus.RESOURCE_LIMIT and not outcome.result.is_complete


def test_role_cannot_write(conninfo):
    import psycopg
    with psycopg.connect(conninfo) as conn:
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            conn.execute('DELETE FROM account WHERE false')
    with psycopg.connect(conninfo) as conn:
        conn.execute('SET TRANSACTION READ WRITE')
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute('DELETE FROM account WHERE false')
