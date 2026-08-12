from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_db_read, log_db_write
from lobster_orchestrator.core.models import UserAccessPolicy
from lobster_orchestrator.core.stores.mysql_client import execute_sql, fetch_one_row, log_sql
from lobster_orchestrator.core.stores.table_utils import json_dumps, json_loads, table_name


logger = get_logger(__name__)

TABLE_NAME = "user_access_policies"


def get_user_access_policy(store: Any, user_id: str) -> UserAccessPolicy | None:
    log_db_read(logger, "读取用户权限 user_id=%s", user_id)
    sql = f"""
        SELECT user_id, platform_scopes_json, action_scopes_json, can_execute, metadata_json, updated_at
        FROM `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
        WHERE user_id = %s
    """
    log_sql("select_user_access_policy", sql, (user_id,), store.db_settings, category="读库")
    try:
        row = fetch_one_row(sql, (user_id,), store.db_settings)
    except Exception as exc:
        logger.info("权限表暂不可用，未读取到真实策略 user_id=%s error=%s", user_id, exc)
        row = None
    if row is None:
        return None
    return UserAccessPolicy(
        user_id=row.get("user_id", user_id),
        platform_scopes=list(json_loads(row.get("platform_scopes_json"), [])),
        action_scopes=list(json_loads(row.get("action_scopes_json"), [])),
        can_execute=bool(row.get("can_execute", 1)),
        metadata=dict(json_loads(row.get("metadata_json"), {})),
        updated_at=row.get("updated_at", ""),
    )


def set_user_access_policy(store: Any, policy: UserAccessPolicy) -> UserAccessPolicy:
    log_db_write(
        logger,
        "更新用户权限策略 user_id=%s can_execute=%s platform_scopes=%s action_scopes=%s",
        policy.user_id,
        policy.can_execute,
        policy.platform_scopes,
        policy.action_scopes,
    )
    sql = f"""
        INSERT INTO `{table_name(TABLE_NAME, store.db_settings.table_prefix)}`
            (user_id, platform_scopes_json, action_scopes_json, can_execute, metadata_json, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            platform_scopes_json = VALUES(platform_scopes_json),
            action_scopes_json = VALUES(action_scopes_json),
            can_execute = VALUES(can_execute),
            metadata_json = VALUES(metadata_json),
            updated_at = VALUES(updated_at)
    """
    params = (
        policy.user_id,
        json_dumps(policy.platform_scopes),
        json_dumps(policy.action_scopes),
        1 if policy.can_execute else 0,
        json_dumps(policy.metadata),
        policy.updated_at,
        policy.updated_at,
    )
    log_sql("upsert_user_access_policy", sql, params, store.db_settings, category="写库")
    try:
        execute_sql(sql, params, store.db_settings)
    except Exception as exc:
        logger.info("权限表暂不可写，写入失败 user_id=%s error=%s", policy.user_id, exc)
    with store._write_lock, store.database.write_lock:
        created_at = store.database.user_access_policies.get(policy.user_id, {}).get("created_at", policy.updated_at)
        store.database.user_access_policies[policy.user_id] = {
            "user_id": policy.user_id,
            "platform_scopes_json": json_dumps(policy.platform_scopes),
            "action_scopes_json": json_dumps(policy.action_scopes),
            "can_execute": 1 if policy.can_execute else 0,
            "metadata_json": json_dumps(policy.metadata),
            "created_at": created_at,
            "updated_at": policy.updated_at,
        }
    return policy
