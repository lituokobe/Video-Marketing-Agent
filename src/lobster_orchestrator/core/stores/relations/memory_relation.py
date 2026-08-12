from __future__ import annotations

from datetime import datetime, timezone
from collections import Counter
import json
from typing import Any

from lobster_orchestrator.core.logging import get_logger, log_business, log_db_write
from lobster_orchestrator.core.models import ApprovalRequest, ApprovalStatus, ExecutionPlan, ExecutionReceipt
from lobster_orchestrator.core.stores.tables.approval_requests_table import (
    get_approval_request as table_get_approval_request,
    list_pending_approvals as table_list_pending_approvals,
    save_approval_request as table_save_approval_request,
    update_approval_status as table_update_approval_status,
)
from lobster_orchestrator.core.stores.tables.messages_table import (
    append_message as table_append_message,
    get_recent_messages as table_get_recent_messages,
    search_related_messages as table_search_related_messages,
)
from lobster_orchestrator.core.stores.tables.execution_receipts_table import (
    get_execution_receipt as table_get_execution_receipt,
    list_recent_execution_receipts as table_list_recent_execution_receipts,
    save_execution_receipt as table_save_execution_receipt,
)
from lobster_orchestrator.core.stores.tables.pending_plans_table import (
    get_pending_plan as table_get_pending_plan,
    list_recent_plans as table_list_recent_plans,
    save_pending_plan as table_save_pending_plan,
)


logger = get_logger(__name__)


def _analytics_store(store: Any) -> Any | None:
    analytics_store = getattr(store, "analytics_store", None)
    if analytics_store is None:
        return None
    if not getattr(analytics_store, "enabled", False):
        return None
    return analytics_store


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


def _ensure_memory_context(store: Any, user_id: str) -> dict[str, Any]:
    with store.database.write_lock:
        context = store.database.memory_contexts.get(user_id)
        if context is None:
            context = {
                "user_id": user_id,
                "summary_lines": [],
                "facts": [],
                "message_count": 0,
                "last_role": "",
                "last_message": "",
                "last_updated_at": "",
                "memory_profile": {},
                "profile_notes": [],
            }
            store.database.memory_contexts[user_id] = context
        return context


