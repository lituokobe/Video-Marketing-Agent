from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_db_read, log_db_write
from lobster_orchestrator.core.stores.mysql_client import execute_sql, fetch_all_rows, fetch_one_row, log_sql
from lobster_orchestrator.core.stores.table_utils import json_dumps, json_loads, now_iso, table_name


logger = get_logger(__name__)

TABLE_NAME = "campaign_records"


def _row_to_record(row: dict[str, Any]) -> dict[str, Any]:
    payload = dict(json_loads(row.get("campaign_json"), {}))
    if not payload:
        payload = {
            "campaign_id": row.get("campaign_id", ""),
            "user_id": row.get("user_id", ""),
            "requested_by": row.get("requested_by", ""),
            "platform": row.get("platform", ""),
            "city": row.get("city", ""),
            "event_type": row.get("event_type", ""),
            "event_name": row.get("event_name", ""),
            "event_id": row.get("event_id", ""),
            "campaign_name": row.get("campaign_name", ""),
            "status": row.get("status", ""),
        }
    payload.update(
        {
            "campaign_id": row.get("campaign_id", payload.get("campaign_id", "")),
            "user_id": row.get("user_id", payload.get("user_id", "")),
            "requested_by": row.get("requested_by", payload.get("requested_by", "")),
            "platform": row.get("platform", payload.get("platform", "")),
            "city": row.get("city", payload.get("city", "")),
            "event_type": row.get("event_type", payload.get("event_type", "")),
            "event_name": row.get("event_name", payload.get("event_name", "")),
            "event_id": row.get("event_id", payload.get("event_id", "")),
            "campaign_name": row.get("campaign_name", payload.get("campaign_name", "")),
            "status": row.get("status", payload.get("status", "")),
            "plan_id": row.get("plan_id", payload.get("plan_id", "")),
            "approval_request_id": row.get("approval_request_id", payload.get("approval_request_id", "")),
            "execution_request_id": row.get("execution_request_id", payload.get("execution_request_id", "")),
            "source_request_id": row.get("source_request_id", payload.get("source_request_id", "")),
            "source_platform": row.get("source_platform", payload.get("source_platform", "")),
            "source_user_id": row.get("source_user_id", payload.get("source_user_id", "")),
            "created_at": row.get("created_at", payload.get("created_at", "")),
            "updated_at": row.get("updated_at", payload.get("updated_at", "")),
        }
    )
    return payload


def upsert_campaign_record(store: Any, record: dict[str, Any]) -> dict[str, Any]:
    campaign_id = str(record.get("campaign_id", "")).strip()
    if not campaign_id:
        raise ValueError("campaign_id is required")
    now = now_iso()
    current = dict(record)
    current.setdefault("created_at", now)
    current["updated_at"] = now
    current.setdefault("status", "")
    current.setdefault("campaign_json", json_dumps(current))
    payload = json_dumps(current)
    log_db_write(
        logger,
        "保存广告记录 campaign_id=%s user_id=%s platform=%s city=%s event_type=%s status=%s",
        campaign_id,
        current.get("user_id", ""),
        current.get("platform", ""),
        current.get("city", ""),
        current.get("event_type", ""),
        current.get("status", ""),
    )
    sql = f"""
        INSERT INTO `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
            (campaign_id, user_id, requested_by, platform, city, event_type, event_name, event_id, campaign_name, status,
             plan_id, approval_request_id, execution_request_id, source_request_id, source_platform, source_user_id,
             campaign_json, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            user_id = VALUES(user_id),
            requested_by = VALUES(requested_by),
            platform = VALUES(platform),
            city = VALUES(city),
            event_type = VALUES(event_type),
            event_name = VALUES(event_name),
            event_id = VALUES(event_id),
            campaign_name = VALUES(campaign_name),
            status = VALUES(status),
            plan_id = VALUES(plan_id),
            approval_request_id = VALUES(approval_request_id),
            execution_request_id = VALUES(execution_request_id),
            source_request_id = VALUES(source_request_id),
            source_platform = VALUES(source_platform),
            source_user_id = VALUES(source_user_id),
            campaign_json = VALUES(campaign_json),
            updated_at = VALUES(updated_at)
    """
    params = (
        campaign_id,
        current.get("user_id", ""),
        current.get("requested_by", ""),
        current.get("platform", ""),
        current.get("city", ""),
        current.get("event_type", ""),
        current.get("event_name", ""),
        current.get("event_id", ""),
        current.get("campaign_name", ""),
        current.get("status", ""),
        current.get("plan_id", ""),
        current.get("approval_request_id", ""),
        current.get("execution_request_id", ""),
        current.get("source_request_id", ""),
        current.get("source_platform", ""),
        current.get("source_user_id", ""),
        payload,
        current["created_at"],
        current["updated_at"],
    )
    log_sql("upsert_campaign_record", sql, params, store.db_settings, category="写库")
    try:
        execute_sql(sql, params, store.db_settings)
    except Exception as exc:
        logger.info("campaign_records 表暂不可写，回退内存缓存 campaign_id=%s error=%s", campaign_id, exc)
    with store.database.write_lock:
        store.database.campaign_records[campaign_id] = dict(current)
    return current


