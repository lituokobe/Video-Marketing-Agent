from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from lobster_orchestrator.ai.clients import BaseAIClient
from lobster_orchestrator.core.agents import BaseLobsterAgent
from lobster_orchestrator.core.campaigns import build_campaign_context
from lobster_orchestrator.core.identity import action_scope_matches
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.models import AnalysisInsight, ChannelPlan, ProposedAction, UserCommand
from lobster_orchestrator.core.prompts import PromptLibrary
from lobster_orchestrator.core.rules import (
    build_baseline_insight,
    build_baseline_summary,
    build_cross_dimension_analysis,
    build_rulebook_context,
    dedupe_actions,
    rank_actions_by_cross_dimension_focus,
)
from lobster_orchestrator.platforms.base import BasePlatformClient


logger = get_logger(__name__)


def _action_from_dict(channel: str, source_lobster: str, data: dict[str, Any]) -> ProposedAction:
    return ProposedAction(
        channel=channel,
        source_lobster=source_lobster,
        action_type=data["action_type"],
        title=data["title"],
        payload=data.get("payload", {}),
        risk=data.get("risk", "medium"),
        why=data.get("why", ""),
    )


def _memory_payload(command: UserCommand) -> dict[str, Any]:
    return {
        "memory_summary": command.memory_summary,
        "memory_facts": list(command.memory_facts),
        "memory_snapshot": dict(command.memory_snapshot),
        "conversation_history": list(command.history),
        "memory_profile": dict(command.memory_profile),
        "related_history": [dict(item) for item in command.related_history],
        "primary_intent": command.primary_intent,
        "operation_mode": command.operation_mode,
        "intent_confidence": command.intent_confidence,
        "intent_reasoning": command.intent_reasoning,
        "intent_context": dict(command.intent_context),
        "required_skills": list(command.required_skills),
    }


@dataclass(slots=True)
class ChannelLobsterStack:
    channel: str
    chief: "ChannelChiefLobster"
    analysts: list["MetricAnalystLobster"]
    rollup_analysts: list["CampaignRollupAnalystLobster"]
    summary_lobster: "SummaryLobster"
    operation_lobster: "OperationLobster"

    def build_plan(self, command: UserCommand) -> ChannelPlan:
        logger.info("构建渠道方案 channel=%s user_id=%s", self.channel, command.user_id)
        return self.chief.build_plan(
            command=command,
            analysts=self.analysts,
            rollup_analysts=self.rollup_analysts,
            summary_lobster=self.summary_lobster,
            operation_lobster=self.operation_lobster,
        )

    def execute_actions(self, actions: list[ProposedAction], approved_by: str) -> list[dict]:
        return self.operation_lobster.execute(actions=actions, approved_by=approved_by)


