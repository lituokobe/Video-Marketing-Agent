from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from typing import Any

from lobster_orchestrator.ai.clients import BaseAIClient, MockAIClient
from lobster_orchestrator.channels.base import ChannelLobsterStack
from lobster_orchestrator.core.agents import BaseLobsterAgent
from lobster_orchestrator.core.approval import ApprovalCenter
from lobster_orchestrator.core.campaigns import build_campaign_context
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.memory import ConversationMemoryStore
from lobster_orchestrator.core.models import ApprovalRequest, ExecutionPlan, ExecutionReceipt, OrchestrationResult, UserCommand
from lobster_orchestrator.core.prompts import PromptLibrary
from lobster_orchestrator.transports.base import BaseTransport


logger = get_logger(__name__)


class GlobalExpoRollupLobster(BaseLobsterAgent):
    def __init__(
        self,
        name: str,
        *,
        ai_client: BaseAIClient | None = None,
        prompt_library: PromptLibrary | None = None,
    ) -> None:
        super().__init__(name=name, role="global-rollup")
        self.ai_client = ai_client or MockAIClient()
        self.prompt_library = prompt_library or PromptLibrary()
        self.prompt_id = "orchestrators/global_expo_rollup_lobster"

    def summarize(self, command: UserCommand, plan: ExecutionPlan) -> dict[str, Any]:
        campaign_context = dict(command.campaign_context)
        historical_context = dict(campaign_context.get("historical_context", {}))
        analysis_layers = list(campaign_context.get("analysis_layers", []))
        spec = dict(campaign_context.get("spec", {}))
        channel_rollups = [
            {
                "channel": channel_plan.channel,
                "summary": channel_plan.summary,
                "rollup_summary": dict(channel_plan.rollup_summary),
                "metrics_snapshot": dict(channel_plan.metrics_snapshot),
                "actions": [action.to_dict() for action in channel_plan.actions],
            }
            for channel_plan in plan.channel_plans
        ]
        event_platform_rollups = [
            {
                "scope": "event_platform",
                "channel": item["channel"],
                "summary": item["rollup_summary"].get("summary") or item["summary"],
                "insights": list(item["rollup_summary"].get("insights", [])),
                "metrics_snapshot": dict(item["metrics_snapshot"]),
            }
            for item in channel_rollups
        ]
        platform_summaries = {
            item["channel"]: item["rollup_summary"].get("summary") or item["summary"] for item in channel_rollups
        }
        event_all_platforms_summary = "；".join(
            [item["summary"] for item in event_platform_rollups if item["summary"]]
        )
        city_all_platforms_summary = historical_context.get("same_city", {}).get("summary", "")
        platform_all_cities_summary = historical_context.get("platform_scope", {}).get("summary", "")
        if not event_all_platforms_summary:
            event_all_platforms_summary = "；".join([item["summary"] for item in channel_rollups if item["summary"]])
        if not event_all_platforms_summary:
            event_all_platforms_summary = "当前展会跨平台数据暂未发现明显结构性问题，建议继续观察并按规则自检。"
        baseline_summary = "；".join(
            [item for item in [event_all_platforms_summary, city_all_platforms_summary, platform_all_cities_summary] if item]
        )
        prompt = self.prompt_library.load(self.prompt_id)
        payload = {
            "user_id": command.user_id,
            "requested_by": command.requested_by,
            "command_text": command.text,
            "campaign_context": campaign_context,
            "historical_context": historical_context,
            "analysis_layers": analysis_layers,
            "spec": spec,
            "channel_rollups": channel_rollups,
            "event_platform_rollups": event_platform_rollups,
            "platform_summaries": platform_summaries,
            "scope_summaries": {
                "event_platform": event_platform_rollups,
                "event_all_platforms": {
                    "summary": event_all_platforms_summary,
                    "platforms": list(platform_summaries.keys()),
                },
                "city_all_platforms": {
                    "summary": city_all_platforms_summary,
                    "city": spec.get("city", ""),
                },
                "platform_all_cities": {
                    "summary": platform_all_cities_summary,
                    "platforms": spec.get("platforms", []),
                },
            },
            "rollup_layers": list(campaign_context.get("rollup_layers", [])),
            "daily_rollup": dict(campaign_context.get("daily_rollup", {})),
            "self_check_plan": dict(campaign_context.get("self_check_plan", {})),
            "rulebook_context": {
                "hard_requirements": dict(campaign_context.get("hard_requirements", {})),
                "platform_rules_context": dict(campaign_context.get("platform_rules_context", {})),
                "historical_context": historical_context,
                "analysis_layers": analysis_layers,
            },
        }
        try:
            response = self.ai_client.summarize_channel(
                lobster_name=self.name,
                prompt_id=self.prompt_id,
                prompt=prompt,
                payload=payload,
                baseline_summary=baseline_summary,
            )
            summary = str(response.get("summary", baseline_summary))
            reasoning = str(response.get("reasoning", ""))
        except Exception as exc:
            logger.warning("全平台展会汇总龙虾回退基础结果 user_id=%s error=%s", command.user_id, exc)
            summary = baseline_summary
            reasoning = "global rollup fallback"
        return {
            "scope": "event_all_platforms",
            "summary": summary,
            "reasoning": reasoning,
            "channel_rollups": channel_rollups,
            "event_platform": event_platform_rollups,
            "event_all_platforms": {
                "summary": summary,
                "baseline_summary": baseline_summary,
                "platforms": list(platform_summaries.keys()),
            },
            "city_all_platforms": {
                "summary": city_all_platforms_summary,
                "city": spec.get("city", ""),
            },
            "platform_all_cities": {
                "summary": platform_all_cities_summary,
                "platforms": list(spec.get("platforms", [])),
            },
            "historical_context": historical_context,
            "analysis_layers": analysis_layers,
            "campaign_context": campaign_context,
        }