def _update_memory_context(
    store: Any,
    user_id: str,
    role: str,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    metadata = metadata or {}
    summary_line = _build_summary_line(role, content)
    fact_candidates = _metadata_facts(metadata) + _keyword_facts(content)
    now = _now_iso()
    with store._write_lock, store.database.write_lock:
        context = _ensure_memory_context(store, user_id)
        summary_lines = list(context.get("summary_lines", []))
        if summary_line:
            summary_lines.append(summary_line)
        summary_lines = summary_lines[-6:]
        facts = list(context.get("facts", []))
        facts.extend(fact_candidates)
        facts = _dedupe_keep_order(facts, limit=12)
        context.update(
            {
                "summary_lines": summary_lines,
                "facts": facts,
                "message_count": int(context.get("message_count", 0)) + 1,
                "last_role": role,
                "last_message": _compact_text(content, 240),
                "last_updated_at": now,
            }
        )


def _touch_memory_context(
    store: Any,
    user_id: str,
    summary_line: str = "",
    facts: list[str] | None = None,
) -> None:
    now = _now_iso()
    with store._write_lock, store.database.write_lock:
        context = _ensure_memory_context(store, user_id)
        summary_lines = list(context.get("summary_lines", []))
        if summary_line:
            summary_lines.append(_compact_text(summary_line, 88))
        summary_lines = summary_lines[-6:]
        merged_facts = list(context.get("facts", []))
        if facts:
            merged_facts.extend(facts)
        merged_facts = _dedupe_keep_order(merged_facts, limit=12)
        context.update(
            {
                "summary_lines": summary_lines,
                "facts": merged_facts,
                "last_updated_at": now,
            }
        )


def _fact_terms(fact: str) -> list[str]:
    normalized = (fact or "").strip()
    if not normalized:
        return []
    mapping = {
        "平台:抖音": ["抖音", "douyin"],
        "平台:快手": ["快手", "kuaishou"],
        "平台:微信视频号": ["微信视频号", "视频号", "wechat_video"],
        "目标:查看/分析数据": ["数据", "分析", "报表", "查看"],
        "动作:创建/投放": ["创建", "投放"],
        "动作:修改/优化": ["修改", "优化"],
        "动作:调整预算": ["预算", "调价", "调整"],
        "动作:暂停": ["暂停"],
        "动作:恢复": ["恢复"],
        "动作:确认审批": ["确认", "审批"],
    }
    if normalized in mapping:
        return list(mapping[normalized])
    if ":" in normalized:
        label, value = normalized.split(":", 1)
        ignored_labels = {"请求人", "来源平台", "来源用户", "方案", "审批单", "执行单", "请求"}
        if label in ignored_labels:
            return []
        return [item.strip() for item in value.split(",") if item.strip()]
    return [normalized]


def _contains_term(content: str, keyword: str) -> bool:
    if not keyword:
        return False
    if keyword.isascii():
        return keyword.lower() in content.lower()
    return keyword in content


def _text_signals(text: str) -> list[str]:
    content = (text or "").strip()
    if not content:
        return []
    signals: list[str] = []
    platform_map = {
        "抖音": ["平台:抖音"],
        "douyin": ["平台:抖音"],
        "快手": ["平台:快手"],
        "kuaishou": ["平台:快手"],
        "视频号": ["平台:微信视频号"],
        "wechat_video": ["平台:微信视频号"],
    }
    for keyword, labels in platform_map.items():
        if _contains_term(content, keyword):
            signals.extend(labels)

    dimension_map = {
        "点击": ["维度:点击"],
        "ctr": ["维度:点击"],
        "转化": ["维度:转化"],
        "cvr": ["维度:转化"],
        "展现": ["维度:展现"],
        "曝光": ["维度:展现"],
        "预算": ["维度:预算"],
        "调价": ["维度:预算"],
        "素材": ["维度:素材"],
        "人群": ["维度:人群"],
        "时段": ["维度:时段"],
        "结构": ["维度:结构"],
        "异常": ["维度:异常"],
    }
    for keyword, labels in dimension_map.items():
        if _contains_term(content, keyword):
            signals.extend(labels)

    intent_map = {
        "分析": ["意图:分析"],
        "数据": ["意图:分析"],
        "报表": ["意图:分析"],
        "优化": ["意图:优化"],
        "创建": ["意图:执行"],
        "新建": ["意图:执行"],
        "投放": ["意图:执行"],
        "修改": ["意图:执行"],
        "调整": ["意图:执行"],
        "暂停": ["意图:执行"],
        "恢复": ["意图:执行"],
        "确认": ["意图:审批"],
        "审批": ["意图:审批"],
    }
    for keyword, labels in intent_map.items():
        if _contains_term(content, keyword):
            signals.extend(labels)
    return _dedupe_keep_order(signals, limit=16)


def _collect_memory_terms(
    recent_messages: list[dict[str, Any]],
    summary_lines: list[str],
    facts: list[str],
) -> list[str]:
    seeds: list[str] = []
    if recent_messages:
        seeds.extend(_text_signals(str(recent_messages[-1].get("content", ""))))
        for message in recent_messages[-3:]:
            seeds.extend(_text_signals(str(message.get("content", ""))))
    for line in summary_lines[-3:]:
        seeds.extend(_text_signals(line))
    for fact in facts[-8:]:
        seeds.extend(_fact_terms(fact))
    return _dedupe_keep_order(seeds, limit=12)


def _build_memory_profile(
    recent_messages: list[dict[str, Any]],
    summary_lines: list[str],
    facts: list[str],
    pending_approvals: list[dict[str, Any]],
    pending_plans: list[dict[str, Any]],
) -> dict[str, Any]:
    platform_counter: Counter[str] = Counter()
    dimension_counter: Counter[str] = Counter()
    action_counter: Counter[str] = Counter()
    intent_counter: Counter[str] = Counter()
    for message in recent_messages:
        for signal in _text_signals(str(message.get("content", ""))):
            if signal.startswith("平台:"):
                platform_counter[signal] += 1
            elif signal.startswith("维度:"):
                dimension_counter[signal] += 1
            elif signal.startswith("动作:"):
                action_counter[signal] += 1
            elif signal.startswith("意图:"):
                intent_counter[signal] += 1
    for fact in facts:
        for term in _fact_terms(fact):
            if term in {"抖音", "douyin"}:
                platform_counter["平台:抖音"] += 1
            elif term in {"快手", "kuaishou"}:
                platform_counter["平台:快手"] += 1
            elif term in {"微信视频号", "视频号", "wechat_video"}:
                platform_counter["平台:微信视频号"] += 1
            elif term in {"点击", "ctr"}:
                dimension_counter["维度:点击"] += 1
            elif term in {"转化", "cvr"}:
                dimension_counter["维度:转化"] += 1
            elif term in {"展现", "曝光"}:
                dimension_counter["维度:展现"] += 1
            elif term in {"预算", "调价", "调整"}:
                dimension_counter["维度:预算"] += 1
            elif term == "素材":
                dimension_counter["维度:素材"] += 1
            elif term == "人群":
                dimension_counter["维度:人群"] += 1
            elif term == "时段":
                dimension_counter["维度:时段"] += 1
            elif term == "结构":
                dimension_counter["维度:结构"] += 1
            elif term == "异常":
                dimension_counter["维度:异常"] += 1
            elif term in {"创建", "投放"}:
                action_counter["动作:创建/投放"] += 1
            elif term in {"修改", "优化"}:
                action_counter["动作:修改/优化"] += 1
            elif term in {"预算", "调价"}:
                action_counter["动作:调整预算"] += 1
            elif term == "暂停":
                action_counter["动作:暂停"] += 1
            elif term == "恢复":
                action_counter["动作:恢复"] += 1
            elif term in {"确认", "审批"}:
                intent_counter["意图:审批"] += 1
    last_message = recent_messages[-1].get("content", "") if recent_messages else ""
    dominant_platforms = [item for item, _ in platform_counter.most_common(3)]
    dominant_dimensions = [item for item, _ in dimension_counter.most_common(4)]
    dominant_actions = [item for item, _ in action_counter.most_common(4)]
    dominant_intents = [item for item, _ in intent_counter.most_common(4)]
    approval_bias = "审批优先" if intent_counter.get("意图:审批", 0) or pending_approvals else "直接分析"
    if pending_plans and not dominant_actions:
        dominant_actions = ["动作:确认审批"]
    profile_lines = [
        f"主平台:{'、'.join(dominant_platforms) or '未识别'}",
        f"主维度:{'、'.join(dominant_dimensions) or '未识别'}",
        f"主动作:{'、'.join(dominant_actions) or '未识别'}",
        f"主意图:{'、'.join(dominant_intents) or '未识别'}",
        f"交互风格:{approval_bias}",
    ]
    return {
        "message_count": len(recent_messages),
        "dominant_platforms": dominant_platforms,
        "dominant_dimensions": dominant_dimensions,
        "dominant_actions": dominant_actions,
        "dominant_intents": dominant_intents,
        "approval_bias": approval_bias,
        "profile_lines": profile_lines,
        "last_message": _compact_text(str(last_message), 160),
        "summary_depth": len(summary_lines),
        "fact_depth": len(facts),
        "pending_approvals_count": len(pending_approvals),
        "pending_plans_count": len(pending_plans),
    }


def _collect_related_history(
    store: Any,
    user_id: str,
    recent_messages: list[dict[str, Any]],
    summary_lines: list[str],
    facts: list[str],
    limit: int = 6,
) -> list[dict[str, Any]]:
    seeds = _collect_memory_terms(recent_messages, summary_lines, facts)
    if not seeds:
        return []
    related_rows = table_search_related_messages(store, user_id=user_id, keywords=seeds, limit=max(limit * 2, 8))
    recent_signatures = {
        (_compact_text(str(item.get("content", "")), 240), str(item.get("created_at", "")))
        for item in recent_messages
    }
    related_history: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for row in related_rows:
        signature = (_compact_text(str(row.get("content", "")), 240), str(row.get("created_at", "")))
        if signature in recent_signatures or signature in seen:
            continue
        seen.add(signature)
        related_history.append(
            {
                "role": row.get("role", ""),
                "content": row.get("content", ""),
                "metadata": dict(row.get("metadata", {})),
                "created_at": row.get("created_at", ""),
            }
        )
        if len(related_history) >= limit:
            break
    return related_history


def append_message(store: Any, user_id: str, role: str, content: str, metadata: dict[str, Any] | None = None) -> None:
    table_append_message(store, user_id=user_id, role=role, content=content, metadata=metadata)
    _update_memory_context(store, user_id=user_id, role=role, content=content, metadata=metadata)


def get_recent_messages(store: Any, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
    analytics_store = _analytics_store(store)
    if analytics_store is not None:
        try:
            return analytics_store.get_recent_messages(user_id=user_id, limit=limit)
        except Exception as exc:
            logger.warning("ClickHouse 读取最近消息失败，回退 MySQL user_id=%s error=%s", user_id, exc)
    return table_get_recent_messages(store, user_id=user_id, limit=limit)


def save_pending_plan(store: Any, request_id: str, user_id: str, plan: ExecutionPlan) -> None:
    existing_plan = None
    try:
        existing_plan = table_get_pending_plan(store, request_id=request_id)
    except Exception:
        existing_plan = None
    if existing_plan is not None and existing_plan.to_dict() == plan.to_dict():
        log_db_write(logger, "待执行方案已存在，跳过重复写入 request_id=%s user_id=%s plan_id=%s", request_id, user_id, plan.plan_id)
        return
    table_save_pending_plan(store, request_id=request_id, user_id=user_id, plan=plan)
    _touch_memory_context(
        store,
        user_id=user_id,
        summary_line=f"待执行方案已保存 request_id={request_id} plan_id={plan.plan_id}",
        facts=[f"待执行方案:{plan.plan_id}", f"方案请求:{request_id}"],
    )


def get_pending_plan(store: Any, request_id: str) -> ExecutionPlan:
    analytics_store = _analytics_store(store)
    if analytics_store is not None:
        try:
            payload = analytics_store.get_pending_plan(request_id)
            if payload is not None:
                return ExecutionPlan.from_dict(payload)
        except Exception as exc:
            logger.warning("ClickHouse 读取待执行方案失败，回退 MySQL request_id=%s error=%s", request_id, exc)
    return table_get_pending_plan(store, request_id=request_id)


def save_approval_request(store: Any, request: ApprovalRequest, plan: ExecutionPlan) -> ApprovalRequest:
    existing_request = None
    try:
        existing_request = table_get_approval_request(store, request_id=request.request_id)
    except Exception:
        existing_request = None
    if existing_request is not None and existing_request.to_dict() == request.to_dict():
        log_db_write(
            logger,
            "审批单已存在，跳过重复写入 request_id=%s user_id=%s plan_id=%s",
            request.request_id,
            request.user_id,
            plan.plan_id,
        )
        return existing_request
    table_save_approval_request(store, request=request, plan=plan)
    _touch_memory_context(
        store,
        user_id=request.user_id or plan.user_id or request.requested_by,
        summary_line=f"审批单已保存 request_id={request.request_id} status={request.status.value}",
        facts=[f"审批单:{request.request_id}", f"审批状态:{request.status.value}"],
    )
    return request


def get_approval_request(store: Any, request_id: str) -> ApprovalRequest:
    analytics_store = _analytics_store(store)
    if analytics_store is not None:
        try:
            payload = analytics_store.get_approval_request(request_id)
            if payload is not None:
                return ApprovalRequest.from_dict(payload)
        except Exception as exc:
            logger.warning("ClickHouse 读取审批单失败，回退 MySQL request_id=%s error=%s", request_id, exc)
    return table_get_approval_request(store, request_id=request_id)


def update_approval_status(store: Any, request_id: str, status: ApprovalStatus) -> ApprovalRequest:
    request = table_update_approval_status(store, request_id=request_id, status=status)
    _touch_memory_context(
        store,
        user_id=request.user_id,
        summary_line=f"审批状态更新 request_id={request_id} status={status.value}",
        facts=[f"审批单:{request_id}", f"审批状态:{status.value}"],
    )
    return request


def list_pending_approvals(store: Any, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
    analytics_store = _analytics_store(store)
    if analytics_store is not None:
        try:
            return analytics_store.list_pending_approvals(user_id=user_id, limit=limit)
        except Exception as exc:
            logger.warning("ClickHouse 读取待审批列表失败，回退 MySQL user_id=%s error=%s", user_id, exc)
    return table_list_pending_approvals(store, user_id=user_id, limit=limit)


def list_recent_plans(store: Any, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
    analytics_store = _analytics_store(store)
    if analytics_store is not None:
        try:
            return analytics_store.list_recent_plans(user_id=user_id, limit=limit)
        except Exception as exc:
            logger.warning("ClickHouse 读取最近方案失败，回退 MySQL user_id=%s error=%s", user_id, exc)
    return table_list_recent_plans(store, user_id=user_id, limit=limit)


def save_execution_receipt(store: Any, request_id: str, receipt: ExecutionReceipt) -> None:
    approval_request = get_approval_request(store, request_id)
    user_id = approval_request.user_id or receipt.executed_by
    existing_receipt = table_get_execution_receipt(store, request_id=request_id)
    if existing_receipt is not None and existing_receipt.to_dict() == receipt.to_dict():
        log_db_write(
            logger,
            "执行结果已存在，跳过重复写入 request_id=%s user_id=%s executed_by=%s",
            request_id,
            user_id,
            receipt.executed_by,
        )
        return
    table_save_execution_receipt(store, request_id=request_id, user_id=user_id, receipt=receipt)
    log_db_write(
        logger,
        "保存执行结果 request_id=%s user_id=%s executed_by=%s action_logs=%s",
        request_id,
        user_id,
        receipt.executed_by,
        len(receipt.action_logs),
    )
    store.append_message(
        user_id=user_id,
        role="assistant",
        content=json.dumps(receipt.to_dict(), ensure_ascii=False),
        metadata={"request_id": request_id, "type": "execution_receipt"},
    )
    _touch_memory_context(
        store,
        user_id=user_id,
        summary_line=f"执行结果已保存 request_id={request_id}",
        facts=[f"执行单:{request_id}", f"动作数:{len(receipt.action_logs)}"],
    )


def get_execution_receipt(store: Any, request_id: str) -> ExecutionReceipt | None:
    analytics_store = _analytics_store(store)
    if analytics_store is not None:
        try:
            payload = analytics_store.get_execution_receipt(request_id)
            if payload is not None:
                return ExecutionReceipt.from_dict(payload)
        except Exception as exc:
            logger.warning("ClickHouse 读取执行回执失败，回退 MySQL request_id=%s error=%s", request_id, exc)
    return table_get_execution_receipt(store, request_id=request_id)


def list_recent_execution_receipts(store: Any, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
    analytics_store = _analytics_store(store)
    if analytics_store is not None:
        try:
            return analytics_store.list_recent_execution_receipts(user_id=user_id, limit=limit)
        except Exception as exc:
            logger.warning("ClickHouse 读取最近执行回执失败，回退 MySQL user_id=%s error=%s", user_id, exc)
    return table_list_recent_execution_receipts(store, user_id=user_id, limit=limit)


def get_user_context(
    store: Any,
    user_id: str,
    history_limit: int = 8,
    fact_limit: int = 12,
) -> dict[str, Any]:
    log_business(
        logger,
        "读取用户上下文 user_id=%s history_limit=%s fact_limit=%s",
        user_id,
        history_limit,
        fact_limit,
    )
    context = _ensure_memory_context(store, user_id)
    recent_messages = get_recent_messages(store, user_id, limit=history_limit)
    pending_approvals = list_pending_approvals(store, user_id)
    pending_plans = list_recent_plans(store, user_id)
    recent_receipts = list_recent_execution_receipts(store, user_id)
    summary_lines = list(context.get("summary_lines", []))[-6:]
    if not summary_lines and recent_messages:
        summary_lines = [
            _build_summary_line(message.get("role", ""), str(message.get("content", "")))
            for message in recent_messages[-6:]
        ]
        with store._write_lock, store.database.write_lock:
            context["summary_lines"] = summary_lines
    facts = list(context.get("facts", []))[-fact_limit:] if fact_limit > 0 else list(context.get("facts", []))
    if not facts and recent_messages:
        derived_facts: list[str] = []
        for message in recent_messages:
            derived_facts.extend(_metadata_facts(dict(message.get("metadata", {}))))
            derived_facts.extend(_keyword_facts(str(message.get("content", ""))))
        facts = _dedupe_keep_order(derived_facts, limit=fact_limit if fact_limit > 0 else None)
        with store._write_lock, store.database.write_lock:
            context["facts"] = facts
            context["message_count"] = max(int(context.get("message_count", 0)), len(recent_messages))
            if recent_messages:
                context["last_role"] = str(recent_messages[-1].get("role", ""))
                context["last_message"] = _compact_text(str(recent_messages[-1].get("content", "")), 240)
                context["last_updated_at"] = _now_iso()
    related_history = _collect_related_history(
        store,
        user_id=user_id,
        recent_messages=recent_messages,
        summary_lines=summary_lines,
        facts=facts,
        limit=max(4, min(8, history_limit)),
    )
    memory_profile = _build_memory_profile(
        recent_messages=recent_messages,
        summary_lines=summary_lines,
        facts=facts,
        pending_approvals=pending_approvals,
        pending_plans=pending_plans,
    )
    with store._write_lock, store.database.write_lock:
        context["memory_profile"] = memory_profile
        context["profile_notes"] = list(memory_profile.get("profile_lines", []))
    memory_snapshot = {
        "user_id": user_id,
        "message_count": context.get("message_count", 0),
        "summary_line_count": len(summary_lines),
        "fact_count": len(facts),
        "related_history_count": len(related_history),
        "last_role": context.get("last_role", ""),
        "last_message": context.get("last_message", ""),
        "last_updated_at": context.get("last_updated_at", ""),
        "pending_approvals_count": len(pending_approvals),
        "pending_plans_count": len(pending_plans),
        "recent_receipts_count": len(recent_receipts),
        "history_limit": history_limit,
        "fact_limit": fact_limit,
        "dominant_platforms": memory_profile.get("dominant_platforms", []),
        "dominant_dimensions": memory_profile.get("dominant_dimensions", []),
        "dominant_actions": memory_profile.get("dominant_actions", []),
        "dominant_intents": memory_profile.get("dominant_intents", []),
    }
    summary = "\n".join(summary_lines)
    return {
        "user_id": user_id,
        "history": recent_messages,
        "recent_messages": recent_messages,
        "summary": summary,
        "memory_summary": summary,
        "facts": facts,
        "memory_facts": facts,
        "memory_snapshot": memory_snapshot,
        "memory_profile": memory_profile,
        "related_history": related_history,
        "pending_approvals": pending_approvals,
        "pending_plans": pending_plans,
        "recent_receipts": recent_receipts,
    }


def get_user_session(store: Any, user_id: str, history_limit: int = 20) -> dict[str, Any]:
    log_business(logger, "读取用户会话 user_id=%s history_limit=%s", user_id, history_limit)
    return get_user_context(store, user_id=user_id, history_limit=history_limit)