class ChannelChiefLobster(BaseLobsterAgent):
    def __init__(self, name: str, channel: str, platform_client: BasePlatformClient) -> None:
        super().__init__(name=name, role="channel-chief")
        self.channel = channel
        self.platform_client = platform_client

    def build_plan(
        self,
        command: UserCommand,
        analysts: list["MetricAnalystLobster"],
        rollup_analysts: list["CampaignRollupAnalystLobster"],
        summary_lobster: "SummaryLobster",
        operation_lobster: "OperationLobster",
    ) -> ChannelPlan:
        logger.info(
            "渠道总龙虾开始编排 channel=%s user_id=%s requested_by=%s",
            self.channel,
            command.user_id,
            command.requested_by,
        )
        metrics = self.platform_client.fetch_metrics(command_text=command.text)
        combined_lobsters = list(analysts) + list(rollup_analysts)
        if len(combined_lobsters) <= 1:
            insights = [lobster.analyze(metrics=metrics, command=command) for lobster in combined_lobsters]
        else:
            logger.info(
                "渠道总龙虾并发分析 channel=%s user_id=%s analyst_count=%s rollup_count=%s",
                self.channel,
                command.user_id,
                len(analysts),
                len(rollup_analysts),
            )
            with ThreadPoolExecutor(max_workers=min(len(combined_lobsters), 4), thread_name_prefix=f"{self.channel}-analyst") as executor:
                futures = [executor.submit(lobster.analyze, metrics=metrics, command=command) for lobster in combined_lobsters]
                insights = [future.result() for future in futures]
        rollup_scopes = {lobster.scope for lobster in rollup_analysts if getattr(lobster, "scope", "")}
        rollup_insights = [insight for insight in insights if insight.dimension in rollup_scopes]
        summary = summary_lobster.summarize(insights=insights, metrics=metrics, command=command)
        actions = operation_lobster.prepare_actions(
            insights=insights,
            metrics=metrics,
            summary=summary,
            command=command,
        )
        campaign_context = dict(command.campaign_context)
        if not campaign_context:
            campaign_context = build_campaign_context(
                command_text=command.text,
                metrics=metrics,
                platform=self.channel,
            )
        return ChannelPlan(
            channel=self.channel,
            chief_lobster=self.name,
            metrics_snapshot=metrics,
            insights=insights,
            summary=summary,
            actions=actions,
            rollup_summary={
                "scopes": sorted(rollup_scopes),
                "summary": "；".join(item.summary for item in rollup_insights if item.summary),
                "insights": [item.to_dict() for item in rollup_insights],
            },
            campaign_context=campaign_context,
        )


class MetricAnalystLobster(BaseLobsterAgent):
    def __init__(
        self,
        name: str,
        channel: str,
        dimension: str,
        prompt_id: str,
        ai_client: BaseAIClient,
        prompt_library: PromptLibrary,
    ) -> None:
        super().__init__(name=name, role="analyst")
        self.channel = channel
        self.dimension = dimension
        self.prompt_id = prompt_id
        self.ai_client = ai_client
        self.prompt_library = prompt_library

    def analyze(self, metrics: dict, command: UserCommand) -> AnalysisInsight:
        logger.debug(
            "维度分析龙虾开始分析 channel=%s dimension=%s user_id=%s history=%s",
            self.channel,
            self.dimension,
            command.user_id,
            len(command.history),
        )
        campaign_context = dict(command.campaign_context)
        if not campaign_context:
            campaign_context = build_campaign_context(
                command_text=command.text,
                metrics=metrics,
                platform=self.channel,
            )
        baseline = build_baseline_insight(
            channel=self.channel,
            lobster_name=self.name,
            dimension=self.dimension,
            metrics=metrics,
            command_text=command.text,
            campaign_context=campaign_context,
        )
        prompt = self.prompt_library.load(self.prompt_id)
        rulebook_context = build_rulebook_context(
            channel=self.channel,
            dimension=self.dimension,
            metrics=metrics,
            insights=[],
            command_text=command.text,
            campaign_context=campaign_context,
        )
        payload = {
            "channel": self.channel,
            "dimension": self.dimension,
            "user_id": command.user_id,
            "requested_by": command.requested_by,
            "command_text": command.text,
            "metrics": metrics,
            "rulebook_context": rulebook_context,
            "campaign_context": campaign_context,
            "hard_requirements": campaign_context.get("hard_requirements", {}),
            "platform_rules_context": campaign_context.get("platform_rules_context", {}),
            "historical_context": campaign_context.get("historical_context", {}),
            "analysis_layers": campaign_context.get("analysis_layers", []),
            **_memory_payload(command),
        }
        try:
            llm_result = self.ai_client.analyze_lobster(
                lobster_name=self.name,
                prompt_id=self.prompt_id,
                prompt=prompt,
                payload=payload,
                baseline=baseline,
            )
            actions = llm_result.get("recommended_actions", [])
            baseline.recommended_actions = [
                _action_from_dict(self.channel, self.name, item) for item in actions
            ] or baseline.recommended_actions
            baseline.summary = llm_result.get("summary", baseline.summary)
            baseline.reasoning = llm_result.get("reasoning", "")
            baseline.prompt_id = self.prompt_id
            baseline.llm_provider = self.ai_client.provider
            baseline.llm_model = self.ai_client.model
        except Exception as exc:
            logger.warning(
                "维度分析龙虾回退基础结果 channel=%s dimension=%s prompt_id=%s error=%s",
                self.channel,
                self.dimension,
                self.prompt_id,
                exc,
            )
        logger.info(
            "维度分析龙虾完成 channel=%s dimension=%s prompt_id=%s provider=%s model=%s",
            self.channel,
            self.dimension,
            self.prompt_id,
            baseline.llm_provider,
            baseline.llm_model,
        )
        return baseline


