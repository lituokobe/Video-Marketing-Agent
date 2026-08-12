from __future__ import annotations

from dataclasses import dataclass, field
from threading import RLock
from typing import Any

from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.settings import DatabaseSettings, get_database_settings


logger = get_logger(__name__)

_REAL_CONNECTIONS: dict[str, Any] = {}
_REAL_CONNECTION_LOCKS: dict[str, RLock] = {}
_REAL_CONNECTION_STATE_LOCK = RLock()


def _database_key(settings: DatabaseSettings) -> str:
    config_path = settings.config_path.strip()
    if config_path:
        return config_path
    return f"{settings.driver}://{settings.username}@{settings.hostname}:{settings.port}/{settings.database}"


def _import_pymysql() -> Any | None:
    try:
        import pymysql  # type: ignore
        from pymysql.cursors import DictCursor  # type: ignore
    except ImportError:
        return None
    return pymysql, DictCursor


def _supports_real_mysql(settings: DatabaseSettings) -> bool:
    if settings.driver.strip().lower() not in {"mysql", "pymysql"}:
        return False
    return _import_pymysql() is not None


def open_mysql_connection(settings: DatabaseSettings) -> Any | None:
    driver = _import_pymysql()
    if driver is None:
        return None
    pymysql, dict_cursor = driver
    return pymysql.connect(
        host=settings.hostname,
        port=settings.port,
        user=settings.username,
        password=settings.password,
        database=settings.database,
        charset=settings.charset,
        autocommit=True,
        cursorclass=dict_cursor,
    )


def _connection_key(settings: DatabaseSettings) -> str:
    return _database_key(settings)


def _get_connection_lock(settings: DatabaseSettings) -> RLock:
    key = _connection_key(settings)
    with _REAL_CONNECTION_STATE_LOCK:
        lock = _REAL_CONNECTION_LOCKS.get(key)
        if lock is None:
            lock = RLock()
            _REAL_CONNECTION_LOCKS[key] = lock
        return lock


def _get_or_create_real_connection(settings: DatabaseSettings) -> Any | None:
    key = _connection_key(settings)
    with _REAL_CONNECTION_STATE_LOCK:
        connection = _REAL_CONNECTIONS.get(key)
        if connection is None:
            connection = open_mysql_connection(settings)
            if connection is not None:
                _REAL_CONNECTIONS[key] = connection
                logger.info(
                    "建立 MySQL 长连接 driver=%s host=%s port=%s database=%s",
                    settings.driver,
                    settings.hostname,
                    settings.port,
                    settings.database,
                )
            return connection
        try:
            connection.ping(reconnect=True)
        except Exception:
            try:
                connection.close()
            except Exception:
                pass
            connection = open_mysql_connection(settings)
            if connection is not None:
                _REAL_CONNECTIONS[key] = connection
        return connection


def _run_on_connection(settings: DatabaseSettings, runner: Any) -> Any:
    lock = _get_connection_lock(settings)
    with lock:
        connection = _get_or_create_real_connection(settings)
        if connection is None:
            raise RuntimeError("MySQL driver pymysql is required for real database access")
        return runner(connection)


def fetch_one_row(sql: str, params: tuple[Any, ...], settings: DatabaseSettings) -> dict[str, Any] | None:
    def runner(connection: Any) -> dict[str, Any] | None:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            row = cursor.fetchone()
            return None if row is None else dict(row)

    return _run_on_connection(settings, runner)


def fetch_all_rows(sql: str, params: tuple[Any, ...], settings: DatabaseSettings) -> list[dict[str, Any]]:
    def runner(connection: Any) -> list[dict[str, Any]]:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            return [dict(row) for row in rows or []]

    return _run_on_connection(settings, runner)


def execute_sql(sql: str, params: tuple[Any, ...], settings: DatabaseSettings) -> int:
    def runner(connection: Any) -> int:
        with connection.cursor() as cursor:
            affected = cursor.execute(sql, params)
        connection.commit()
        return int(affected or 0)

    return _run_on_connection(settings, runner)


@dataclass(slots=True)
class FakeMySQLDatabase:
    settings: DatabaseSettings
    messages: list[dict[str, Any]] = field(default_factory=list)
    pending_plans: dict[str, dict[str, Any]] = field(default_factory=dict)
    approval_requests: dict[str, dict[str, Any]] = field(default_factory=dict)
    execution_receipts: dict[str, dict[str, Any]] = field(default_factory=dict)
    campaign_records: dict[str, dict[str, Any]] = field(default_factory=dict)
    campaign_rollup_snapshots: list[dict[str, Any]] = field(default_factory=list)
    memory_contexts: dict[str, dict[str, Any]] = field(default_factory=dict)
    users: dict[str, dict[str, Any]] = field(default_factory=dict)
    user_identities: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    user_access_policies: dict[str, dict[str, Any]] = field(default_factory=dict)
    identity_audit: list[dict[str, Any]] = field(default_factory=list)
    write_lock: RLock = field(default_factory=RLock, repr=False)


_DATABASES: dict[str, FakeMySQLDatabase] = {}
_DATABASES_LOCK = RLock()


def get_database(settings: DatabaseSettings | None = None) -> FakeMySQLDatabase:
    resolved_settings = settings or get_database_settings()
    key = _database_key(resolved_settings)
    with _DATABASES_LOCK:
        database = _DATABASES.get(key)
        if database is None:
            database = FakeMySQLDatabase(settings=resolved_settings)
            _DATABASES[key] = database
        return database


def log_sql(operation: str, sql: str, params: tuple[Any, ...], settings: DatabaseSettings, category: str = "读库") -> None:
    if not settings.echo_sql:
        return
    action = "执行 SQL" if _supports_real_mysql(settings) else "模拟执行 SQL"
    logger.info(
        "[%s] %s operation=%s driver=%s host=%s db=%s sql=%s params=%s",
        category,
        action,
        operation,
        settings.driver,
        settings.hostname,
        settings.database,
        " ".join(sql.split()),
        params,
    )
