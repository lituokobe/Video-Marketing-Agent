from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any
from uuid import uuid4


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    EXECUTED = "executed"


@dataclass(slots=True)
class UserCommand:
    text: str
    requested_by: str
    user_id: str = ""
    sandbox_mode: bool = False
    sandbox_parent_user_id: str = ""
    source_platform: str = ""
    source_user_id: str = ""
    channels: list[str] = field(default_factory=list)
    allowed_platforms: list[str] = field(default_factory=list)
    allowed_actions: list[str] = field(default_factory=list)
    denied_channels: list[str] = field(default_factory=list)
    can_execute: bool = True
    require_approval: bool = True
    history: list[dict[str, Any]] = field(default_factory=list)
    memory_summary: str = ""
    memory_facts: list[str] = field(default_factory=list)
    memory_snapshot: dict[str, Any] = field(default_factory=dict)
    memory_profile: dict[str, Any] = field(default_factory=dict)
    related_history: list[dict[str, Any]] = field(default_factory=list)
    campaign_context: dict[str, Any] = field(default_factory=dict)
    primary_intent: str = ""
    operation_mode: str = ""
    intent_confidence: float = 0.0
    intent_reasoning: str = ""
    intent_context: dict[str, Any] = field(default_factory=dict)
    required_skills: list[str] = field(default_factory=list)

    def with_history(self, history: list[dict[str, Any]]) -> "UserCommand":
        return UserCommand(
            text=self.text,
            user_id=self.user_id,
            requested_by=self.requested_by,
            sandbox_mode=self.sandbox_mode,
            sandbox_parent_user_id=self.sandbox_parent_user_id,
            source_platform=self.source_platform,
            source_user_id=self.source_user_id,
            channels=list(self.channels),
            allowed_platforms=list(self.allowed_platforms),
            allowed_actions=list(self.allowed_actions),
            denied_channels=list(self.denied_channels),
            can_execute=self.can_execute,
            require_approval=self.require_approval,
            history=history,
            memory_summary=self.memory_summary,
            memory_facts=list(self.memory_facts),
            memory_snapshot=dict(self.memory_snapshot),
            memory_profile=dict(self.memory_profile),
            related_history=[dict(item) for item in self.related_history],
            campaign_context=dict(self.campaign_context),
            primary_intent=self.primary_intent,
            operation_mode=self.operation_mode,
            intent_confidence=self.intent_confidence,
            intent_reasoning=self.intent_reasoning,
            intent_context=dict(self.intent_context),
            required_skills=list(self.required_skills),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "UserCommand":
        return cls(
            text=payload.get("text", ""),
            requested_by=payload.get("requested_by", ""),
            user_id=payload.get("user_id", ""),
            sandbox_mode=bool(payload.get("sandbox_mode", False)),
            sandbox_parent_user_id=payload.get("sandbox_parent_user_id", ""),
            source_platform=payload.get("source_platform", ""),
            source_user_id=payload.get("source_user_id", ""),
            channels=list(payload.get("channels", [])),
            allowed_platforms=list(payload.get("allowed_platforms", [])),
            allowed_actions=list(payload.get("allowed_actions", [])),
            denied_channels=list(payload.get("denied_channels", [])),
            can_execute=bool(payload.get("can_execute", True)),
            require_approval=bool(payload.get("require_approval", True)),
            history=[dict(item) for item in payload.get("history", [])],
            memory_summary=payload.get("memory_summary", ""),
            memory_facts=list(payload.get("memory_facts", [])),
            memory_snapshot=dict(payload.get("memory_snapshot", {})),
            memory_profile=dict(payload.get("memory_profile", {})),
            related_history=[dict(item) for item in payload.get("related_history", [])],
            campaign_context=dict(payload.get("campaign_context", {})),
            primary_intent=payload.get("primary_intent", ""),
            operation_mode=payload.get("operation_mode", ""),
            intent_confidence=float(payload.get("intent_confidence", 0.0) or 0.0),
            intent_reasoning=payload.get("intent_reasoning", ""),
            intent_context=dict(payload.get("intent_context", {})),
            required_skills=list(payload.get("required_skills", [])),
        )

    def with_context(
        self,
        history: list[dict[str, Any]],
        memory_summary: str = "",
        memory_facts: list[str] | None = None,
        memory_snapshot: dict[str, Any] | None = None,
        memory_profile: dict[str, Any] | None = None,
        related_history: list[dict[str, Any]] | None = None,
        campaign_context: dict[str, Any] | None = None,
    ) -> "UserCommand":
        return UserCommand(
            text=self.text,
            user_id=self.user_id,
            requested_by=self.requested_by,
            sandbox_mode=self.sandbox_mode,
            sandbox_parent_user_id=self.sandbox_parent_user_id,
            source_platform=self.source_platform,
            source_user_id=self.source_user_id,
            channels=list(self.channels),
            allowed_platforms=list(self.allowed_platforms),
            allowed_actions=list(self.allowed_actions),
            denied_channels=list(self.denied_channels),
            can_execute=self.can_execute,
            require_approval=self.require_approval,
            history=history,
            memory_summary=memory_summary or self.memory_summary,
            memory_facts=list(memory_facts or self.memory_facts),
            memory_snapshot=dict(memory_snapshot or self.memory_snapshot),
            memory_profile=dict(memory_profile or self.memory_profile),
            related_history=[dict(item) for item in (related_history or self.related_history)],
            campaign_context=dict(campaign_context or self.campaign_context),
            primary_intent=self.primary_intent,
            operation_mode=self.operation_mode,
            intent_confidence=self.intent_confidence,
            intent_reasoning=self.intent_reasoning,
            intent_context=dict(self.intent_context),
            required_skills=list(self.required_skills),
        )


@dataclass(slots=True)
class ProposedAction:
    channel: str
    source_lobster: str
    action_type: str
    title: str
    payload: dict[str, Any]
    risk: str = "medium"
    why: str = ""
    action_id: str = field(default_factory=lambda: f"action_{uuid4().hex[:10]}")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ProposedAction":
        return cls(
            channel=payload["channel"],
            source_lobster=payload["source_lobster"],
            action_type=payload["action_type"],
            title=payload["title"],
            payload=dict(payload.get("payload", {})),
            risk=payload.get("risk", "medium"),
            why=payload.get("why", ""),
            action_id=payload.get("action_id", f"action_{uuid4().hex[:10]}"),
        )


@dataclass(slots=True)
class AnalysisInsight:
    channel: str
    lobster_name: str
    dimension: str
    summary: str
    evidence: dict[str, Any]
    reasoning: str = ""
    prompt_id: str = ""
    llm_provider: str = ""
    llm_model: str = ""
    recommended_actions: list[ProposedAction] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["recommended_actions"] = [action.to_dict() for action in self.recommended_actions]
        return data

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AnalysisInsight":
        return cls(
            channel=payload["channel"],
            lobster_name=payload["lobster_name"],
            dimension=payload["dimension"],
            summary=payload.get("summary", ""),
            evidence=dict(payload.get("evidence", {})),
            reasoning=payload.get("reasoning", ""),
            prompt_id=payload.get("prompt_id", ""),
            llm_provider=payload.get("llm_provider", ""),
            llm_model=payload.get("llm_model", ""),
            recommended_actions=[
                ProposedAction.from_dict(item) for item in payload.get("recommended_actions", [])
            ],
        )


@dataclass(slots=True)
class ChannelPlan:
    channel: str
    chief_lobster: str
    metrics_snapshot: dict[str, Any]
    insights: list[AnalysisInsight]
    summary: str
    actions: list[ProposedAction]
    rollup_summary: dict[str, Any] = field(default_factory=dict)
    campaign_context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "channel": self.channel,
            "chief_lobster": self.chief_lobster,
            "metrics_snapshot": self.metrics_snapshot,
            "insights": [item.to_dict() for item in self.insights],
            "summary": self.summary,
            "actions": [action.to_dict() for action in self.actions],
            "rollup_summary": dict(self.rollup_summary),
            "campaign_context": dict(self.campaign_context),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ChannelPlan":
        return cls(
            channel=payload["channel"],
            chief_lobster=payload["chief_lobster"],
            metrics_snapshot=dict(payload.get("metrics_snapshot", {})),
            insights=[AnalysisInsight.from_dict(item) for item in payload.get("insights", [])],
            summary=payload.get("summary", ""),
            actions=[ProposedAction.from_dict(item) for item in payload.get("actions", [])],
            rollup_summary=dict(payload.get("rollup_summary", {})),
            campaign_context=dict(payload.get("campaign_context", {})),
        )


@dataclass(slots=True)
class ExecutionPlan:
    requested_by: str
    user_id: str
    channel_plans: list[ChannelPlan]
    plan_id: str = field(default_factory=lambda: f"plan_{uuid4().hex[:10]}")
    campaign_rollup_summary: dict[str, Any] = field(default_factory=dict)
    campaign_context: dict[str, Any] = field(default_factory=dict)

    @property
    def actions(self) -> list[ProposedAction]:
        items: list[ProposedAction] = []
        for plan in self.channel_plans:
            items.extend(plan.actions)
        return items

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "user_id": self.user_id,
            "requested_by": self.requested_by,
            "channel_plans": [plan.to_dict() for plan in self.channel_plans],
            "actions": [action.to_dict() for action in self.actions],
            "campaign_rollup_summary": dict(self.campaign_rollup_summary),
            "campaign_context": dict(self.campaign_context),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ExecutionPlan":
        return cls(
            user_id=payload.get("user_id", ""),
            requested_by=payload.get("requested_by", ""),
            channel_plans=[ChannelPlan.from_dict(item) for item in payload.get("channel_plans", [])],
            plan_id=payload.get("plan_id", f"plan_{uuid4().hex[:10]}"),
            campaign_rollup_summary=dict(payload.get("campaign_rollup_summary", {})),
            campaign_context=dict(payload.get("campaign_context", {})),
        )


@dataclass(slots=True)
class ApprovalRequest:
    plan_id: str
    user_id: str
    requested_by: str
    summary: str
    actions: list[ProposedAction]
    status: ApprovalStatus = ApprovalStatus.PENDING
    request_id: str = field(default_factory=lambda: f"approval_{uuid4().hex[:10]}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "plan_id": self.plan_id,
            "user_id": self.user_id,
            "requested_by": self.requested_by,
            "summary": self.summary,
            "status": self.status.value,
            "actions": [action.to_dict() for action in self.actions],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ApprovalRequest":
        return cls(
            plan_id=payload["plan_id"],
            user_id=payload.get("user_id", ""),
            requested_by=payload.get("requested_by", ""),
            summary=payload.get("summary", ""),
            actions=[ProposedAction.from_dict(item) for item in payload.get("actions", [])],
            status=ApprovalStatus(payload.get("status", ApprovalStatus.PENDING.value)),
            request_id=payload.get("request_id", f"approval_{uuid4().hex[:10]}"),
        )


@dataclass(slots=True)
class ExecutionReceipt:
    request_id: str
    executed_by: str
    action_logs: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ExecutionReceipt":
        return cls(
            request_id=payload["request_id"],
            executed_by=payload.get("executed_by", ""),
            action_logs=list(payload.get("action_logs", [])),
        )


@dataclass(slots=True)
class UserAccessPolicy:
    user_id: str
    platform_scopes: list[str] = field(default_factory=list)
    action_scopes: list[str] = field(default_factory=list)
    can_execute: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "UserAccessPolicy":
        return cls(
            user_id=payload.get("user_id", ""),
            platform_scopes=list(payload.get("platform_scopes", [])),
            action_scopes=list(payload.get("action_scopes", [])),
            can_execute=bool(payload.get("can_execute", True)),
            metadata=dict(payload.get("metadata", {})),
            updated_at=payload.get("updated_at", ""),
        )


@dataclass(slots=True)
class OrchestrationResult:
    plan: ExecutionPlan
    approval_request: ApprovalRequest | None = None
    execution_receipt: ExecutionReceipt | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan": self.plan.to_dict(),
            "approval_request": None if self.approval_request is None else self.approval_request.to_dict(),
            "execution_receipt": None
            if self.execution_receipt is None
            else self.execution_receipt.to_dict(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "OrchestrationResult":
        return cls(
            plan=ExecutionPlan.from_dict(payload.get("plan", {})),
            approval_request=None
            if payload.get("approval_request") is None
            else ApprovalRequest.from_dict(payload.get("approval_request", {})),
            execution_receipt=None
            if payload.get("execution_receipt") is None
            else ExecutionReceipt.from_dict(payload.get("execution_receipt", {})),
        )