class CampaignRollupAnalystLobster(BaseLobsterAgent):
    def __init__(
        self,
        name: str,
        channel: str,
        scope: str,
        prompt_id: str,
        ai_client: BaseAIClient,
        prompt_library: PromptLibrary,
    ) -> None:
        super().__init__(name=name, role="campaign-rollup")
        self.channel = channel
        self.scope = scope
        self.prompt_id = prompt_id
        self.ai_client = ai_client
        self.prompt_library = prompt_library

    def analyze(self, metrics: dict, command: UserCommand) -> AnalysisInsight:
        campaign_context = dict(command.campaign_context)
        historical_context = dict(campaign_context.get("historical_context", {}))
        platform_rules_context = dict(campaign_context.get("platform_rules_context", {}))
        hard_requirements = dict(campaign_context.get("hard_requirements", {}))
        analysis_layers = list(campaign_context.get("analysis_layers", []))
        dimension = self.scope
        logger.debug(
            "广告汇总龙虾开始分析 channel=%s scope=%s user_id=%s history=%s",
            self.channel,
            self.scope,
            command.user_id,
            len(command.history),
        )
        baseline = build_baseline_insight(
            channel=self.channel,
            lobster_name=self.name,
            dimension=dimension,
            metrics=metrics,
            command_text=command.text,
            campaign_context=campaign_context,
        )
        prompt = self.prompt_library.load(self.prompt_id)
        rulebook_context = build_rulebook_context(
            channel=self.channel,
            dimension=dimension,
            metrics=metrics,
            insights=[],
            command_text=command.text,
            campaign_context=campaign_context,
        )
        payload = {
            "channel": self.channel,
            "scope": self.scope,
            "dimension": dimension,
            "user_id": command.user_id,
            "requested_by": command.requested_by,
            "command_text": command.text,
            "metrics": metrics,
            "campaign_context": campaign_context,
            "hard_requirements": hard_requirements,
            "platform_rules_context": platform_rules_context,
            "historical_context": historical_context,
            "analysis_layers": analysis_layers,
            "rulebook_context": rulebook_context,
            "rollup_context": historical_context.get(self.scope, historical_context),
            **_memory_payload(command),
        }
        try:
            llm_result = self.ai_client.analyze_lobster(
                lobster_name=self.name,
                prompt_id=self.prompt_id,
                prompt=prompt,
                payload=payload,
                baseline=baseline,
            )
            actions = llm_result.get("recommended_actions", [])
            baseline.recommended_actions = [
                _action_from_dict(self.channel, self.name, item) for item in actions
            ] or baseline.recommended_actions
            baseline.summary = llm_result.get("summary", baseline.summary)
            baseline.reasoning = llm_result.get("reasoning", "")
            baseline.prompt_id = self.prompt_id
            baseline.llm_provider = self.ai_client.provider
            baseline.llm_model = self.ai_client.model
            baseline.evidence.update(
                {
                    "rollup_scope": self.scope,
                    "campaign_context": campaign_context,
                    "historical_context": historical_context,
                    "platform_rules_context": platform_rules_context,
                    "analysis_layers": analysis_layers,
                }
            )
        except Exception as exc:
            logger.warning(
                "广告汇总龙虾回退基础结果 channel=%s scope=%s prompt_id=%s error=%s",
                self.channel,
                self.scope,
                self.prompt_id,
                exc,
            )
        logger.info(
            "广告汇总龙虾完成 channel=%s scope=%s prompt_id=%s provider=%s model=%s",
            self.channel,
            self.scope,
            self.prompt_id,
            baseline.llm_provider,
            baseline.llm_model,
        )
        return baseline


