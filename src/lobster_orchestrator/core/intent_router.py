from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
from typing import Any

from lobster_orchestrator.ai.clients import BaseAIClient, MockAIClient
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.prompts import PromptLibrary
from lobster_orchestrator.core.settings import get_intent_catalog_path


logger = get_logger(__name__)


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return payload if isinstance(payload, dict) else {}


def _safe_list(value: Any) -> list[str]:
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    if value is None:
        return []
    text = str(value).strip()
    return [text] if text else []


def _normalize_text(value: str) -> str:
    return " ".join((value or "").split()).strip()


@dataclass(slots=True)
class IntentRoute:
    intent: str
    operation_mode: str
    platforms: list[str] = field(default_factory=list)
    required_skills: list[str] = field(default_factory=list)
    required_actions: list[str] = field(default_factory=list)
    need_sandbox: bool = True
    need_approval: bool = True
    can_execute: bool = True
    needs_clarification: bool = False
    clarification_fields: list[str] = field(default_factory=list)
    confidence: float = 0.0
    summary: str = ""
    reasoning: str = ""
    matched_keywords: list[str] = field(default_factory=list)
    skill_plan: list[dict[str, Any]] = field(default_factory=list)
    slots: dict[str, Any] = field(default_factory=dict)
    route_source: str = "baseline"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "IntentRoute":
        return cls(
            intent=str(payload.get("intent", "unknown")),
            operation_mode=str(payload.get("operation_mode", "analyze")),
            platforms=_safe_list(payload.get("platforms", [])),
            required_skills=_safe_list(payload.get("required_skills", [])),
            required_actions=_safe_list(payload.get("required_actions", [])),
            need_sandbox=bool(payload.get("need_sandbox", True)),
            need_approval=bool(payload.get("need_approval", True)),
            can_execute=bool(payload.get("can_execute", True)),
            needs_clarification=bool(payload.get("needs_clarification", False)),
            clarification_fields=_safe_list(payload.get("clarification_fields", [])),
            confidence=float(payload.get("confidence", 0.0) or 0.0),
            summary=str(payload.get("summary", "")),
            reasoning=str(payload.get("reasoning", "")),
            matched_keywords=_safe_list(payload.get("matched_keywords", [])),
            skill_plan=[dict(item) for item in payload.get("skill_plan", []) if isinstance(item, dict)],
            slots=dict(payload.get("slots", {})),
            route_source=str(payload.get("route_source", "baseline")),
        )


