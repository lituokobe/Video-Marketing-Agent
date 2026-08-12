from __future__ import annotations

from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_db_audit
from lobster_orchestrator.core.stores.tables.identity_audit_table import record_event as record_identity_event
from lobster_orchestrator.core.stores.tables.user_table import (
    get_user_row as table_get_user_row,
    list_user_rows_by_user_id as table_list_user_rows_by_user_id,
    upsert_user_row as table_upsert_user_row,
)


logger = get_logger(__name__)


def resolve_user_id(
    store: Any,
    platform: str,
    external_user_id: str,
    preferred_user_id: str | None = None,
    display_name: str = "",
    metadata: dict[str, Any] | None = None,
) -> str:
    row = table_get_user_row(store, external_user_id)
    if row is not None:
        user_id = str(row.get("user_id", "")).strip() or "1"
        log_db_audit(
            logger,
            "从用户表解析外部身份 platform=%s external_user_id=%s user_id=%s",
            platform,
            external_user_id,
            user_id,
        )
    else:
        user_id = "1"
        log_db_audit(
            logger,
            "外部身份未命中，默认 user_id=1 platform=%s external_user_id=%s",
            platform,
            external_user_id,
        )
    record_identity_event(
        store,
        user_id=user_id,
        event_type="identity_resolved",
        platform=platform,
        external_user_id=external_user_id,
        payload={"preferred_user_id": preferred_user_id or "", "display_name": display_name, "metadata": metadata or {}},
    )
    return user_id


def bind_user_id(
    store: Any,
    platform: str,
    external_user_id: str,
    user_id: str,
    display_name: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    table_upsert_user_row(
        store,
        external_user_id=external_user_id,
        user_id=user_id,
        display_name=display_name,
        metadata=metadata,
    )
    record_identity_event(
        store,
        user_id=user_id,
        event_type="identity_bound",
        platform=platform.strip(),
        external_user_id=external_user_id.strip(),
        payload={"display_name": display_name, "metadata": metadata or {}},
    )
    return {
        "platform": platform.strip(),
        "external_user_id": external_user_id.strip(),
        "user_id": user_id.strip(),
        "display_name": display_name,
        "metadata": metadata or {},
        "created_at": "",
        "updated_at": "",
    }


def get_identity_link(store: Any, platform: str, external_user_id: str) -> dict[str, Any]:
    row = table_get_user_row(store, external_user_id)
    if row is None:
        log_db_audit(
            logger,
            "外部身份未命中，默认 user_id=1 platform=%s external_user_id=%s",
            platform,
            external_user_id,
        )
        return {
            "platform": platform.strip(),
            "external_user_id": external_user_id.strip(),
            "user_id": "1",
            "display_name": "",
            "metadata": {"fallback": True},
            "created_at": "",
            "updated_at": "",
        }
    return {
        "platform": platform.strip(),
        "external_user_id": row.get("openid", external_user_id.strip()),
        "user_id": str(row.get("user_id", "")).strip() or "1",
        "display_name": "",
        "metadata": {},
        "created_at": "",
        "updated_at": "",
    }


def list_user_identities(store: Any, user_id: str) -> list[dict[str, Any]]:
    rows = table_list_user_rows_by_user_id(store, user_id)
    return [
        {
            "platform": "",
            "external_user_id": row.get("openid", ""),
            "user_id": row.get("user_id", ""),
            "display_name": "",
            "metadata": {},
            "created_at": "",
            "updated_at": "",
        }
        for row in rows
    ]


def snapshot_user(store: Any, user_id: str) -> dict[str, Any]:
    from lobster_orchestrator.core.stores.relations.permission_relation import get_user_access_policy

    return {
        "user_id": user_id,
        "access_policy": get_user_access_policy(store, user_id).to_dict(),
        "identities": list_user_identities(store, user_id),
    }
