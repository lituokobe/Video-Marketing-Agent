from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_business, log_db_audit, log_db_read, log_db_write
from lobster_orchestrator.core.models import UserAccessPolicy
from lobster_orchestrator.core.stores.tables.user_access_policies_table import (
    get_user_access_policy as table_get_user_access_policy,
    set_user_access_policy as table_set_user_access_policy,
)
from lobster_orchestrator.core.stores.table_utils import json_dumps, json_loads, now_iso


logger = get_logger(__name__)


ACTION_SCOPE_ALIASES: dict[str, str] = {
    "expand_delivery": "ad:adjust_budget",
    "control_frequency": "ad:update",
    "optimize_clickthrough": "ad:update",
    "lower_cpc": "ad:adjust_budget",
    "improve_conversion": "ad:update",
    "reduce_cpa": "ad:adjust_budget",
    "reduce_budget": "ad:adjust_budget",
    "increase_budget": "ad:adjust_budget",
    "refresh_creative": "ad:create",
    "narrow_audience": "ad:update",
    "optimize_schedule": "ad:update",
    "rebuild_structure": "ad:update",
    "inspect_anomaly": "report:read",
}

DEFAULT_PLATFORM_SCOPES = ["douyin", "kuaishou", "wechat_video"]
DEFAULT_ACTION_SCOPES = [
    "report:read",
    "ad:create",
    "ad:update",
    "ad:adjust_budget",
    "ad:pause",
    "ad:resume",
    "ad:execute",
]


def _normalize_scope(scope: str) -> str:
    return scope.strip().lower()


def action_scope_for(action_type: str) -> str:
    normalized = _normalize_scope(action_type)
    if not normalized:
        return "ad:execute"
    return ACTION_SCOPE_ALIASES.get(normalized, f"ad:{normalized}")


def platform_scope_matches(platform: str, allowed_platforms: list[str]) -> bool:
    if not allowed_platforms:
        return True
    normalized = _normalize_scope(platform)
    normalized_allowed = [_normalize_scope(item) for item in allowed_platforms]
    if "*" in normalized_allowed:
        return True
    return normalized in normalized_allowed


def filter_allowed_platforms(requested: list[str], allowed_platforms: list[str]) -> tuple[list[str], list[str]]:
    if not requested:
        return requested, []
    allowed: list[str] = []
    denied: list[str] = []
    for platform in requested:
        if platform_scope_matches(platform, allowed_platforms):
            if platform not in allowed:
                allowed.append(platform)
        else:
            denied.append(platform)
    return allowed, denied


def action_scope_matches(action_type: str, allowed_scopes: list[str]) -> bool:
    if not allowed_scopes:
        return True
    normalized_allowed = [_normalize_scope(item) for item in allowed_scopes]
    if "*" in normalized_allowed or "ad:*" in normalized_allowed or "report:*" in normalized_allowed:
        return True
    action_scope = _normalize_scope(action_scope_for(action_type))
    raw_action = _normalize_scope(action_type)
    return action_scope in normalized_allowed or raw_action in normalized_allowed


def get_user_access_policy(store: Any, user_id: str) -> UserAccessPolicy:
    log_db_read(logger, "读取用户权限 user_id=%s", user_id)
    policy = table_get_user_access_policy(store, user_id)
    if policy is not None:
        return policy
    return UserAccessPolicy(
        user_id=user_id,
        platform_scopes=[],
        action_scopes=[],
        can_execute=True,
        metadata={"bootstrap": True, "mode": "allow_all"},
        updated_at=now_iso(),
    )


def set_user_access_policy(
    store: Any,
    user_id: str,
    platform_scopes: list[str] | None = None,
    action_scopes: list[str] | None = None,
    can_execute: bool = True,
    metadata: dict[str, Any] | None = None,
) -> UserAccessPolicy:
    log_db_write(
        logger,
        "更新用户权限策略 user_id=%s can_execute=%s platform_scopes=%s action_scopes=%s",
        user_id,
        can_execute,
        platform_scopes,
        action_scopes,
    )
    current = get_user_access_policy(store, user_id)
    policy = UserAccessPolicy(
        user_id=user_id,
        platform_scopes=list(platform_scopes or current.platform_scopes),
        action_scopes=list(action_scopes or current.action_scopes),
        can_execute=can_execute,
        metadata=dict(metadata or current.metadata),
        updated_at=now_iso(),
    )
    table_set_user_access_policy(store, policy)
    store.record_event(user_id=user_id, event_type="access_policy_updated", payload=policy.to_dict())
    return policy


def filter_requested_platforms(
    store: Any,
    user_id: str,
    requested_platforms: list[str],
) -> tuple[list[str], list[str], UserAccessPolicy]:
    policy = get_user_access_policy(store, user_id)
    if not requested_platforms:
        requested_platforms = list(policy.platform_scopes)
    allowed, denied = filter_allowed_platforms(requested_platforms, policy.platform_scopes)
    log_business(
        logger,
        "平台权限校验 user_id=%s requested=%s allowed=%s denied=%s",
        user_id,
        requested_platforms,
        allowed,
        denied,
    )
    return allowed, denied, policy


def can_execute_action(store: Any, user_id: str, action_type: str) -> bool:
    policy = get_user_access_policy(store, user_id)
    if not policy.can_execute:
        log_db_audit(logger, "动作被禁止，can_execute=false user_id=%s action_type=%s", user_id, action_type)
        return False
    allowed = action_scope_matches(action_type, policy.action_scopes)
    log_business(
        logger,
        "动作权限校验 user_id=%s action_type=%s allowed=%s scopes=%s",
        user_id,
        action_type,
        allowed,
        policy.action_scopes,
    )
    return allowed
