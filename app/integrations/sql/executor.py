"""Target-bound, bounded read-only PostgreSQL query execution."""

import asyncio
import json
import math
from dataclasses import dataclass

import psycopg
from pglast import ast, parse_sql
from pglast.parser import ParseError

from app.contracts.models import Column, ErrorInfo, ExecutionStatus, QueryResult, SqlOutcome
from app.contracts.typed_values import encode_value

# Explicit function allowlist: unknown functions may have side effects even in SELECT.
_SAFE_FUNCTIONS = frozenset('''abs avg bit_and bit_or bool_and bool_or btrim cardinality ceil ceiling
char_length character_length coalesce concat concat_ws count date_part date_trunc extract floor
 greatest least length lower ltrim max min mod nullif percentile_cont percentile_disc power
 rank dense_rank row_number round rtrim split_part sqrt stddev stddev_pop stddev_samp string_agg
 substring sum to_char trim trunc upper variance var_pop var_samp array_agg array_length
 json_agg jsonb_agg json_build_object jsonb_build_object json_object_agg jsonb_object_agg
 lag lead first_value last_value nth_value ntile corr covar_pop covar_samp now current_date
 pg_sleep generate_series unnest regexp_replace replace strpos left right position age make_date
 to_date to_timestamp cast every count distinct width_bucket'''.split())


def _walk(node):
    if isinstance(node, ast.Node):
        yield node
        for name in node:
            yield from _walk(getattr(node, name))
    elif isinstance(node, (tuple, list)):
        for child in node:
            yield from _walk(child)


def validate_sql(sql: str) -> None:
    try:
        statements = parse_sql(sql)
    except ParseError as exc:
        raise ValueError("Invalid SQL syntax") from exc
    if len(statements) != 1 or not isinstance(statements[0].stmt, ast.SelectStmt):
        raise ValueError("Exactly one SELECT statement is required")
    for node in _walk(statements[0].stmt):
        if isinstance(node, ast.SelectStmt) and (node.intoClause or node.lockingClause):
            raise ValueError("SELECT INTO and row locking are forbidden")
        if isinstance(node, (ast.InsertStmt, ast.UpdateStmt, ast.DeleteStmt, ast.MergeStmt)):
            raise ValueError("Data-modifying statements are forbidden")
        if isinstance(node, ast.FuncCall):
            names = [part.sval for part in node.funcname]
            if len(names) > 2 or (len(names) == 2 and names[0] != 'pg_catalog') or names[-1] not in _SAFE_FUNCTIONS:
                raise ValueError("Function is not permitted")


@dataclass(frozen=True)
class ExecutorConfig:
    target: str
    conninfo: str
    database: str = 'financial'
    public_financial_only: bool = False
    max_rows: int = 100_000
    max_bytes: int = 32_000_000
    max_timeout_seconds: float = 30

    def __post_init__(self):
        if not self.target or not self.database or self.max_rows < 1 or self.max_bytes < 1 or not math.isfinite(self.max_timeout_seconds) or self.max_timeout_seconds <= 0:
            raise ValueError('Invalid executor configuration')


def _failure(status, code, message, stage='execute', result=None):
    return SqlOutcome(status=status, error=ErrorInfo(code=code, message=message, stage=stage), result=result)