class GlobalChiefLobster(BaseLobsterAgent):
    def __init__(
        self,
        name: str,
        *,
        ai_client: BaseAIClient | None = None,
        prompt_library: PromptLibrary | None = None,
    ) -> None:
        super().__init__(name=name, role="global-chief")
        self.ai_client = ai_client or MockAIClient()
        self.prompt_library = prompt_library or PromptLibrary()
        self.global_rollup_lobster = GlobalExpoRollupLobster(
            name=f"{name}_rollup",
            ai_client=self.ai_client,
            prompt_library=self.prompt_library,
        )

    def handle_command(
        self,
        command: UserCommand,
        channels: dict[str, ChannelLobsterStack],
        approval_center: ApprovalCenter,
        memory_store: ConversationMemoryStore,
        transports: list[BaseTransport],
    ) -> OrchestrationResult:
        effective_transports = [] if command.sandbox_mode else transports
        command = self._ensure_campaign_context(command, memory_store)
        logger.info(
            "全局总龙虾处理命令 user_id=%s requested_by=%s channels=%s require_approval=%s can_execute=%s",
            command.user_id,
            command.requested_by,
            command.channels,
            command.require_approval,
            command.can_execute,
        )
        target_names = list(command.channels) or list(channels.keys())
        channel_plans = self._build_channel_plans(command, channels, target_names)
        plan = ExecutionPlan(requested_by=command.requested_by, user_id=command.user_id, channel_plans=channel_plans)
        plan.campaign_context = dict(command.campaign_context)
        plan.campaign_rollup_summary = self.global_rollup_lobster.summarize(command, plan)
        if not command.sandbox_mode:
            self._persist_campaign_artifacts(
                memory_store=memory_store,
                command=command,
                plan=plan,
                status="planned",
            )
        if not command.can_execute:
            logger.info("全局总龙虾仅返回分析结果 user_id=%s plan_id=%s", command.user_id, plan.plan_id)
            return OrchestrationResult(plan=plan)
        if command.require_approval and plan.actions:
            logger.info(
                "创建待确认方案 user_id=%s plan_id=%s actions=%s",
                command.user_id,
                plan.plan_id,
                len(plan.actions),
            )
            approval_request = approval_center.create_request(
                ApprovalRequest(
                    request_id=f"approval_{plan.plan_id}",
                    plan_id=plan.plan_id,
                    user_id=command.user_id,
                    requested_by=command.requested_by,
                    summary=self._build_approval_summary(plan),
                    actions=plan.actions,
                ),
                plan,
            )
            self._persist_campaign_artifacts(
                memory_store=memory_store,
                command=command,
                plan=plan,
                status="pending_approval",
                approval_request=approval_request,
            )
            for transport in effective_transports:
                transport.send_approval_request(approval_request)
            logger.info(
                "审批通知已发送 request_id=%s transports=%s",
                approval_request.request_id,
                [transport.name for transport in effective_transports],
            )
            if not command.sandbox_mode:
                self._persist_campaign_artifacts(
                    memory_store=memory_store,
                    command=command,
                    plan=plan,
                    status="pending_approval",
                    approval_request=approval_request,
                )
            return OrchestrationResult(plan=plan, approval_request=approval_request)
        logger.info("直接执行方案 user_id=%s plan_id=%s actions=%s", command.user_id, plan.plan_id, len(plan.actions))
        action_logs = self._execute_plan(plan, command.requested_by, channels=channels)
        receipt = ExecutionReceipt(
            request_id=f"direct_{plan.plan_id}",
            executed_by=command.requested_by,
            action_logs=action_logs,
        )
        if not command.sandbox_mode:
            self._persist_campaign_artifacts(
                memory_store=memory_store,
                command=command,
                plan=plan,
                status="executed",
                execution_receipt=receipt,
            )
        logger.info(
            "直接执行完成 user_id=%s plan_id=%s receipt=%s logs=%s",
            command.user_id,
            plan.plan_id,
            receipt.request_id,
            len(action_logs),
        )
        return OrchestrationResult(plan=plan, execution_receipt=receipt)

    def approve_and_execute(
        self,
        request_id: str,
        approved_by: str,
        channels: dict[str, ChannelLobsterStack],
        approval_center: ApprovalCenter,
        memory_store: ConversationMemoryStore,
        transports: list[BaseTransport],
    ) -> OrchestrationResult:
        logger.info("审批后执行 request_id=%s approved_by=%s", request_id, approved_by)
        existing_receipt = memory_store.get_execution_receipt(request_id) if hasattr(memory_store, "get_execution_receipt") else None
        approval_request = approval_center.get_request(request_id)
        plan = memory_store.get_pending_plan(request_id)
        if existing_receipt is not None:
            logger.info("审批单已执行，直接返回 request_id=%s", request_id)
            return OrchestrationResult(plan=plan, approval_request=approval_request, execution_receipt=existing_receipt)
        approval_request = approval_center.approve(request_id)
        action_logs = self._execute_plan(plan, approved_by, channels=channels)
        approval_center.mark_executed(request_id)
        receipt = ExecutionReceipt(
            request_id=request_id,
            executed_by=approved_by,
            action_logs=action_logs,
        )
        effective_transports = [] if (plan.user_id or "").startswith("sandbox:") else transports
        for transport in effective_transports:
            transport.send_execution_receipt(receipt)
        if not plan.user_id.startswith("sandbox:"):
            self._persist_campaign_artifacts(
                memory_store=memory_store,
                command=self._rebuild_command_from_plan(plan, approval_request),
                plan=plan,
                status="executed",
                approval_request=approval_request,
                execution_receipt=receipt,
            )
        logger.info(
            "审批执行完成 request_id=%s approved_by=%s action_logs=%s",
            request_id,
            approved_by,
            len(action_logs),
        )
        return OrchestrationResult(plan=plan, approval_request=approval_request, execution_receipt=receipt)

    def _ensure_campaign_context(self, command: UserCommand, memory_store: ConversationMemoryStore) -> UserCommand:
        if command.campaign_context:
            return command
        history_user_id = command.user_id
        if command.sandbox_mode and command.sandbox_parent_user_id:
            history_user_id = command.sandbox_parent_user_id
        campaign_context = self._build_campaign_context(command, memory_store, history_user_id=history_user_id)
        return replace(command, campaign_context=campaign_context)

    def _build_campaign_context(
        self,
        command: UserCommand,
        memory_store: ConversationMemoryStore,
        *,
        history_user_id: str = "",
    ) -> dict[str, Any]:
        derived_platform = ""
        if command.channels:
            derived_platform = str(command.channels[0])
        elif command.allowed_platforms:
            derived_platform = str(command.allowed_platforms[0])
        base_context = build_campaign_context(
            command_text=command.text,
            metrics={},
            platform=derived_platform,
        )
        spec = dict(base_context.get("spec", {}))
        if not history_user_id:
            history_user_id = command.user_id or command.requested_by
        if not spec.get("city") and not spec.get("event_id") and not spec.get("event_name"):
            return base_context
        historical_context = memory_store.get_campaign_history_context(
            user_id=history_user_id,
            platform=str(spec.get("platform", derived_platform)),
            city=str(spec.get("city", "")),
            event_type=str(spec.get("event_type", "")),
            event_name=str(spec.get("event_name", "")),
            event_id=str(spec.get("event_id", "")),
            campaign_id=str(spec.get("campaign_name", "")),
            limit=8,
        )
        if not historical_context:
            return base_context
        return build_campaign_context(
            command_text=command.text,
            metrics={},
            platform=derived_platform,
            hard_requirements=dict(base_context.get("hard_requirements", {})),
            platform_rules_context=dict(base_context.get("platform_rules_context", {})),
            historical_context=historical_context,
        )

    def _build_channel_plans(
        self,
        command: UserCommand,
        channels: dict[str, ChannelLobsterStack],
        target_names: list[str],
    ) -> list[ExecutionPlan]:
        target_items = [(name, channels[name]) for name in target_names if name in channels]
        if not target_items:
            logger.warning("全局总龙虾未找到可用渠道 user_id=%s requested=%s", command.user_id, target_names)
            return []
        if len(target_items) == 1:
            channel_name, stack = target_items[0]
            logger.info("全局总龙虾单渠道处理 channel=%s user_id=%s", channel_name, command.user_id)
            return [stack.build_plan(command)]
        logger.info("全局总龙虾并发调度渠道 user_id=%s channels=%s", command.user_id, [name for name, _ in target_items])

        def _build_single(name: str, stack: ChannelLobsterStack) -> tuple[str, ExecutionPlan | None]:
            try:
                return name, stack.build_plan(command)
            except Exception as exc:
                logger.warning("渠道方案构建失败 channel=%s user_id=%s error=%s", name, command.user_id, exc)
                return name, None

        results: dict[str, ExecutionPlan] = {}
        with ThreadPoolExecutor(max_workers=min(len(target_items), 4), thread_name_prefix="lobster-channel") as executor:
            futures = [executor.submit(_build_single, name, stack) for name, stack in target_items]
            for future in as_completed(futures):
                name, plan = future.result()
                if plan is not None:
                    results[name] = plan
        ordered_plans = [results[name] for name, _ in target_items if name in results]
        logger.info("全局总龙虾渠道调度完成 user_id=%s plans=%s", command.user_id, len(ordered_plans))
        return ordered_plans

    def _build_approval_summary(self, plan: ExecutionPlan) -> str:
        channel_names = ", ".join(item.channel for item in plan.channel_plans)
        return f"待确认执行 {len(plan.actions)} 个动作，覆盖渠道：{channel_names}"

    def _execute_plan(
        self,
        plan: ExecutionPlan,
        approved_by: str,
        channels: dict[str, ChannelLobsterStack],
    ) -> list[dict]:
        logs: list[dict] = []
        for channel_plan in plan.channel_plans:
            logs.extend(
                channels[channel_plan.channel].execute_actions(
                    actions=channel_plan.actions,
                    approved_by=approved_by,
                )
            )
        return logs

    def _rebuild_command_from_plan(self, plan: ExecutionPlan, approval_request: ApprovalRequest) -> UserCommand:
        return UserCommand(
            text=approval_request.summary,
            requested_by=approval_request.requested_by,
            user_id=approval_request.user_id or plan.user_id,
            channels=[item.channel for item in plan.channel_plans],
            allowed_platforms=[item.channel for item in plan.channel_plans],
            allowed_actions=[],
            can_execute=True,
            require_approval=False,
            campaign_context=dict(plan.campaign_context),
            intent_context={
                "source_request_id": approval_request.request_id,
                "plan_id": plan.plan_id,
                "campaign_rollup_summary": dict(plan.campaign_rollup_summary),
            },
        )

    def _persist_campaign_artifacts(
        self,
        *,
        memory_store: ConversationMemoryStore,
        command: UserCommand,
        plan: ExecutionPlan,
        status: str,
        approval_request: ApprovalRequest | None = None,
        execution_receipt: ExecutionReceipt | None = None,
    ) -> None:
        campaign_context = dict(plan.campaign_context or command.campaign_context)
        spec = dict(campaign_context.get("spec", {}))
        event_type = str(spec.get("event_type", ""))
        event_name = str(spec.get("event_name", ""))
        event_id = str(spec.get("event_id", ""))
        city = str(spec.get("city", ""))
        campaign_name = str(spec.get("campaign_name", "")) or event_name or event_id or plan.plan_id
        source_request_id = ""
        if approval_request is not None:
            source_request_id = approval_request.request_id
        elif execution_receipt is not None:
            source_request_id = execution_receipt.request_id
        else:
            source_request_id = plan.plan_id
        for channel_plan in plan.channel_plans:
            campaign_id = f"{plan.plan_id}:{channel_plan.channel}"
            record = {
                "campaign_id": campaign_id,
                "plan_id": plan.plan_id,
                "user_id": plan.user_id,
                "requested_by": plan.requested_by,
                "platform": channel_plan.channel,
                "city": city,
                "event_type": event_type,
                "event_name": event_name,
                "event_id": event_id,
                "campaign_name": campaign_name,
                "status": status,
                "approval_request_id": "" if approval_request is None else approval_request.request_id,
                "execution_request_id": "" if execution_receipt is None else execution_receipt.request_id,
                "source_request_id": source_request_id,
                "source_platform": command.source_platform,
                "source_user_id": command.source_user_id,
                "summary": channel_plan.summary,
                "actions": [action.to_dict() for action in channel_plan.actions],
                "rollup_summary": dict(channel_plan.rollup_summary),
                "campaign_context": dict(channel_plan.campaign_context),
                "created_via": "langgraph" if command.sandbox_mode or command.intent_context else "runtime",
            }
            try:
                memory_store.save_campaign_record(record)
            except Exception as exc:
                logger.warning(
                    "保存广告记录失败 campaign_id=%s platform=%s user_id=%s error=%s",
                    campaign_id,
                    channel_plan.channel,
                    plan.user_id,
                    exc,
                )
            snapshot = {
                "snapshot_id": f"{campaign_id}:event_platform",
                "campaign_id": campaign_id,
                "user_id": plan.user_id,
                "platform": channel_plan.channel,
                "city": city,
                "event_type": event_type,
                "event_name": event_name,
                "event_id": event_id,
                "rollup_scope": "event_platform",
                "summary": channel_plan.rollup_summary.get("summary") or channel_plan.summary,
                "snapshot_json": {
                    "scope": "event_platform",
                    "channel": channel_plan.channel,
                    "summary": channel_plan.rollup_summary.get("summary") or channel_plan.summary,
                    "insights": [item.to_dict() for item in channel_plan.insights],
                    "channel_plan": channel_plan.to_dict(),
                },
            }
            try:
                memory_store.save_campaign_rollup_snapshot(snapshot)
            except Exception as exc:
                logger.warning(
                    "保存广告汇总快照失败 snapshot_id=%s platform=%s user_id=%s error=%s",
                    snapshot["snapshot_id"],
                    channel_plan.channel,
                    plan.user_id,
                    exc,
                )

        rollup_summary = dict(plan.campaign_rollup_summary or {})
        scope_summaries = dict(rollup_summary.get("scopes", {}))
        global_scopes = {
            "event_all_platforms": {
                "summary": str(rollup_summary.get("event_all_platforms", {}).get("summary", "")),
                "platform": "all_platforms",
                "snapshot_id": f"{plan.plan_id}:event_all_platforms",
            },
            "city_all_platforms": {
                "summary": str(rollup_summary.get("city_all_platforms", {}).get("summary", "")),
                "platform": "all_platforms",
                "snapshot_id": f"{plan.plan_id}:city_all_platforms",
            },
            "platform_all_cities": {
                "summary": str(rollup_summary.get("platform_all_cities", {}).get("summary", "")),
                "platform": "platform_scope",
                "snapshot_id": f"{plan.plan_id}:platform_all_cities",
            },
        }
        for scope_name, scope_payload in global_scopes.items():
            summary_text = scope_payload.get("summary", "")
            if not summary_text:
                continue
            snapshot = {
                "snapshot_id": scope_payload["snapshot_id"],
                "campaign_id": f"{plan.plan_id}:global",
                "user_id": plan.user_id,
                "platform": scope_payload["platform"],
                "city": city,
                "event_type": event_type,
                "event_name": event_name,
                "event_id": event_id,
                "rollup_scope": scope_name,
                "summary": summary_text,
                "snapshot_json": {
                    "scope": scope_name,
                    "summary": summary_text,
                    "campaign_rollup_summary": rollup_summary,
                    "scope_summaries": scope_summaries,
                },
            }
            try:
                memory_store.save_campaign_rollup_snapshot(snapshot)
            except Exception as exc:
                logger.warning(
                    "保存全局广告汇总快照失败 snapshot_id=%s scope=%s user_id=%s error=%s",
                    snapshot["snapshot_id"],
                    scope_name,
                    plan.user_id,
                    exc,
                )
