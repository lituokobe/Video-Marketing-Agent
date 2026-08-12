from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_db_read, log_db_write
from lobster_orchestrator.core.stores.mysql_client import execute_sql, fetch_all_rows, log_sql
from lobster_orchestrator.core.stores.table_utils import json_dumps, json_loads, now_iso, table_name


logger = get_logger(__name__)

TABLE_NAME = "messages"


def _normalize_keywords(keywords: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for keyword in keywords:
        normalized = " ".join((keyword or "").split()).strip()
        if len(normalized) < 2 or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return result


def append_message(
    store: Any,
    user_id: str,
    role: str,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload = json_dumps(metadata or {})
    log_db_write(logger, "写入会话消息 user_id=%s role=%s metadata=%s", user_id, role, metadata or {})
    sql = f"""
        INSERT INTO `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
            (user_id, role, content, metadata_json, created_at)
        VALUES (%s, %s, %s, %s, %s)
    """
    params = (user_id, role, content, payload, now_iso())
    log_sql("insert_message", sql, params, store.db_settings, category="写库")
    try:
        execute_sql(sql, params, store.db_settings)
    except Exception as exc:
        logger.info("messages 表暂不可写，回退内存缓存 user_id=%s error=%s", user_id, exc)
    with store._write_lock, store.database.write_lock:
        store.database.messages.append(
            {
                "id": len(store.database.messages) + 1,
                "user_id": user_id,
                "role": role,
                "content": content,
                "metadata_json": payload,
                "created_at": now_iso(),
            }
        )


def get_recent_messages(store: Any, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
    log_db_read(logger, "读取最近消息 user_id=%s limit=%s", user_id, limit)
    sql = f"""
        SELECT role, content, metadata_json, created_at
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE user_id = %s
        ORDER BY id DESC
        LIMIT %s
    """
    log_sql("select_recent_messages", sql, (user_id, limit), store.db_settings, category="读库")
    try:
        rows = fetch_all_rows(sql, (user_id, limit), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实消息失败，回退内存缓存 user_id=%s error=%s", user_id, exc)
        with store.database.write_lock:
            rows = [row for row in store.database.messages if row["user_id"] == user_id][-limit:]
    return [
        {
            "role": row["role"],
            "content": row["content"],
            "metadata": dict(json_loads(row.get("metadata_json"), {})),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def search_related_messages(
    store: Any,
    user_id: str,
    keywords: list[str],
    limit: int = 8,
) -> list[dict[str, Any]]:
    normalized_keywords = _normalize_keywords(keywords)
    if not normalized_keywords:
        return []
    clauses = ["user_id = %s"]
    params: list[Any] = [user_id]
    for keyword in normalized_keywords[:8]:
        clauses.append("(content LIKE %s OR metadata_json LIKE %s)")
        like = f"%{keyword}%"
        params.extend([like, like])
    sql = f"""
        SELECT role, content, metadata_json, created_at
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE user_id = %s
          AND ({' OR '.join(clauses[1:])})
        ORDER BY id DESC
        LIMIT %s
    """
    params = [user_id] + params[1:] + [limit]
    log_sql("search_related_messages", sql, tuple(params), store.db_settings, category="读库")
    try:
        rows = fetch_all_rows(sql, tuple(params), store.db_settings)
    except Exception as exc:
        logger.warning("读取相关消息失败，回退内存缓存 user_id=%s error=%s", user_id, exc)
        with store.database.write_lock:
            rows = []
            for row in reversed(store.database.messages):
                if row["user_id"] != user_id:
                    continue
                content = str(row.get("content", ""))
                metadata_json = str(row.get("metadata_json", ""))
                if any(keyword in content or keyword in metadata_json for keyword in normalized_keywords):
                    rows.append(row)
            rows = rows[:limit]
    return [
        {
            "role": row["role"],
            "content": row["content"],
            "metadata": dict(json_loads(row.get("metadata_json"), {})),
            "created_at": row["created_at"],
        }
        for row in rows
    ]
