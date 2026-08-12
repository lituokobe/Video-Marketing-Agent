from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_db_read, log_db_write
from lobster_orchestrator.core.models import ExecutionReceipt
from lobster_orchestrator.core.stores.mysql_client import execute_sql, fetch_all_rows, fetch_one_row, log_sql
from lobster_orchestrator.core.stores.table_utils import json_dumps, json_loads, now_iso, table_name


logger = get_logger(__name__)

TABLE_NAME = "execution_receipts"


def save_execution_receipt(store: Any, request_id: str, user_id: str, receipt: ExecutionReceipt) -> ExecutionReceipt:
    now = now_iso()
    receipt_json = json_dumps(receipt.to_dict())
    log_db_write(
        logger,
        "保存执行回执 request_id=%s user_id=%s executed_by=%s logs=%s",
        request_id,
        user_id,
        receipt.executed_by,
        len(receipt.action_logs),
    )
    sql = f"""
        INSERT INTO `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
            (request_id, user_id, executed_by, receipt_json, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            user_id = VALUES(user_id),
            executed_by = VALUES(executed_by),
            receipt_json = VALUES(receipt_json),
            updated_at = VALUES(updated_at)
    """
    params = (request_id, user_id, receipt.executed_by, receipt_json, now, now)
    log_sql("upsert_execution_receipt", sql, params, store.db_settings, category="写库")
    try:
        execute_sql(sql, params, store.db_settings)
    except Exception as exc:
        logger.info("execution_receipts 表暂不可写，回退内存缓存 request_id=%s error=%s", request_id, exc)
    with store._write_lock, store.database.write_lock:
        store.database.execution_receipts[request_id] = {
            "request_id": request_id,
            "user_id": user_id,
            "executed_by": receipt.executed_by,
            "receipt_json": receipt_json,
            "created_at": now,
            "updated_at": now,
        }
    return receipt


def get_execution_receipt(store: Any, request_id: str) -> ExecutionReceipt | None:
    log_db_read(logger, "读取执行回执 request_id=%s", request_id)
    sql = f"""
        SELECT receipt_json
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE request_id = %s
        LIMIT 1
    """
    log_sql("select_execution_receipt", sql, (request_id,), store.db_settings, category="读库")
    try:
        row = fetch_one_row(sql, (request_id,), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实执行回执失败，回退内存缓存 request_id=%s error=%s", request_id, exc)
        row = None
    if row is not None:
        payload = dict(json_loads(row.get("receipt_json"), {}))
        return ExecutionReceipt.from_dict(payload)
    try:
        with store.database.write_lock:
            cached = store.database.execution_receipts.get(request_id)
    except Exception:
        cached = None
    if cached is None:
        return None
    return ExecutionReceipt.from_dict(dict(json_loads(cached["receipt_json"], {})))


def list_recent_execution_receipts(store: Any, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
    log_db_read(logger, "读取最近执行回执 user_id=%s limit=%s", user_id, limit)
    sql = f"""
        SELECT receipt_json
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE user_id = %s
        ORDER BY updated_at DESC
        LIMIT %s
    """
    log_sql("select_recent_execution_receipts", sql, (user_id, limit), store.db_settings, category="读库")
    try:
        rows = fetch_all_rows(sql, (user_id, limit), store.db_settings)
    except Exception as exc:
        logger.warning("读取真实执行回执失败，回退内存缓存 user_id=%s error=%s", user_id, exc)
        with store.database.write_lock:
            rows = [row for row in store.database.execution_receipts.values() if row["user_id"] == user_id]
        rows = sorted(rows, key=lambda item: item["updated_at"], reverse=True)[:limit]
    return [dict(json_loads(row["receipt_json"], {})) for row in rows]