class IntentRouter:
    def __init__(
        self,
        *,
        ai_client: BaseAIClient | None = None,
        prompt_library: PromptLibrary | None = None,
        catalog_path: str | Path | None = None,
    ) -> None:
        self.ai_client = ai_client or MockAIClient()
        self.prompt_library = prompt_library or PromptLibrary()
        self.catalog_path = Path(catalog_path or get_intent_catalog_path()).expanduser()
        self.catalog = self._load_catalog()

    def _load_catalog(self) -> dict[str, Any]:
        payload = _load_json(self.catalog_path)
        if not payload:
            payload = self._default_catalog()
        payload.setdefault("default_route", {})
        payload.setdefault("intents", [])
        payload.setdefault("skills", {})
        return payload

    def _default_catalog(self) -> dict[str, Any]:
        return {
            "default_route": {
                "intent": "analyze_ad",
                "operation_mode": "analyze",
                "need_sandbox": True,
                "need_approval": True,
                "can_execute": False,
                "required_skills": [
                    "intent_router",
                    "permission_check",
                    "memory_recall",
                    "rulebook_lookup",
                    "formula_compute",
                    "lifecycle_stage",
                    "analysis",
                    "summary",
                    "operation_plan",
                    "approval_gate",
                ],
                "required_actions": ["read_report"],
            },
            "intents": [
                {
                    "intent": "create_ad",
                    "aliases": ["建个", "创建", "新建", "投放", "创建广告", "上线广告", "开广告"],
                    "operation_mode": "create",
                    "need_sandbox": True,
                    "need_approval": True,
                    "can_execute": True,
                    "required_skills": [
                        "campaign_parser",
                        "formula_compute",
                        "rulebook_lookup",
                        "lifecycle_stage",
                        "analysis",
                        "operation_plan",
                        "approval_gate",
                    ],
                    "required_actions": ["create_ad"],
                },
                {
                    "intent": "query_ad",
                    "aliases": ["查看", "查询", "看看", "报表", "数据", "分析"],
                    "operation_mode": "query",
                    "need_sandbox": True,
                    "need_approval": False,
                    "can_execute": False,
                    "required_skills": [
                        "memory_recall",
                        "rulebook_lookup",
                        "formula_compute",
                        "analysis",
                        "summary",
                    ],
                    "required_actions": ["read_report"],
                },
                {
                    "intent": "update_ad",
                    "aliases": ["修改", "调整", "优化", "改成", "变更"],
                    "operation_mode": "update",
                    "need_sandbox": True,
                    "need_approval": True,
                    "can_execute": True,
                    "required_skills": [
                        "rulebook_lookup",
                        "formula_compute",
                        "analysis",
                        "operation_plan",
                        "approval_gate",
                    ],
                    "required_actions": ["update_ad"],
                },
                {
                    "intent": "adjust_budget",
                    "aliases": ["预算", "调价", "降本", "控费", "放量"],
                    "operation_mode": "adjust_budget",
                    "need_sandbox": True,
                    "need_approval": True,
                    "can_execute": True,
                    "required_skills": [
                        "formula_compute",
                        "rulebook_lookup",
                        "analysis",
                        "operation_plan",
                        "approval_gate",
                    ],
                    "required_actions": ["adjust_budget"],
                },
                {
                    "intent": "pause_ad",
                    "aliases": ["暂停", "停掉", "下线"],
                    "operation_mode": "pause",
                    "need_sandbox": True,
                    "need_approval": True,
                    "can_execute": True,
                    "required_skills": [
                        "rulebook_lookup",
                        "analysis",
                        "operation_plan",
                        "approval_gate",
                    ],
                    "required_actions": ["pause_ad"],
                },
                {
                    "intent": "resume_ad",
                    "aliases": ["恢复", "重启", "启用"],
                    "operation_mode": "resume",
                    "need_sandbox": True,
                    "need_approval": True,
                    "can_execute": True,
                    "required_skills": [
                        "rulebook_lookup",
                        "analysis",
                        "operation_plan",
                        "approval_gate",
                    ],
                    "required_actions": ["resume_ad"],
                },
            ],
            "skills": {
                "intent_router": {"description": "统一理解用户意图并输出结构化路由"},
                "permission_check": {"description": "读取用户平台和动作权限"},
                "memory_recall": {"description": "召回最近历史、摘要和相关片段"},
                "rulebook_lookup": {"description": "读取平台单维和交叉规则"},
                "formula_compute": {"description": "计算 CTR/CPC/CVR/CPA/ROI 等公式"},
                "lifecycle_stage": {"description": "判断广告生命周期阶段"},
                "analysis": {"description": "维度分析 skill"},
                "summary": {"description": "汇总 skill"},
                "operation_plan": {"description": "动作规划 skill"},
                "approval_gate": {"description": "审批门禁 skill"},
                "campaign_parser": {"description": "解析预算、城市、时间窗等投放参数"},
            },
        }

    def _intent_catalog(self) -> list[dict[str, Any]]:
        return [item for item in self.catalog.get("intents", []) if isinstance(item, dict)]

    def _default_route(self) -> dict[str, Any]:
        payload = dict(self.catalog.get("default_route", {}))
        payload.setdefault("intent", "analyze_ad")
        payload.setdefault("operation_mode", "analyze")
        payload.setdefault("need_sandbox", True)
        payload.setdefault("need_approval", True)
        payload.setdefault("can_execute", False)
        payload.setdefault("needs_clarification", False)
        payload.setdefault("clarification_fields", [])
        payload.setdefault("required_skills", [])
        payload.setdefault("required_actions", [])
        payload.setdefault("platforms", [])
        return payload

    def _match_intent_by_keywords(self, text: str) -> dict[str, Any]:
        normalized = _normalize_text(text)
        lowered = normalized.lower()
        best: dict[str, Any] | None = None
        best_score = -1
        for item in self._intent_catalog():
            aliases = _safe_list(item.get("aliases", []))
            score = 0
            matched: list[str] = []
            for alias in aliases:
                alias_norm = _normalize_text(alias)
                if not alias_norm:
                    continue
                if alias_norm.isascii():
                    if alias_norm.lower() in lowered:
                        score += 1
                        matched.append(alias_norm)
                elif alias_norm in normalized:
                    score += 2
                    matched.append(alias_norm)
            if score > best_score:
                best_score = score
                best = dict(item)
                best["matched_keywords"] = matched
        return best or {}

    def _infer_platforms(self, command: Any, matched_intent: dict[str, Any]) -> list[str]:
        requested = [str(item).strip() for item in getattr(command, "channels", []) if str(item).strip()]
        if requested:
            return requested
        text = _normalize_text(getattr(command, "text", ""))
        platforms: list[str] = []
        platform_aliases = {
            "douyin": ["抖音", "douyin"],
            "kuaishou": ["快手", "kuaishou"],
            "wechat_video": ["视频号", "微信视频号", "wechat_video"],
        }
        for platform, aliases in platform_aliases.items():
            for alias in aliases:
                if alias.isascii():
                    if alias.lower() in text.lower():
                        platforms.append(platform)
                        break
                elif alias in text:
                    platforms.append(platform)
                    break
        if platforms:
            return list(dict.fromkeys(platforms))
        allowed = [str(item).strip() for item in getattr(command, "allowed_platforms", []) if str(item).strip()]
        if allowed:
            return allowed
        return _safe_list(matched_intent.get("platforms", []))

    def _build_baseline(self, command: Any, memory_context: dict[str, Any], campaign_context: dict[str, Any]) -> IntentRoute:
        matched = self._match_intent_by_keywords(getattr(command, "text", ""))
        default_route = self._default_route()
        if matched:
            intent = str(matched.get("intent", default_route["intent"]))
            operation_mode = str(matched.get("operation_mode", default_route["operation_mode"]))
            need_sandbox = bool(matched.get("need_sandbox", True))
            need_approval = bool(matched.get("need_approval", True))
            can_execute = bool(matched.get("can_execute", True))
            required_skills = _safe_list(matched.get("required_skills", [])) or _safe_list(default_route.get("required_skills", []))
            required_actions = _safe_list(matched.get("required_actions", [])) or _safe_list(default_route.get("required_actions", []))
            summary = str(matched.get("summary", "")).strip() or f"{intent} 意图已识别，准备路由到对应 skill"
        else:
            intent = str(default_route.get("intent", "analyze_ad"))
            operation_mode = str(default_route.get("operation_mode", "analyze"))
            need_sandbox = bool(default_route.get("need_sandbox", True))
            need_approval = bool(default_route.get("need_approval", True))
            can_execute = bool(default_route.get("can_execute", False))
            required_skills = _safe_list(default_route.get("required_skills", []))
            required_actions = _safe_list(default_route.get("required_actions", []))
            summary = "未命中显式意图，按分析/查询默认路由处理"

        needs_clarification = False
        clarification_fields: list[str] = []
        if intent in {"create_ad", "update_ad", "adjust_budget"} and not _normalize_text(getattr(command, "text", "")):
            needs_clarification = True
            clarification_fields = ["text"]

        allowed_platforms = _safe_list(getattr(command, "allowed_platforms", []))
        platforms = self._infer_platforms(command, matched)
        if not platforms and allowed_platforms:
            platforms = allowed_platforms
        if not platforms:
            campaign_spec = campaign_context.get("spec", {})
            if isinstance(campaign_spec, dict) and campaign_spec.get("platform"):
                platforms = [str(campaign_spec["platform"])]
        if not platforms and allowed_platforms:
            platforms = allowed_platforms

        if intent in {"create_ad", "update_ad", "adjust_budget"}:
            campaign_spec = campaign_context.get("spec", {})
            if isinstance(campaign_spec, dict):
                if not _normalize_text(str(campaign_spec.get("city", ""))):
                    needs_clarification = True
                    if "city" not in clarification_fields:
                        clarification_fields.append("city")

        skill_plan = [
            {"skill": skill, "priority": idx + 1, "reason": self.catalog.get("skills", {}).get(skill, {}).get("description", "")}
            for idx, skill in enumerate(required_skills)
        ]
        route = IntentRoute(
            intent=intent,
            operation_mode=operation_mode,
            platforms=platforms,
            required_skills=required_skills,
            required_actions=required_actions,
            need_sandbox=need_sandbox,
            need_approval=need_approval,
            can_execute=can_execute,
            needs_clarification=needs_clarification,
            clarification_fields=clarification_fields,
            confidence=0.45 if matched else 0.2,
            summary=summary,
            reasoning="baseline route by keyword and catalog",
            matched_keywords=_safe_list(matched.get("matched_keywords", [])),
            skill_plan=skill_plan,
            slots={
                "command_text": getattr(command, "text", ""),
                "user_id": getattr(command, "user_id", ""),
                "requested_by": getattr(command, "requested_by", ""),
                "memory_summary": memory_context.get("summary", ""),
                "memory_profile": memory_context.get("memory_profile", {}),
                "campaign_context": campaign_context,
            },
            route_source="baseline",
        )
        return route

    def route(
        self,
        command: Any,
        *,
        memory_context: dict[str, Any] | None = None,
        campaign_context: dict[str, Any] | None = None,
        rulebook_context: dict[str, Any] | None = None,
    ) -> IntentRoute:
        memory_context = memory_context or {}
        campaign_context = campaign_context or {}
        rulebook_context = rulebook_context or {}
        baseline = self._build_baseline(command, memory_context, campaign_context)
        prompt = self._load_prompt()
        payload = {
            "user_id": getattr(command, "user_id", ""),
            "requested_by": getattr(command, "requested_by", ""),
            "text": getattr(command, "text", ""),
            "channels": list(getattr(command, "channels", [])),
            "allowed_platforms": list(getattr(command, "allowed_platforms", [])),
            "allowed_actions": list(getattr(command, "allowed_actions", [])),
            "can_execute": getattr(command, "can_execute", True),
            "require_approval": getattr(command, "require_approval", True),
            "memory_context": memory_context,
            "campaign_context": campaign_context,
            "rulebook_context": rulebook_context,
            "intent_catalog": self.catalog,
            "baseline": baseline.to_dict(),
        }
        try:
            result = self.ai_client.route_intent(
                lobster_name="intent_router_lobster",
                prompt_id="core/intent_router",
                prompt=prompt,
                payload=payload,
                baseline=baseline,
            )
            routed = self._merge_route(baseline, result)
            routed.route_source = str(result.get("route_source", "ai") or "ai")
            logger.info(
                "意图路由完成 intent=%s mode=%s platforms=%s skills=%s confidence=%.3f source=%s",
                routed.intent,
                routed.operation_mode,
                routed.platforms,
                routed.required_skills,
                routed.confidence,
                routed.route_source,
            )
            return routed
        except Exception as exc:
            logger.warning("意图路由回退 baseline user_id=%s error=%s", getattr(command, "user_id", ""), exc)
            return baseline

    def _merge_route(self, baseline: IntentRoute, payload: dict[str, Any]) -> IntentRoute:
        if not isinstance(payload, dict):
            return baseline
        merged = IntentRoute.from_dict({**baseline.to_dict(), **payload})
        if not merged.platforms:
            merged.platforms = list(baseline.platforms)
        if not merged.required_skills:
            merged.required_skills = list(baseline.required_skills)
        if not merged.required_actions:
            merged.required_actions = list(baseline.required_actions)
        if not merged.skill_plan:
            merged.skill_plan = list(baseline.skill_plan)
        if not merged.intent:
            merged.intent = baseline.intent
        if not merged.operation_mode:
            merged.operation_mode = baseline.operation_mode
        merged.need_sandbox = bool(merged.need_sandbox if merged.need_sandbox is not None else baseline.need_sandbox)
        merged.need_approval = bool(merged.need_approval if merged.need_approval is not None else baseline.need_approval)
        merged.can_execute = bool(merged.can_execute if merged.can_execute is not None else baseline.can_execute)
        merged.needs_clarification = bool(
            merged.needs_clarification if merged.needs_clarification is not None else baseline.needs_clarification
        )
        if not merged.clarification_fields:
            merged.clarification_fields = list(baseline.clarification_fields)
        if not merged.summary:
            merged.summary = baseline.summary
        if not merged.reasoning:
            merged.reasoning = baseline.reasoning
        if not merged.matched_keywords:
            merged.matched_keywords = list(baseline.matched_keywords)
        if not merged.slots:
            merged.slots = dict(baseline.slots)
        if not merged.confidence:
            merged.confidence = baseline.confidence
        return merged

    def _load_prompt(self) -> str:
        try:
            return self.prompt_library.load("core/intent_router")
        except FileNotFoundError:
            return (
                "你是一个投放系统的总入口意图路由器。"
                "请把用户自然语言转成严格 JSON，优先识别 intent、platforms、required_skills、required_actions、"
                "need_sandbox、need_approval、can_execute、operation_mode、slots。"
                "输出必须稳定、可拓展，新增技能要保留到 required_skills。"
            )
