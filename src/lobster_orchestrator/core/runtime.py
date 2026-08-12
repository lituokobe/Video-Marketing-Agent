from dataclasses import replace

from lobster_orchestrator.channels.base import ChannelLobsterStack
from lobster_orchestrator.core.approval import ApprovalCenter
from lobster_orchestrator.core.campaigns import build_campaign_context
from lobster_orchestrator.core.intent_router import IntentRouter
from lobster_orchestrator.core.identity import IdentityStore
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.memory import ConversationMemoryStore
from lobster_orchestrator.core.models import OrchestrationResult, UserAccessPolicy, UserCommand
from lobster_orchestrator.core.registry import LobsterRegistry
from lobster_orchestrator.core.sandbox import SandboxManager
from lobster_orchestrator.core.langgraph_flow import LangGraphOrchestrationFlow
from lobster_orchestrator.core.stores.relations.memory_relation import get_execution_receipt as relation_get_execution_receipt
from lobster_orchestrator.orchestrators.global_lobster import GlobalChiefLobster
from lobster_orchestrator.transports.base import BaseTransport


logger = get_logger(__name__)


class LobsterRuntime:
    def __init__(
        self,
        chief: GlobalChiefLobster,
        channels: dict[str, ChannelLobsterStack],
        approval_center: ApprovalCenter,
        memory_store: ConversationMemoryStore,
        identity_store: IdentityStore,
        transports: list[BaseTransport],
        intent_router: IntentRouter | None = None,
    ) -> None:
        self.chief = chief
        self.channels = channels
        self.approval_center = approval_center
        self.memory_store = memory_store
        self.identity_store = identity_store
        self.transports = transports
        self.registry = LobsterRegistry(channels)
        self.sandbox_manager = SandboxManager()
        self.intent_router = intent_router or IntentRouter()
        self.graph_flow = LangGraphOrchestrationFlow(self)

    def handle_command(self, command: UserCommand) -> OrchestrationResult:
        if command.sandbox_mode:
            return self.graph_flow.handle_command(command)
        preview_command = self._build_sandbox_preview_command(command)
        self.sandbox_manager.preview_ok(self, preview_command)
        return self.graph_flow.handle_command(command)

    def approve_and_execute(self, request_id: str, approved_by: str) -> OrchestrationResult:
        return self.graph_flow.approve_and_execute(request_id=request_id, approved_by=approved_by)

    def resolve_user_id(
        self,
        platform: str,
        external_user_id: str,
        preferred_user_id: str | None = None,
        display_name: str = "",
        metadata: dict[str, object] | None = None,
    ) -> str:
        user_id = self.identity_store.resolve_user_id(
            platform=platform,
            external_user_id=external_user_id,
            preferred_user_id=preferred_user_id,
            display_name=display_name,
            metadata=metadata,
        )
        logger.info(
            "运行时解析身份 platform=%s external_user_id=%s user_id=%s",
            platform,
            external_user_id,
            user_id,
        )
        return user_id

    def get_user_access(self, user_id: str) -> UserAccessPolicy:
        return self.identity_store.get_user_access_policy(user_id)

    def set_user_access(
        self,
        user_id: str,
        platform_scopes: list[str] | None = None,
        action_scopes: list[str] | None = None,
        can_execute: bool = True,
        metadata: dict[str, object] | None = None,
    ) -> UserAccessPolicy:
        policy = self.identity_store.set_user_access_policy(
            user_id=user_id,
            platform_scopes=platform_scopes,
            action_scopes=action_scopes,
            can_execute=can_execute,
            metadata=metadata,
        )
        logger.info("运行时更新权限 user_id=%s", user_id)
        return policy

    def bind_external_identity(
        self,
        platform: str,
        external_user_id: str,
        user_id: str,
        display_name: str = "",
        metadata: dict[str, object] | None = None,
    ) -> dict:
        link = self.identity_store.bind_user_id(
            platform=platform,
            external_user_id=external_user_id,
            user_id=user_id,
            display_name=display_name,
            metadata=metadata,
        ).to_dict()
        logger.info(
            "运行时绑定外部身份 platform=%s external_user_id=%s user_id=%s",
            platform,
            external_user_id,
            user_id,
        )
        return link

    def get_user_session(self, user_id: str, history_limit: int = 20) -> dict:
        return self.memory_store.get_user_session(user_id=user_id, history_limit=history_limit)

    def get_user_context(self, user_id: str, history_limit: int = 8, fact_limit: int = 12) -> dict:
        return self.memory_store.get_user_context(
            user_id=user_id,
            history_limit=history_limit,
            fact_limit=fact_limit,
        )

    def get_execution_receipt(self, request_id: str):
        return relation_get_execution_receipt(self.memory_store, request_id=request_id)

    def enrich_command_context(self, command: UserCommand, history_limit: int = 8, fact_limit: int = 12) -> UserCommand:
        memory_context = self.get_user_context(command.user_id, history_limit=history_limit, fact_limit=fact_limit)
        campaign_context = self._build_campaign_context(command, history_user_id=command.user_id)
        return command.with_context(
            history=memory_context["history"],
            memory_summary=memory_context["summary"],
            memory_facts=memory_context["facts"],
            memory_snapshot=memory_context["memory_snapshot"],
            memory_profile=memory_context.get("memory_profile", {}),
            related_history=memory_context.get("related_history", []),
            campaign_context=campaign_context,
        )

    def route_command(self, command: UserCommand) -> UserCommand:
        memory_context = {
            "history": list(command.history),
            "summary": command.memory_summary,
            "facts": list(command.memory_facts),
            "memory_snapshot": dict(command.memory_snapshot),
            "memory_profile": dict(command.memory_profile),
            "related_history": [dict(item) for item in command.related_history],
        }
        campaign_context = dict(command.campaign_context)
        if not campaign_context:
            campaign_context = self._build_campaign_context(
                command,
                history_user_id=command.sandbox_parent_user_id if command.sandbox_mode and command.sandbox_parent_user_id else command.user_id,
            )
        rulebook_context: dict[str, object] = {}
        if isinstance(command.intent_context, dict):
            candidate = command.intent_context.get("rulebook_context", {})
            if isinstance(candidate, dict):
                rulebook_context = dict(candidate)
        route = self.intent_router.route(
            command,
            memory_context=memory_context,
            campaign_context=campaign_context,
            rulebook_context=rulebook_context,
        )
        next_channels = list(route.platforms or command.channels)
        if next_channels:
            next_channels = list(dict.fromkeys(next_channels))
        intent_context = dict(command.intent_context)
        intent_context.update(
            {
                "intent_route": route.to_dict(),
                "required_actions": list(route.required_actions),
                "route_source": route.route_source,
                "campaign_context": campaign_context,
                "needs_clarification": route.needs_clarification,
                "clarification_fields": list(route.clarification_fields),
            }
        )
        routed_command = replace(
            command,
            channels=next_channels or list(command.channels),
            primary_intent=route.intent,
            operation_mode=route.operation_mode,
            intent_confidence=route.confidence,
            intent_reasoning=route.reasoning,
            intent_context=intent_context,
            required_skills=list(route.required_skills),
            can_execute=bool(command.can_execute and route.can_execute and not route.needs_clarification),
            require_approval=bool(route.need_approval and not route.needs_clarification),
            campaign_context=campaign_context,
        )
        logger.info(
            "意图路由命令完成 user_id=%s intent=%s mode=%s platforms=%s skills=%s confidence=%.3f source=%s",
            routed_command.user_id,
            routed_command.primary_intent,
            routed_command.operation_mode,
            routed_command.channels,
            routed_command.required_skills,
            routed_command.intent_confidence,
            route.route_source,
        )
        return routed_command

    def _build_campaign_context(
        self,
        command: UserCommand,
        *,
        history_user_id: str = "",
        metrics: dict[str, object] | None = None,
    ) -> dict[str, object]:
        derived_platform = ""
        if command.channels:
            derived_platform = str(command.channels[0])
        elif command.allowed_platforms:
            derived_platform = str(command.allowed_platforms[0])
        base_context = build_campaign_context(
            command_text=command.text,
            metrics=dict(metrics or {}),
            platform=derived_platform,
        )
        spec = dict(base_context.get("spec", {}))
        if not history_user_id:
            history_user_id = command.user_id or command.requested_by
        if not spec.get("city") and not spec.get("event_id") and not spec.get("event_name"):
            return base_context
        historical_context = self.memory_store.get_campaign_history_context(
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
            metrics=dict(metrics or {}),
            platform=derived_platform,
            hard_requirements=dict(base_context.get("hard_requirements", {})),
            platform_rules_context=dict(base_context.get("platform_rules_context", {})),
            historical_context=historical_context,
        )

    def describe_topology(self) -> dict:
        analytics_store = getattr(self.memory_store, "analytics_store", None)
        return {
            "global_chief_lobster": self.chief.name,
            "memory_store": str(getattr(self.memory_store, "db_path", None) or self.memory_store.db_settings.database),
            "identity_store": str(
                f"{self.identity_store.db_settings.driver}://{self.identity_store.db_settings.username}@"
                f"{self.identity_store.db_settings.hostname}:{self.identity_store.db_settings.port}/"
                f"{self.identity_store.db_settings.database}"
            ),
            "analytics_store": str(
                f"{getattr(getattr(analytics_store, 'settings', None), 'http_scheme', 'http')}://"
                f"{getattr(getattr(analytics_store, 'settings', None), 'hostname', '127.0.0.1')}:"
                f"{getattr(getattr(analytics_store, 'settings', None), 'port', 8123)}/"
                f"{getattr(getattr(analytics_store, 'settings', None), 'database', 'lobster_analytics')}"
            )
            if analytics_store and getattr(analytics_store, "enabled", False)
            else "disabled",
            "sandbox_dir": str(self.sandbox_manager.sandbox_dir),
            "intent_catalog": str(self.intent_router.catalog_path),
            **self.registry.snapshot(),
        }

    def _build_sandbox_preview_command(self, command: UserCommand) -> UserCommand:
        normalized_command = self._normalize_command(command)
        normalized_command = self._resolve_identity(normalized_command)
        normalized_command = self._apply_access_policy(normalized_command)
        command_with_context = self.enrich_command_context(normalized_command, history_limit=8, fact_limit=12)
        sandbox_user_id = self.sandbox_manager.sandbox_user_id(command_with_context.user_id or command_with_context.requested_by)
        sandbox_parent_user_id = command_with_context.user_id or command_with_context.requested_by
        return replace(
            command_with_context,
            user_id=sandbox_user_id,
            sandbox_mode=True,
            sandbox_parent_user_id=sandbox_parent_user_id,
            require_approval=True,
        )

    def _normalize_command(self, command: UserCommand) -> UserCommand:
        user_id = command.user_id.strip() if command.user_id else ""
        if not user_id:
            user_id = command.requested_by.strip()
        if command.user_id == user_id:
            return command
        return replace(command, user_id=user_id)

    def _resolve_identity(self, command: UserCommand) -> UserCommand:
        if not command.source_platform or not command.source_user_id:
            return command
        resolved_user_id = self.identity_store.resolve_user_id(
            platform=command.source_platform,
            external_user_id=command.source_user_id,
            preferred_user_id=command.user_id or None,
            metadata={
                "requested_by": command.requested_by,
                "channels": command.channels,
            },
        )
        logger.info(
            "命令身份映射完成 source_platform=%s external_user_id=%s resolved_user_id=%s",
            command.source_platform,
            command.source_user_id,
            resolved_user_id,
        )
        return replace(
            command,
            user_id=resolved_user_id,
            requested_by=resolved_user_id,
        )

    def _handle_command_sequential(self, command: UserCommand) -> OrchestrationResult:
        logger.info(
            "开始处理命令 requested_by=%s user_id=%s channels=%s require_approval=%s",
            command.requested_by,
            command.user_id,
            command.channels,
            command.require_approval,
        )
        if command.text:
            logger.info("用户原话 user_id=%s 文本=%s", command.user_id or command.requested_by, command.text)
        normalized_command = self._normalize_command(command)
        normalized_command = self._resolve_identity(normalized_command)
        normalized_command = self._apply_access_policy(normalized_command)
        logger.info(
            "命令解析完成 user_id=%s source_platform=%s source_user_id=%s allowed_platforms=%s allowed_actions=%s denied_channels=%s can_execute=%s",
            normalized_command.user_id,
            normalized_command.source_platform,
            normalized_command.source_user_id,
            normalized_command.allowed_platforms,
            normalized_command.allowed_actions,
            normalized_command.denied_channels,
            normalized_command.can_execute,
        )
        self.memory_store.append_message(
            user_id=normalized_command.user_id,
            role="user",
            content=normalized_command.text,
            metadata={
                "requested_by": normalized_command.requested_by,
                "source_platform": normalized_command.source_platform,
                "source_user_id": normalized_command.source_user_id,
                "channels": normalized_command.channels,
                "allowed_platforms": normalized_command.allowed_platforms,
                "allowed_actions": normalized_command.allowed_actions,
                "denied_channels": normalized_command.denied_channels,
                "can_execute": normalized_command.can_execute,
                "require_approval": normalized_command.require_approval,
            },
        )
        self.identity_store.record_event(
            user_id=normalized_command.user_id,
            event_type="command_received",
            platform=normalized_command.source_platform or "internal",
            external_user_id=normalized_command.source_user_id or normalized_command.user_id,
            payload={
                "requested_by": normalized_command.requested_by,
                "channels": normalized_command.channels,
                "denied_channels": normalized_command.denied_channels,
                "can_execute": normalized_command.can_execute,
                "require_approval": normalized_command.require_approval,
            },
        )
        command_with_history = self.enrich_command_context(normalized_command, history_limit=8, fact_limit=12)
        command_with_history = self.route_command(command_with_history)
        effective_transports = [] if command.sandbox_mode else self.transports
        result = self.chief.handle_command(
            command=command_with_history,
            channels=self.channels,
            approval_center=self.approval_center,
            memory_store=self.memory_store,
            transports=effective_transports,
        )
        logger.info(
            "命令处理完成 user_id=%s plan_id=%s 审批单=%s 执行单=%s",
            normalized_command.user_id,
            result.plan.plan_id,
            None if result.approval_request is None else result.approval_request.request_id,
            None if result.execution_receipt is None else result.execution_receipt.request_id,
        )
        logger.info("系统回复摘要 user_id=%s 内容=%s", normalized_command.user_id, self._result_summary(result))
        self._append_result_message(result)
        self.identity_store.record_event(
            user_id=normalized_command.user_id,
            event_type="command_processed",
            platform=normalized_command.source_platform or "internal",
            external_user_id=normalized_command.source_user_id or normalized_command.user_id,
            payload={
                "plan_id": result.plan.plan_id,
                "approval_request_id": None
                if result.approval_request is None
                else result.approval_request.request_id,
                "execution_request_id": None
                if result.execution_receipt is None
                else result.execution_receipt.request_id,
            },
        )
        if result.approval_request is not None:
            self.identity_store.record_event(
                user_id=normalized_command.user_id,
                event_type="approval_requested",
                platform=normalized_command.source_platform or "internal",
                external_user_id=normalized_command.source_user_id or normalized_command.user_id,
                payload={
                    "request_id": result.approval_request.request_id,
                    "plan_id": result.plan.plan_id,
                    "actions": len(result.approval_request.actions),
                },
            )
        if result.execution_receipt is not None:
            self.identity_store.record_event(
                user_id=normalized_command.user_id,
                event_type="command_executed",
                platform=normalized_command.source_platform or "internal",
                external_user_id=normalized_command.source_user_id or normalized_command.user_id,
                payload={
                    "request_id": result.execution_receipt.request_id,
                    "plan_id": result.plan.plan_id,
                    "action_logs": len(result.execution_receipt.action_logs),
                },
            )
        return result

    def _approve_and_execute_sequential(self, request_id: str, approved_by: str) -> OrchestrationResult:
        logger.info("开始审批执行 request_id=%s approved_by=%s", request_id, approved_by)
        approval_request = self.approval_center.get_request(request_id)
        plan = self.memory_store.get_pending_plan(request_id)
        existing_receipt = self.get_execution_receipt(request_id)
        if existing_receipt is not None:
            logger.info("审批单已存在执行回执，直接返回 request_id=%s", request_id)
            return OrchestrationResult(
                plan=plan,
                approval_request=approval_request,
                execution_receipt=existing_receipt,
            )
        effective_transports = [] if (plan.user_id or "").startswith("sandbox:") else self.transports
        result = self.chief.approve_and_execute(
            request_id=request_id,
            approved_by=approved_by,
            channels=self.channels,
            approval_center=self.approval_center,
            memory_store=self.memory_store,
            transports=effective_transports,
        )
        self.identity_store.record_event(
            user_id=result.plan.user_id or approved_by,
            event_type="approval_confirmed",
            platform="internal",
            external_user_id=approved_by,
            payload={"request_id": request_id, "plan_id": result.plan.plan_id},
        )
        self.identity_store.record_event(
            user_id=result.plan.user_id or approved_by,
            event_type="approval_executed",
            platform="internal",
            external_user_id=approved_by,
            payload={"request_id": request_id, "approved_by": approved_by},
        )
        self._append_result_message(result)
        logger.info(
            "审批执行完成 request_id=%s user_id=%s 执行单=%s",
            request_id,
            result.plan.user_id,
            None if result.execution_receipt is None else result.execution_receipt.request_id,
        )
        return result

    def _apply_access_policy(self, command: UserCommand) -> UserCommand:
        requested_channels = list(command.channels) or list(self.channels.keys())
        allowed_channels, denied_channels, policy = self.identity_store.filter_requested_platforms(
            command.user_id,
            requested_channels,
        )
        if requested_channels and not allowed_channels:
            logger.warning(
                "命令被拒绝，平台无权限 user_id=%s requested=%s",
                command.user_id,
                requested_channels,
            )
            raise PermissionError(
                f"user {command.user_id} has no permission to access requested platforms: "
                f"{', '.join(requested_channels)}"
            )
        if not allowed_channels:
            logger.warning("命令被拒绝，没有可访问的平台 user_id=%s", command.user_id)
            raise PermissionError(f"user {command.user_id} has no accessible platforms")
        return replace(
            command,
            channels=allowed_channels,
            allowed_platforms=list(policy.platform_scopes),
            allowed_actions=list(policy.action_scopes),
            denied_channels=denied_channels,
            can_execute=policy.can_execute,
        )

    def _result_summary(self, result: OrchestrationResult) -> str:
        lines: list[str] = []
        if result.approval_request is not None:
            lines.append(f"已生成待确认方案：{result.approval_request.request_id}")
            lines.append(result.approval_request.summary)
        if result.execution_receipt is not None:
            lines.append(f"已执行完成：{result.execution_receipt.request_id}")
            lines.append(f"动作日志数：{len(result.execution_receipt.action_logs)}")
        return "\n".join(lines) or "龙虾已处理完成。"

    def _append_result_message(self, result: OrchestrationResult) -> None:
        user_id = ""
        if result.approval_request is not None and result.approval_request.user_id:
            user_id = result.approval_request.user_id
        elif result.plan.user_id:
            user_id = result.plan.user_id
        elif result.plan.requested_by:
            user_id = result.plan.requested_by
        if not user_id:
            return
        request_id = ""
        message_type = "orchestration_result"
        if result.execution_receipt is not None:
            request_id = result.execution_receipt.request_id
        elif result.approval_request is not None:
            request_id = result.approval_request.request_id
        if request_id:
            recent_messages = self.memory_store.get_recent_messages(user_id=user_id, limit=12)
            for message in recent_messages:
                metadata = dict(message.get("metadata", {}))
                if message.get("role") != "assistant":
                    continue
                if metadata.get("type") != message_type:
                    continue
                if metadata.get("execution_request_id") == request_id or metadata.get("approval_request_id") == request_id:
                    logger.info("系统回复已存在，跳过重复写入 user_id=%s request_id=%s", user_id, request_id)
                    return
        metadata = {
            "plan_id": result.plan.plan_id,
            "type": "orchestration_result",
        }
        if result.approval_request is not None:
            metadata["approval_request_id"] = result.approval_request.request_id
        if result.execution_receipt is not None:
            metadata["execution_request_id"] = result.execution_receipt.request_id
        self.memory_store.append_message(
            user_id=user_id,
            role="assistant",
            content=self._result_summary(result),
            metadata=metadata,
        )