class SummaryLobster(BaseLobsterAgent):
    def __init__(
        self,
        name: str,
        channel: str,
        prompt_id: str,
        ai_client: BaseAIClient,
        prompt_library: PromptLibrary,
    ) -> None:
        super().__init__(name=name, role="summary")
        self.channel = channel
        self.prompt_id = prompt_id
        self.ai_client = ai_client
        self.prompt_library = prompt_library

    def summarize(self, insights: list[AnalysisInsight], metrics: dict, command: UserCommand) -> str:
        logger.info(
            "汇总龙虾开始总结 channel=%s user_id=%s insights=%s",
            self.channel,
            command.user_id,
            len(insights),
        )
        campaign_context = dict(command.campaign_context)
        if not campaign_context:
            campaign_context = build_campaign_context(
                command_text=command.text,
                metrics=metrics,
                platform=self.channel,
            )
        cross_dimension_analysis = build_cross_dimension_analysis(
            self.channel,
            insights,
            metrics,
            campaign_context=campaign_context,
        )
        rulebook_context = build_rulebook_context(
            channel=self.channel,
            dimension="summary",
            metrics=metrics,
            insights=insights,
            command_text=command.text,
            campaign_context=campaign_context,
        )
        baseline_summary = build_baseline_summary(
            self.channel,
            insights,
            metrics,
            cross_dimension_analysis=cross_dimension_analysis,
        )
        prompt = self.prompt_library.load(self.prompt_id)
        try:
            result = self.ai_client.summarize_channel(
                lobster_name=self.name,
                prompt_id=self.prompt_id,
                prompt=prompt,
                payload={
                    "channel": self.channel,
                    "user_id": command.user_id,
                    "metrics": metrics,
                    "insights": [item.to_dict() for item in insights],
                    "cross_dimension_analysis": cross_dimension_analysis,
                    "rulebook_context": rulebook_context,
                    "campaign_context": campaign_context,
                    "hard_requirements": campaign_context.get("hard_requirements", {}),
                    "platform_rules_context": campaign_context.get("platform_rules_context", {}),
                    "historical_context": campaign_context.get("historical_context", {}),
                    "analysis_layers": campaign_context.get("analysis_layers", []),
                    **_memory_payload(command),
                },
                baseline_summary=baseline_summary,
            )
        except Exception as exc:
            logger.warning(
                "汇总龙虾回退基础结果 channel=%s user_id=%s prompt_id=%s error=%s",
                self.channel,
                command.user_id,
                self.prompt_id,
                exc,
            )
            result = {"summary": baseline_summary}
        logger.debug("汇总龙虾完成 channel=%s user_id=%s", self.channel, command.user_id)
        return result.get("summary", baseline_summary)