class PostgresSqlExecutor:
    def __init__(self, config: ExecutorConfig, *, credential=None):
        self.config = config
        self.credential = credential

    async def execute(self, request):
        if not math.isfinite(request.timeout_seconds):
            return _failure(ExecutionStatus.SAFETY_REJECTED, 'invalid_timeout', 'Invalid timeout', 'validate')
        try:
            async with asyncio.timeout(min(request.timeout_seconds, self.config.max_timeout_seconds)):
                return await self._execute(request)
        except TimeoutError:
            return _failure(ExecutionStatus.TIMEOUT, 'execution_timeout', 'Execution timed out')

    async def _execute(self, request):
        if request.target != self.config.target:
            return _failure(ExecutionStatus.SAFETY_REJECTED, 'target_denied', 'Target is not authorized', 'validate')
        if len(request.sql.encode('utf-8')) > 100_000:
            return _failure(ExecutionStatus.RESOURCE_LIMIT, 'sql_limit', 'SQL exceeds configured limit', 'validate')
        try:
            validate_sql(request.sql)
        except ValueError as exc:
            return _failure(ExecutionStatus.SAFETY_REJECTED, 'invalid_sql', str(exc), 'validate')
        timeout_ms = max(1, math.floor(min(request.timeout_seconds, self.config.max_timeout_seconds) * 1000))
        try:
            connect_options = {"autocommit": True}
            if self.credential is not None:
                from app.product.postgres_identity import POSTGRES_SCOPE
                connect_options["password"] = (await self.credential.get_token(POSTGRES_SCOPE)).token
            async with await psycopg.AsyncConnection.connect(self.config.conninfo, **connect_options) as conn:
                async with conn.transaction():
                    await conn.execute('SET TRANSACTION READ ONLY')
                    await conn.execute("SELECT set_config('statement_timeout', %s, true)", (str(timeout_ms),))
                    async with conn.cursor() as check:
                        await check.execute('''SELECT current_database(), r.rolsuper, r.rolcreatedb,
                            r.rolcreaterole, r.rolreplication, current_setting('transaction_read_only'),
                            EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid),
                            pg_catalog.has_schema_privilege(current_user, 'public', 'CREATE'),
                            EXISTS (SELECT 1 FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f') AND pg_catalog.has_table_privilege(current_user, c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES'))
                            FROM pg_catalog.pg_roles r WHERE r.rolname = current_user''')
                        db, superuser, createdb, createrole, replication, readonly, member, can_create, can_write = await check.fetchone()
                        if db != self.config.database or any((superuser, createdb, createrole, replication, member, can_create, can_write)) or readonly != 'on':
                            return _failure(ExecutionStatus.SAFETY_REJECTED, 'unsafe_connection', 'Database or runtime role is not permitted', 'connect')
                    if self.config.public_financial_only:
                        async with conn.cursor() as check:
                            await check.execute('''SELECT EXISTS (
                                SELECT 1 FROM pg_catalog.pg_class c
                                JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                                WHERE n.nspname NOT IN ('public_financial', 'pg_catalog', 'information_schema')
                                  AND n.nspname NOT LIKE 'pg_toast%'
                                  AND n.nspname NOT LIKE 'pg_temp_%'
                                  AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
                                  AND (pg_catalog.has_table_privilege(current_user, c.oid, 'SELECT')
                                       OR pg_catalog.has_any_column_privilege(current_user, c.oid, 'SELECT'))
                            )''')
                            if (await check.fetchone())[0]:
                                return _failure(ExecutionStatus.SAFETY_REJECTED, 'unsafe_connection',
                                                'Database or runtime role is not permitted', 'connect')
                    async with conn.cursor(name='financial_query') as cursor:
                        await cursor.execute(request.sql)
                        columns = tuple(Column(name=c.name, database_type=(conn.adapters.types.get(c.type_code).name if conn.adapters.types.get(c.type_code) else f'oid:{c.type_code}')) for c in cursor.description)
                        rows = []
                        size = 0
                        while True:
                            batch = await cursor.fetchmany(min(512, self.config.max_rows + 1 - len(rows)))
                            if not batch:
                                return SqlOutcome(status=ExecutionStatus.SUCCESS, result=QueryResult(columns=columns, rows=tuple(rows), row_count=len(rows), is_complete=True))
                            for row in batch:
                                cells = tuple(encode_value(value) for value in row)
                                row_size = len(json.dumps(cells, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
                                if len(rows) >= self.config.max_rows or size + row_size > self.config.max_bytes:
                                    result = QueryResult(columns=columns, rows=tuple(rows), row_count=len(rows), is_complete=False)
                                    return _failure(ExecutionStatus.RESOURCE_LIMIT, 'result_limit', 'Result exceeds configured limit', result=result)
                                rows.append(cells)
                                size += row_size
        except psycopg.errors.QueryCanceled:
            return _failure(ExecutionStatus.TIMEOUT, 'statement_timeout', 'Statement timed out')
        except psycopg.Error as exc:
            code = exc.sqlstate or 'connection_error'
            return _failure(ExecutionStatus.EXECUTION_ERROR, code, 'PostgreSQL execution failed')
        except (TypeError, ValueError, OverflowError):
            return _failure(ExecutionStatus.EXECUTION_ERROR, 'unsupported_value', 'Result contains an unsupported value')
