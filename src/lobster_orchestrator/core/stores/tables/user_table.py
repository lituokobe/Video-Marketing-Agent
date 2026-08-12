from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_db_read, log_db_write
from lobster_orchestrator.core.stores.mysql_client import execute_sql, fetch_all_rows, fetch_one_row, log_sql
from lobster_orchestrator.core.stores.table_utils import now_iso, table_name


logger = get_logger(__name__)

TABLE_NAME = "user"


def select_user_id_by_openid(store: Any, external_user_id: str) -> str | None:
    external_user_id = external_user_id.strip()
    if not external_user_id:
        return None
    sql = f"""
        SELECT user_id
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE openid = %s
        LIMIT 1
    """
    log_sql("select_user_identity", sql, (external_user_id,), store.db_settings)
    try:
        row = fetch_one_row(sql, (external_user_id,), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实用户表失败 external_user_id=%s error=%s", external_user_id, exc)
        row = None
    if row is not None:
        user_id = str(row.get("user_id", "")).strip()
        return user_id or None
    with store.database.write_lock:
        cached = store.database.users.get(external_user_id)
    if cached is not None:
        return str(cached.get("user_id", "")).strip() or None
    return None


def upsert_user_row(
    store: Any,
    external_user_id: str,
    user_id: str,
    display_name: str = "",
    metadata: dict[str, Any] | None = None,
) -> None:
    external_user_id = external_user_id.strip()
    user_id = user_id.strip()
    if not external_user_id or not user_id:
        raise ValueError("external_user_id and user_id are required")
    log_db_write(logger, "写入用户映射 openid=%s user_id=%s", external_user_id, user_id)
    sql = f"""
        INSERT INTO `{table_name(TABLE_NAME, store.db_settings.table_prefix)}` (openid, user_id)
        VALUES (%s, %s)
        ON DUPLICATE KEY UPDATE
            user_id = VALUES(user_id)
    """
    params = (external_user_id, user_id)
    log_sql("upsert_user_identity", sql, params, store.db_settings, category="写库")
    try:
        execute_sql(sql, params, store.db_settings)
    except Exception as exc:
        logger.warning("写入真实用户表失败，回退内存缓存 openid=%s user_id=%s error=%s", external_user_id, user_id, exc)
    now = now_iso()
    with store._write_lock, store.database.write_lock:
        store.database.users[external_user_id] = {
            "openid": external_user_id,
            "user_id": user_id,
            "display_name": display_name,
            "metadata_json": metadata or {},
            "created_at": now,
            "updated_at": now,
        }


def get_user_row(store: Any, external_user_id: str) -> dict[str, Any] | None:
    external_user_id = external_user_id.strip()
    if not external_user_id:
        return None
    sql = f"""
        SELECT openid, user_id
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE openid = %s
        LIMIT 1
    """
    log_sql("select_identity_link", sql, (external_user_id,), store.db_settings, category="读库")
    try:
        row = fetch_one_row(sql, (external_user_id,), store.db_settings)
    except Exception:
        row = None
    if row is not None:
        return {
            "openid": row.get("openid", external_user_id),
            "user_id": row.get("user_id", "1"),
        }
    with store.database.write_lock:
        cached = store.database.users.get(external_user_id)
    if cached is not None:
        return {
            "openid": cached.get("openid", external_user_id),
            "user_id": cached.get("user_id", "1"),
        }
    return None


def list_user_rows_by_user_id(store: Any, user_id: str) -> list[dict[str, Any]]:
    sql = f"""
        SELECT openid, user_id
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE user_id = %s
        ORDER BY openid ASC
    """
    log_sql("select_users_by_user", sql, (user_id,), store.db_settings, category="读库")
    try:
        rows = fetch_all_rows(sql, (user_id,), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实用户列表失败，回退内存缓存 user_id=%s error=%s", user_id, exc)
        rows = []
    with store.database.write_lock:
        cached_rows = [row for row in store.database.users.values() if row.get("user_id") == user_id]
    combined = rows + [
        {
            "openid": row.get("openid", ""),
            "user_id": row.get("user_id", ""),
        }
        for row in cached_rows
    ]
    seen: set[tuple[str, str]] = set()
    result: list[dict[str, Any]] = []
    for row in combined:
        key = (row.get("openid", ""), row.get("user_id", ""))
        if key in seen:
            continue
        seen.add(key)
        result.append(row)
    return result
