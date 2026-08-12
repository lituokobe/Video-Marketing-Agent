from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from hashlib import sha1
import json
import re
from threading import RLock
from typing import Any

from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.logging import log_db_audit, log_db_read, log_db_write, log_business
from lobster_orchestrator.core.models import UserAccessPolicy
from lobster_orchestrator.core.settings import DatabaseSettings, get_database_settings
from lobster_orchestrator.core.stores.mysql_client import execute_sql, fetch_one_row, get_database, log_sql
from lobster_orchestrator.core.stores.tables.identity_audit_table import record_event as table_record_identity_event
from lobster_orchestrator.core.stores.relations.identity_relation import (
    bind_user_id as relation_bind_user_id,
    get_identity_link as relation_get_identity_link,
    list_user_identities as relation_list_user_identities,
    resolve_user_id as relation_resolve_user_id,
    snapshot_user as relation_snapshot_user,
)
from lobster_orchestrator.core.stores.relations.permission_relation import (
    can_execute_action as relation_can_execute_action,
    filter_requested_platforms as relation_filter_requested_platforms,
    get_user_access_policy as relation_get_user_access_policy,
    set_user_access_policy as relation_set_user_access_policy,
)


logger = get_logger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_scope(scope: str) -> str:
    return scope.strip().lower()


def _empty_access_policy(user_id: str, updated_at: str = "") -> UserAccessPolicy:
    return UserAccessPolicy(user_id=user_id, platform_scopes=[], action_scopes=[], can_execute=True, metadata={}, updated_at=updated_at)


def _table_name(base: str, prefix: str = "") -> str:
    clean_prefix = prefix.strip()
    return f"{clean_prefix}{base}" if clean_prefix else base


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


def action_scope_matches(action_type: str, allowed_scopes: list[str]) -> bool:
    if not allowed_scopes:
        return True
    normalized_allowed = [_normalize_scope(item) for item in allowed_scopes]
    if "*" in normalized_allowed or "ad:*" in normalized_allowed or "report:*" in normalized_allowed:
        return True

    action_scope = _normalize_scope(action_scope_for(action_type))
    raw_action = _normalize_scope(action_type)
    return action_scope in normalized_allowed or raw_action in normalized_allowed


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


@dataclass(slots=True)
class IdentityLink:
    platform: str
    external_user_id: str
    user_id: str
    display_name: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "IdentityLink":
        return cls(
            platform=row.get("platform", ""),
            external_user_id=row.get("external_user_id") or row.get("openid", ""),
            user_id=row.get("user_id", ""),
            display_name=row.get("display_name", ""),
            metadata=json.loads(row.get("metadata_json") or "{}") if isinstance(row.get("metadata_json"), str) else dict(row.get("metadata_json") or {}),
            created_at=row.get("created_at", ""),
            updated_at=row.get("updated_at", ""),
        )


class IdentityStore:
    def __init__(self, db_settings: DatabaseSettings | None = None) -> None:
        self.db_settings = db_settings or get_database_settings()
        self.database = get_database(self.db_settings)
        self._write_lock = RLock()

    def record_event(
        self,
        user_id: str,
        event_type: str,
        platform: str = "",
        external_user_id: str = "",
        payload: dict[str, Any] | None = None,
    ) -> None:
        return table_record_identity_event(
            self,
            user_id=user_id,
            event_type=event_type,
            platform=platform,
            external_user_id=external_user_id,
            payload=payload,
        )

    def _default_user_id(self, platform: str, external_user_id: str) -> str:
        raw = f"{platform}:{external_user_id}".encode("utf-8")
        digest = sha1(raw).hexdigest()[:12]
        prefix = re.sub(r"[^a-zA-Z0-9]+", "_", platform.strip().lower() or "user").strip("_")
        return f"{prefix}_{digest}"

    def _ensure_default_policy(self, user_id: str) -> None:
        if user_id in self.database.user_access_policies:
            return
        now = _now_iso()
        self.database.user_access_policies[user_id] = {
            "user_id": user_id,
            "platform_scopes_json": json.dumps([], ensure_ascii=False),
            "action_scopes_json": json.dumps([], ensure_ascii=False),
            "can_execute": 1,
            "metadata_json": json.dumps({"bootstrap": True, "mode": "allow_all"}, ensure_ascii=False),
            "created_at": now,
            "updated_at": now,
        }

    def resolve_user_id(
        self,
        platform: str,
        external_user_id: str,
        preferred_user_id: str | None = None,
        display_name: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        return relation_resolve_user_id(
            self,
            platform=platform,
            external_user_id=external_user_id,
            preferred_user_id=preferred_user_id,
            display_name=display_name,
            metadata=metadata,
        )

    def bind_user_id(
        self,
        platform: str,
        external_user_id: str,
        user_id: str,
        display_name: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> IdentityLink:
        linked = relation_bind_user_id(
            self,
            platform=platform,
            external_user_id=external_user_id,
            user_id=user_id,
            display_name=display_name,
            metadata=metadata,
        )
        return IdentityLink.from_row(linked)

    def get_identity_link(self, platform: str, external_user_id: str) -> IdentityLink:
        return IdentityLink.from_row(relation_get_identity_link(self, platform, external_user_id))

    def list_user_identities(self, user_id: str) -> list[dict[str, Any]]:
        return relation_list_user_identities(self, user_id)

    def get_user_access_policy(self, user_id: str) -> UserAccessPolicy:
        return relation_get_user_access_policy(self, user_id)

    def set_user_access_policy(
        self,
        user_id: str,
        platform_scopes: list[str] | None = None,
        action_scopes: list[str] | None = None,
        can_execute: bool = True,
        metadata: dict[str, Any] | None = None,
    ) -> UserAccessPolicy:
        return relation_set_user_access_policy(
            self,
            user_id=user_id,
            platform_scopes=platform_scopes,
            action_scopes=action_scopes,
            can_execute=can_execute,
            metadata=metadata,
        )

    def filter_requested_platforms(self, user_id: str, requested_platforms: list[str]) -> tuple[list[str], list[str], UserAccessPolicy]:
        return relation_filter_requested_platforms(self, user_id, requested_platforms)

    def can_execute_action(self, user_id: str, action_type: str) -> bool:
        return relation_can_execute_action(self, user_id, action_type)

    def snapshot_user(self, user_id: str) -> dict[str, Any]:
        return relation_snapshot_user(self, user_id)