def get_campaign_record(store: Any, campaign_id: str) -> dict[str, Any] | None:
    campaign_id = campaign_id.strip()
    if not campaign_id:
        return None
    log_db_read(logger, "读取广告记录 campaign_id=%s", campaign_id)
    sql = f"""
        SELECT campaign_json
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE campaign_id = %s
        LIMIT 1
    """
    log_sql("select_campaign_record", sql, (campaign_id,), store.db_settings, category="读库")
    try:
        row = fetch_one_row(sql, (campaign_id,), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实广告记录失败，回退内存缓存 campaign_id=%s error=%s", campaign_id, exc)
        row = None
    if row is not None:
        return _row_to_record(row)
    with store.database.write_lock:
        cached = store.database.campaign_records.get(campaign_id)
    if cached is None:
        return None
    return dict(cached)


def list_campaign_records(
    store: Any,
    user_id: str = "",
    platform: str = "",
    city: str = "",
    event_type: str = "",
    event_id: str = "",
    status: str = "",
    limit: int = 20,
) -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: list[Any] = []
    if user_id:
        clauses.append("user_id = %s")
        params.append(user_id)
    if platform:
        clauses.append("platform = %s")
        params.append(platform)
    if city:
        clauses.append("city = %s")
        params.append(city)
    if event_type:
        clauses.append("event_type = %s")
        params.append(event_type)
    if event_id:
        clauses.append("event_id = %s")
        params.append(event_id)
    if status:
        clauses.append("status = %s")
        params.append(status)
    params.append(limit)
    sql = f"""
        SELECT campaign_json
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE {" AND ".join(clauses)}
        ORDER BY updated_at DESC
        LIMIT %s
    """
    log_sql("select_campaign_records", sql, tuple(params), store.db_settings, category="读库")
    try:
        rows = fetch_all_rows(sql, tuple(params), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实广告记录列表失败，回退内存缓存 user_id=%s error=%s", user_id, exc)
        with store.database.write_lock:
            rows = [dict(row) for row in store.database.campaign_records.values()]
        if user_id:
            rows = [row for row in rows if row.get("user_id", "") == user_id]
        if platform:
            rows = [row for row in rows if row.get("platform", "") == platform]
        if city:
            rows = [row for row in rows if row.get("city", "") == city]
        if event_type:
            rows = [row for row in rows if row.get("event_type", "") == event_type]
        if event_id:
            rows = [row for row in rows if row.get("event_id", "") == event_id]
        if status:
            rows = [row for row in rows if row.get("status", "") == status]
        rows = sorted(rows, key=lambda item: item.get("updated_at", ""), reverse=True)[:limit]
        return [dict(row) for row in rows]
    return [_row_to_record(row) for row in rows]
