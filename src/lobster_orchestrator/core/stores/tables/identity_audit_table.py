from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_db_audit
from lobster_orchestrator.core.stores.mysql_client import execute_sql, log_sql
from lobster_orchestrator.core.stores.table_utils import json_dumps, now_iso, table_name


logger = get_logger(__name__)

TABLE_NAME = "identity_audit"


def record_event(
    store: Any,
    user_id: str,
    event_type: str,
    platform: str = "",
    external_user_id: str = "",
    payload: dict[str, Any] | None = None,
) -> None:
    log_db_audit(
        logger,
        "记录身份事件 user_id=%s platform=%s external_user_id=%s event_type=%s",
        user_id,
        platform,
        external_user_id,
        event_type,
    )
    sql = f"""
        INSERT INTO `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
            (user_id, platform, external_user_id, event_type, payload_json, created_at)
        VALUES (%s, %s, %s, %s, %s, %s)
    """
    params = (user_id, platform, external_user_id, event_type, json_dumps(payload or {}), now_iso())
    log_sql("insert_identity_audit", sql, params, store.db_settings, category="审计")
    try:
        execute_sql(sql, params, store.db_settings)
    except Exception as exc:
        logger.info("身份审计表暂不可写，回退内存缓存 user_id=%s error=%s", user_id, exc)
    with store._write_lock, store.database.write_lock:
        store.database.identity_audit.append(
            {
                "user_id": user_id,
                "platform": platform,
                "external_user_id": external_user_id,
                "event_type": event_type,
                "payload_json": json_dumps(payload or {}),
                "created_at": now_iso(),
            }
        )
