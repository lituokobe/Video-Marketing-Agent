from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_db_read, log_db_write
from lobster_orchestrator.core.models import ApprovalRequest, ApprovalStatus, ExecutionPlan
from lobster_orchestrator.core.stores.mysql_client import execute_sql, fetch_all_rows, fetch_one_row, log_sql
from lobster_orchestrator.core.stores.table_utils import json_dumps, json_loads, now_iso, table_name


logger = get_logger(__name__)

TABLE_NAME = "approval_requests"


def save_approval_request(store: Any, request: ApprovalRequest, plan: ExecutionPlan) -> ApprovalRequest:
    now = now_iso()
    request_json = json_dumps(request.to_dict())
    plan_json = json_dumps(plan.to_dict())
    log_db_write(
        logger,
        "保存审批单 request_id=%s user_id=%s plan_id=%s actions=%s",
        request.request_id,
        request.user_id,
        request.plan_id,
        len(request.actions),
    )
    sql = f"""
        INSERT INTO `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
            (request_id, user_id, plan_id, request_json, plan_json, status, requested_by, summary, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            user_id = VALUES(user_id),
            plan_id = VALUES(plan_id),
            request_json = VALUES(request_json),
            plan_json = VALUES(plan_json),
            status = VALUES(status),
            requested_by = VALUES(requested_by),
            summary = VALUES(summary),
            updated_at = VALUES(updated_at)
    """
    params = (
        request.request_id,
        request.user_id,
        request.plan_id,
        request_json,
        plan_json,
        request.status.value,
        request.requested_by,
        request.summary,
        now,
        now,
    )
    log_sql("upsert_approval_request", sql, params, store.db_settings, category="写库")
    try:
        execute_sql(sql, params, store.db_settings)
    except Exception as exc:
        logger.info("approval_requests 表暂不可写，回退内存缓存 request_id=%s error=%s", request.request_id, exc)
    with store._write_lock, store.database.write_lock:
        store.database.approval_requests[request.request_id] = {
            "request_id": request.request_id,
            "user_id": request.user_id,
            "plan_id": request.plan_id,
            "request_json": request_json,
            "plan_json": plan_json,
            "status": request.status.value,
            "requested_by": request.requested_by,
            "summary": request.summary,
            "created_at": now,
            "updated_at": now,
        }
    return request


def get_approval_request(store: Any, request_id: str) -> ApprovalRequest:
    log_db_read(logger, "读取审批单 request_id=%s", request_id)
    sql = f"""
        SELECT request_json
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE request_id = %s
        LIMIT 1
    """
    log_sql("select_approval_request", sql, (request_id,), store.db_settings, category="读库")
    try:
        row = fetch_one_row(sql, (request_id,), store.db_settings)
    except Exception as exc:
        logger.info("读取真实审批单失败，回退内存缓存 request_id=%s error=%s", request_id, exc)
        row = None
    if row is not None:
        payload = dict(json_loads(row.get("request_json"), {}))
        return ApprovalRequest.from_dict(payload)
    with store.database.write_lock:
        cached = store.database.approval_requests.get(request_id)
    if cached is None:
        raise KeyError(f"Approval request not found: {request_id}")
    payload = dict(json_loads(cached["request_json"], {}))
    return ApprovalRequest.from_dict(payload)


def update_approval_status(store: Any, request_id: str, status: ApprovalStatus) -> ApprovalRequest:
    request = get_approval_request(store, request_id)
    request.status = status
    now = now_iso()
    request_json = json_dumps(request.to_dict())
    log_db_write(logger, "更新审批状态 request_id=%s status=%s", request_id, status.value)
    sql = f"""
        UPDATE `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        SET status = %s, request_json = %s, updated_at = %s
        WHERE request_id = %s
    """
    params = (status.value, request_json, now, request_id)
    log_sql("update_approval_status", sql, params, store.db_settings, category="写库")
    try:
        execute_sql(sql, params, store.db_settings)
    except Exception as exc:
        logger.info("approval_requests 表暂不可写，回退内存缓存 request_id=%s error=%s", request_id, exc)
    with store._write_lock, store.database.write_lock:
        row = store.database.approval_requests.get(request_id)
        if row is None:
            raise KeyError(f"Approval request not found: {request_id}")
        row["status"] = status.value
        row["request_json"] = request_json
        row["updated_at"] = now
    return request


def list_pending_approvals(store: Any, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
    log_db_read(logger, "读取待审批列表 user_id=%s limit=%s", user_id, limit)
    sql = f"""
        SELECT request_json
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE user_id = %s AND status = %s
        ORDER BY updated_at DESC
        LIMIT %s
    """
    params = (user_id, ApprovalStatus.PENDING.value, limit)
    log_sql("select_pending_approvals", sql, params, store.db_settings, category="读库")
    try:
        rows = fetch_all_rows(sql, params, store.db_settings)
    except Exception as exc:
        logger.warning("读取真实待审批列表失败，回退内存缓存 user_id=%s error=%s", user_id, exc)
        with store.database.write_lock:
            rows = [
                row
                for row in store.database.approval_requests.values()
                if row["user_id"] == user_id and row["status"] == ApprovalStatus.PENDING.value
            ]
        rows = sorted(rows, key=lambda item: item["updated_at"], reverse=True)[:limit]
    return [dict(json_loads(row["request_json"], {})) for row in rows]
