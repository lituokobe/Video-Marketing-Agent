from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_db_read, log_db_write
from lobster_orchestrator.core.stores.mysql_client import execute_sql, fetch_all_rows, fetch_one_row, log_sql
from lobster_orchestrator.core.stores.table_utils import json_dumps, json_loads, now_iso, table_name


logger = get_logger(__name__)

TABLE_NAME = "campaign_rollup_snapshots"


def _row_to_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    payload = dict(json_loads(row.get("snapshot_json"), {}))
    payload.update(
        {
            "snapshot_id": row.get("snapshot_id", payload.get("snapshot_id", "")),
            "campaign_id": row.get("campaign_id", payload.get("campaign_id", "")),
            "user_id": row.get("user_id", payload.get("user_id", "")),
            "platform": row.get("platform", payload.get("platform", "")),
            "city": row.get("city", payload.get("city", "")),
            "event_type": row.get("event_type", payload.get("event_type", "")),
            "event_name": row.get("event_name", payload.get("event_name", "")),
            "event_id": row.get("event_id", payload.get("event_id", "")),
            "rollup_scope": row.get("rollup_scope", payload.get("rollup_scope", "")),
            "summary": row.get("summary", payload.get("summary", "")),
            "created_at": row.get("created_at", payload.get("created_at", "")),
            "updated_at": row.get("updated_at", payload.get("updated_at", "")),
        }
    )
    return payload


def save_campaign_rollup_snapshot(store: Any, snapshot: dict[str, Any]) -> dict[str, Any]:
    snapshot_id = str(snapshot.get("snapshot_id", "")).strip()
    if not snapshot_id:
        raise ValueError("snapshot_id is required")
    now = now_iso()
    current = dict(snapshot)
    current.setdefault("created_at", now)
    current["updated_at"] = now
    current.setdefault("snapshot_json", json_dumps(current))
    payload = json_dumps(current)
    log_db_write(
        logger,
        "保存广告汇总快照 snapshot_id=%s campaign_id=%s scope=%s",
        snapshot_id,
        current.get("campaign_id", ""),
        current.get("rollup_scope", ""),
    )
    sql = f"""
        INSERT INTO `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
            (snapshot_id, campaign_id, user_id, platform, city, event_type, event_name, event_id, rollup_scope, summary,
             snapshot_json, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            campaign_id = VALUES(campaign_id),
            user_id = VALUES(user_id),
            platform = VALUES(platform),
            city = VALUES(city),
            event_type = VALUES(event_type),
            event_name = VALUES(event_name),
            event_id = VALUES(event_id),
            rollup_scope = VALUES(rollup_scope),
            summary = VALUES(summary),
            snapshot_json = VALUES(snapshot_json),
            updated_at = VALUES(updated_at)
    """
    params = (
        snapshot_id,
        current.get("campaign_id", ""),
        current.get("user_id", ""),
        current.get("platform", ""),
        current.get("city", ""),
        current.get("event_type", ""),
        current.get("event_name", ""),
        current.get("event_id", ""),
        current.get("rollup_scope", ""),
        current.get("summary", ""),
        payload,
        current["created_at"],
        current["updated_at"],
    )
    log_sql("upsert_campaign_rollup_snapshot", sql, params, store.db_settings, category="写库")
    try:
        execute_sql(sql, params, store.db_settings)
    except Exception as exc:
        logger.info("campaign_rollup_snapshots 表暂不可写，回退内存缓存 snapshot_id=%s error=%s", snapshot_id, exc)
    with store.database.write_lock:
        snapshots = [item for item in store.database.campaign_rollup_snapshots if item.get("snapshot_id") != snapshot_id]
        snapshots.append(dict(current))
        store.database.campaign_rollup_snapshots = snapshots
    return current


def get_campaign_rollup_snapshot(store: Any, snapshot_id: str) -> dict[str, Any] | None:
    snapshot_id = snapshot_id.strip()
    if not snapshot_id:
        return None
    log_db_read(logger, "读取广告汇总快照 snapshot_id=%s", snapshot_id)
    sql = f"""
        SELECT snapshot_json
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE snapshot_id = %s
        LIMIT 1
    """
    log_sql("select_campaign_rollup_snapshot", sql, (snapshot_id,), store.db_settings, category="读库")
    try:
        row = fetch_one_row(sql, (snapshot_id,), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实广告汇总快照失败，回退内存缓存 snapshot_id=%s error=%s", snapshot_id, exc)
        row = None
    if row is not None:
        return _row_to_snapshot(row)
    with store.database.write_lock:
        for item in store.database.campaign_rollup_snapshots:
            if item.get("snapshot_id") == snapshot_id:
                return dict(item)
    return None


def list_campaign_rollup_snapshots(
    store: Any,
    campaign_id: str = "",
    user_id: str = "",
    platform: str = "",
    city: str = "",
    event_type: str = "",
    event_id: str = "",
    rollup_scope: str = "",
    limit: int = 20,
) -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: list[Any] = []
    if campaign_id:
        clauses.append("campaign_id = %s")
        params.append(campaign_id)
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
    if rollup_scope:
        clauses.append("rollup_scope = %s")
        params.append(rollup_scope)
    params.append(limit)
    sql = f"""
        SELECT snapshot_json
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE {" AND ".join(clauses)}
        ORDER BY updated_at DESC
        LIMIT %s
    """
    log_sql("select_campaign_rollup_snapshots", sql, tuple(params), store.db_settings, category="读库")
    try:
        rows = fetch_all_rows(sql, tuple(params), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实广告汇总快照列表失败，回退内存缓存 campaign_id=%s error=%s", campaign_id, exc)
        with store.database.write_lock:
            rows = [dict(item) for item in store.database.campaign_rollup_snapshots]
        if campaign_id:
            rows = [row for row in rows if row.get("campaign_id", "") == campaign_id]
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
        if rollup_scope:
            rows = [row for row in rows if row.get("rollup_scope", "") == rollup_scope]
        rows = sorted(rows, key=lambda item: item.get("updated_at", ""), reverse=True)[:limit]
        return [dict(row) for row in rows]
    return [_row_to_snapshot(row) for row in rows]