class OperationLobster(BaseLobsterAgent):
    def __init__(
        self,
        name: str,
        channel: str,
        platform_client: BasePlatformClient,
        prompt_id: str,
        ai_client: BaseAIClient,
        prompt_library: PromptLibrary,
    ) -> None:
        super().__init__(name=name, role="operator")
        self.channel = channel
        self.platform_client = platform_client
        self.prompt_id = prompt_id
        self.ai_client = ai_client
        self.prompt_library = prompt_library

    def prepare_actions(
        self,
        insights: list[AnalysisInsight],
        metrics: dict,
        summary: str,
        command: UserCommand,
    ) -> list[ProposedAction]:
        if not command.can_execute:
            logger.info("操作龙虾被只读权限拦截 channel=%s user_id=%s", self.channel, command.user_id)
            return []
        campaign_context = dict(command.campaign_context)
        if not campaign_context:
            campaign_context = build_campaign_context(
                command_text=command.text,
                metrics=metrics,
                platform=self.channel,
            )
        cross_dimension_analysis = build_cross_dimension_analysis(
            self.channel,
            insights,
            metrics,
            campaign_context=campaign_context,
        )
        rulebook_context = build_rulebook_context(
            channel=self.channel,
            dimension="operation",
            metrics=metrics,
            insights=insights,
            command_text=command.text,
            campaign_context=campaign_context,
        )
        baseline_actions = dedupe_actions(insights)
        logger.info(
            "操作龙虾准备动作 channel=%s user_id=%s baseline_actions=%s allowed_actions=%s cross_priority=%s",
            self.channel,
            command.user_id,
            len(baseline_actions),
            command.allowed_actions,
            cross_dimension_analysis.get("priority_dimensions", []),
        )
        prompt = self.prompt_library.load(self.prompt_id)
        try:
            result = self.ai_client.plan_actions(
                lobster_name=self.name,
                prompt_id=self.prompt_id,
                prompt=prompt,
                payload={
                    "channel": self.channel,
                    "user_id": command.user_id,
                    "metrics": metrics,
                    "summary": summary,
                    "insights": [item.to_dict() for item in insights],
                    "cross_dimension_analysis": cross_dimension_analysis,
                    "rulebook_context": rulebook_context,
                    "campaign_context": campaign_context,
                    "hard_requirements": campaign_context.get("hard_requirements", {}),
                    "platform_rules_context": campaign_context.get("platform_rules_context", {}),
                    "historical_context": campaign_context.get("historical_context", {}),
                    "analysis_layers": campaign_context.get("analysis_layers", []),
                    **_memory_payload(command),
                },
                baseline_actions=baseline_actions,
            )
            action_items = result.get("actions", [])
        except Exception as exc:
            logger.warning(
                "操作龙虾回退基础动作 channel=%s user_id=%s prompt_id=%s error=%s",
                self.channel,
                command.user_id,
                self.prompt_id,
                exc,
            )
            action_items = [action.to_dict() for action in baseline_actions]
        allowed_scopes = command.allowed_actions or []
        filtered_actions = [
            _action_from_dict(self.channel, self.name, item)
            for item in action_items
            if action_scope_matches(item.get("action_type", ""), allowed_scopes)
        ]
        if filtered_actions:
            filtered_actions = rank_actions_by_cross_dimension_focus(filtered_actions, cross_dimension_analysis)
            logger.info(
                "操作龙虾接受AI动作 channel=%s user_id=%s actions=%s",
                self.channel,
                command.user_id,
                len(filtered_actions),
            )
            return filtered_actions
        if allowed_scopes:
            filtered = [
                action
                for action in baseline_actions
                if action_scope_matches(action.action_type, allowed_scopes)
            ]
            filtered = rank_actions_by_cross_dimension_focus(filtered, cross_dimension_analysis)
            logger.info(
                "操作龙虾过滤基础动作 channel=%s user_id=%s actions=%s",
                self.channel,
                command.user_id,
                len(filtered),
            )
            return filtered
        logger.info(
            "操作龙虾回退到基础动作 channel=%s user_id=%s actions=%s",
            self.channel,
            command.user_id,
            len(baseline_actions),
        )
        fallback_actions = [_action_from_dict(self.channel, self.name, item) for item in action_items] or baseline_actions
        return rank_actions_by_cross_dimension_focus(fallback_actions, cross_dimension_analysis)

    def execute(self, actions: list[ProposedAction], approved_by: str) -> list[dict]:
        logger.info(
            "执行渠道动作 channel=%s approved_by=%s action_count=%s",
            self.channel,
            approved_by,
            len(actions),
        )
        return [
            self.platform_client.apply_action(action=action, approved_by=approved_by)
            for action in actions
        ]
