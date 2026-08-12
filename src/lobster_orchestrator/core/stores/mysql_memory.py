from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
from threading import RLock
from typing import Any

from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.models import ApprovalRequest, ApprovalStatus, ExecutionPlan, ExecutionReceipt
from lobster_orchestrator.core.settings import DatabaseSettings, get_analytics_settings, get_database_settings
from lobster_orchestrator.analytics.clickhouse_store import ClickHouseAnalyticsStore
from lobster_orchestrator.core.stores.mysql_client import get_database
from lobster_orchestrator.core.stores.relations.memory_relation import (
    append_message as relation_append_message,
    get_approval_request as relation_get_approval_request,
    get_execution_receipt as relation_get_execution_receipt,
    get_pending_plan as relation_get_pending_plan,
    get_recent_messages as relation_get_recent_messages,
    get_user_context as relation_get_user_context,
    get_user_session as relation_get_user_session,
    list_pending_approvals as relation_list_pending_approvals,
    list_recent_execution_receipts as relation_list_recent_execution_receipts,
    list_recent_plans as relation_list_recent_plans,
    save_approval_request as relation_save_approval_request,
    save_execution_receipt as relation_save_execution_receipt,
    save_pending_plan as relation_save_pending_plan,
    update_approval_status as relation_update_approval_status,
)
from lobster_orchestrator.core.stores.relations.campaign_relation import (
    build_campaign_history_context as relation_build_campaign_history_context,
    get_campaign_record as relation_get_campaign_record,
    list_campaign_records as relation_list_campaign_records,
    list_campaign_rollup_snapshots as relation_list_campaign_rollup_snapshots,
    save_campaign_record as relation_save_campaign_record,
    save_campaign_rollup_snapshot as relation_save_campaign_rollup_snapshot,
)


logger = get_logger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _compact_text(text: str, limit: int = 96) -> str:
    normalized = " ".join((text or "").split()).strip()
    if not normalized:
        return ""
    if len(normalized) <= limit:
        return normalized
    return normalized[: max(1, limit - 1)].rstrip() + "…"


def _stringify_value(value: Any) -> str:
    if isinstance(value, (list, tuple, set)):
        items = [str(item).strip() for item in value if str(item).strip()]
        return ",".join(items)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value).strip()


def _dedupe_keep_order(items: list[str], limit: int | None = None) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        normalized = " ".join(str(item).split()).strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
        if limit is not None and len(result) >= limit:
            break
    return result


def _summarize_role(role: str) -> str:
    normalized = (role or "").strip().lower()
    if normalized == "user":
        return "用户"
    if normalized == "assistant":
        return "龙虾回复"
    if normalized == "system":
        return "系统"
    return normalized or "消息"


def _keyword_facts(content: str) -> list[str]:
    text = content or ""
    lower = text.lower()
    facts: list[str] = []
    if "抖音" in text or "douyin" in lower:
        facts.append("平台:抖音")
    if "快手" in text or "kuaishou" in lower:
        facts.append("平台:快手")
    if "视频号" in text or "wechat_video" in lower:
        facts.append("平台:微信视频号")
    if any(keyword in text for keyword in ["数据", "报表", "分析", "查看"]):
        facts.append("目标:查看/分析数据")
    if any(keyword in text for keyword in ["创建", "新建", "投放"]):
        facts.append("动作:创建/投放")
    if any(keyword in text for keyword in ["修改", "调整", "优化"]):
        facts.append("动作:修改/优化")
    if "调价" in text or "预算" in text:
        facts.append("动作:调整预算")
    if "暂停" in text:
        facts.append("动作:暂停")
    if "恢复" in text:
        facts.append("动作:恢复")
    if "确认" in text:
        facts.append("动作:确认审批")
    return facts


def _metadata_facts(metadata: dict[str, Any]) -> list[str]:
    facts: list[str] = []
    key_labels = {
        "requested_by": "请求人",
        "source_platform": "来源平台",
        "source_user_id": "来源用户",
        "plan_id": "方案",
        "approval_request_id": "审批单",
        "execution_request_id": "执行单",
        "request_id": "请求",
    }
    for key, label in key_labels.items():
        value = metadata.get(key)
        if value:
            facts.append(f"{label}:{_stringify_value(value)}")

    list_labels = {
        "channels": "请求渠道",
        "allowed_platforms": "可见平台",
        "allowed_actions": "可执行动作",
        "denied_channels": "拒绝平台",
    }
    for key, label in list_labels.items():
        value = metadata.get(key)
        if value:
            facts.append(f"{label}:{_stringify_value(value)}")

    bool_labels = {
        "can_execute": "可执行",
        "require_approval": "需审批",
    }
    for key, label in bool_labels.items():
        if key in metadata:
            facts.append(f"{label}:{'是' if bool(metadata.get(key)) else '否'}")

    type_value = metadata.get("type")
    if type_value:
        facts.append(f"消息类型:{_stringify_value(type_value)}")

    return facts


