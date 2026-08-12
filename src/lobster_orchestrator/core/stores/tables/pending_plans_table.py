from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_db_read, log_db_write
from lobster_orchestrator.core.models import ExecutionPlan
from lobster_orchestrator.core.stores.mysql_client import execute_sql, fetch_all_rows, fetch_one_row, log_sql
from lobster_orchestrator.core.stores.table_utils import json_dumps, json_loads, now_iso, table_name


logger = get_logger(__name__)

TABLE_NAME = "pending_plans"


def save_pending_plan(store: Any, request_id: str, user_id: str, plan: ExecutionPlan) -> None:
    plan_json = json_dumps(plan.to_dict())
    now = now_iso()
    log_db_write(logger, "保存待执行方案 request_id=%s user_id=%s plan_id=%s", request_id, user_id, plan.plan_id)
    sql = f"""
        INSERT INTO `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
            (request_id, user_id, plan_json, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            user_id = VALUES(user_id),
            plan_json = VALUES(plan_json),
            updated_at = VALUES(updated_at)
    """
    params = (request_id, user_id, plan_json, now, now)
    log_sql("upsert_pending_plan", sql, params, store.db_settings, category="写库")
    try:
        execute_sql(sql, params, store.db_settings)
    except Exception as exc:
        logger.info("pending_plans 表暂不可写，回退内存缓存 request_id=%s error=%s", request_id, exc)
    with store._write_lock, store.database.write_lock:
        store.database.pending_plans[request_id] = {
            "request_id": request_id,
            "user_id": user_id,
            "plan_json": plan_json,
            "created_at": now,
            "updated_at": now,
        }


def get_pending_plan(store: Any, request_id: str) -> ExecutionPlan:
    log_db_read(logger, "读取待执行方案 request_id=%s", request_id)
    sql = f"""
        SELECT plan_json
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE request_id = %s
        LIMIT 1
    """
    log_sql("select_pending_plan", sql, (request_id,), store.db_settings, category="读库")
    try:
        row = fetch_one_row(sql, (request_id,), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实待执行方案失败，回退内存缓存 request_id=%s error=%s", request_id, exc)
        row = None
    if row is not None:
        return ExecutionPlan.from_dict(dict(json_loads(row.get("plan_json"), {})))
    with store.database.write_lock:
        cached = store.database.pending_plans.get(request_id)
    if cached is None:
        raise KeyError(f"Pending plan not found: {request_id}")
    return ExecutionPlan.from_dict(dict(json_loads(cached["plan_json"], {})))


def list_recent_plans(store: Any, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
    log_db_read(logger, "读取最近方案 user_id=%s limit=%s", user_id, limit)
    sql = f"""
        SELECT plan_json
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE user_id = %s
        ORDER BY updated_at DESC
        LIMIT %s
    """
    log_sql("select_recent_plans", sql, (user_id, limit), store.db_settings, category="读库")
    try:
        rows = fetch_all_rows(sql, (user_id, limit), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实最近方案失败，回退内存缓存 user_id=%s error=%s", user_id, exc)
        with store.database.write_lock:
            rows = [row for row in store.database.pending_plans.values() if row["user_id"] == user_id]
        rows = sorted(rows, key=lambda item: item["updated_at"], reverse=True)[:limit]
    return [dict(json_loads(row["plan_json"], {})) for row in rows]