def _build_summary_line(role: str, content: str) -> str:
    prefix = _summarize_role(role)
    compact = _compact_text(content, 88)
    if compact:
        return f"{prefix}：{compact}"
    return f"{prefix}：<空>"


class ConversationMemoryStore:
    def __init__(self, db_settings: DatabaseSettings | None = None, db_path: str | Path | None = None) -> None:
        self.db_settings = db_settings or get_database_settings()
        self.db_path = Path(db_path).expanduser() if db_path else None
        self.database = get_database(self.db_settings)
        self.analytics_store = ClickHouseAnalyticsStore(get_analytics_settings())
        self._write_lock = RLock()

    def append_message(
        self,
        user_id: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        relation_append_message(self, user_id=user_id, role=role, content=content, metadata=metadata)

    def get_recent_messages(self, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
        return relation_get_recent_messages(self, user_id=user_id, limit=limit)

    def save_pending_plan(self, request_id: str, user_id: str, plan: ExecutionPlan) -> None:
        relation_save_pending_plan(self, request_id=request_id, user_id=user_id, plan=plan)

    def get_pending_plan(self, request_id: str) -> ExecutionPlan:
        return relation_get_pending_plan(self, request_id=request_id)

    def save_approval_request(self, request: ApprovalRequest, plan: ExecutionPlan) -> ApprovalRequest:
        return relation_save_approval_request(self, request=request, plan=plan)

    def get_approval_request(self, request_id: str) -> ApprovalRequest:
        return relation_get_approval_request(self, request_id=request_id)

    def update_approval_status(self, request_id: str, status: ApprovalStatus) -> ApprovalRequest:
        return relation_update_approval_status(self, request_id=request_id, status=status)

    def list_pending_approvals(self, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
        return relation_list_pending_approvals(self, user_id=user_id, limit=limit)

    def list_recent_plans(self, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
        return relation_list_recent_plans(self, user_id=user_id, limit=limit)

    def save_execution_receipt(self, request_id: str, receipt: ExecutionReceipt) -> None:
        relation_save_execution_receipt(self, request_id=request_id, receipt=receipt)

    def get_execution_receipt(self, request_id: str) -> ExecutionReceipt | None:
        return relation_get_execution_receipt(self, request_id=request_id)

    def list_recent_execution_receipts(self, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
        return relation_list_recent_execution_receipts(self, user_id=user_id, limit=limit)

    def get_user_context(
        self,
        user_id: str,
        history_limit: int = 8,
        fact_limit: int = 12,
    ) -> dict[str, Any]:
        return relation_get_user_context(self, user_id=user_id, history_limit=history_limit, fact_limit=fact_limit)

    def get_user_session(self, user_id: str, history_limit: int = 20) -> dict[str, Any]:
        return relation_get_user_session(self, user_id=user_id, history_limit=history_limit)

    def save_campaign_record(self, record: dict[str, Any]) -> dict[str, Any]:
        return relation_save_campaign_record(self, record)

    def get_campaign_record(self, campaign_id: str) -> dict[str, Any] | None:
        return relation_get_campaign_record(self, campaign_id)

    def list_campaign_records(
        self,
        user_id: str = "",
        platform: str = "",
        city: str = "",
        event_type: str = "",
        event_id: str = "",
        status: str = "",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        return relation_list_campaign_records(
            self,
            user_id=user_id,
            platform=platform,
            city=city,
            event_type=event_type,
            event_id=event_id,
            status=status,
            limit=limit,
        )

    def save_campaign_rollup_snapshot(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        return relation_save_campaign_rollup_snapshot(self, snapshot)

    def list_campaign_rollup_snapshots(
        self,
        campaign_id: str = "",
        user_id: str = "",
        platform: str = "",
        city: str = "",
        event_type: str = "",
        event_id: str = "",
        rollup_scope: str = "",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        return relation_list_campaign_rollup_snapshots(
            self,
            campaign_id=campaign_id,
            user_id=user_id,
            platform=platform,
            city=city,
            event_type=event_type,
            event_id=event_id,
            rollup_scope=rollup_scope,
            limit=limit,
        )

    def get_campaign_history_context(
        self,
        *,
        user_id: str = "",
        platform: str = "",
        city: str = "",
        event_type: str = "",
        event_name: str = "",
        event_id: str = "",
        campaign_id: str = "",
        limit: int = 8,
    ) -> dict[str, Any]:
        return relation_build_campaign_history_context(
            self,
            user_id=user_id,
            platform=platform,
            city=city,
            event_type=event_type,
            event_name=event_name,
            event_id=event_id,
            campaign_id=campaign_id,
            limit=limit,
        )
