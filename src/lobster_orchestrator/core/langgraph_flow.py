from __future__ import annotations

from typing import Any, TypedDict

from lobster_orchestrator.core.langgraph_checkpoint import JsonFileCheckpointSaver
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.models import OrchestrationResult, UserCommand


logger = get_logger(__name__)

try:
    from langgraph.graph import END, StateGraph
    from langgraph.types import Command, interrupt
    LANGGRAPH_IMPORT_ERROR = ""
except ImportError as exc:  # pragma: no cover
    END = "__end__"
    StateGraph = None
    Command = None
    interrupt = None
    LANGGRAPH_IMPORT_ERROR = str(exc)


class CommandFlowState(TypedDict, total=False):
    command: dict[str, Any]
    memory_context: dict[str, Any]
    result: dict[str, Any]
    approval_resume_handled: bool
    approval_resume_executed: bool


class LangGraphOrchestrationFlow:
    def __init__(self, runtime: Any) -> None:
        self.runtime = runtime
        self.checkpointer = JsonFileCheckpointSaver()
        self.enabled = StateGraph is not None and Command is not None and interrupt is not None and self.checkpointer is not None
        self.command_graph = self._build_command_graph() if self.enabled else None
        if self.enabled:
            logger.info("LangGraph 编排已启用 checkpoint_path=%s", self.checkpointer.path)
        else:
            if LANGGRAPH_IMPORT_ERROR:
                logger.warning("LangGraph 不可用，导入失败：%s，回退到原有顺序编排", LANGGRAPH_IMPORT_ERROR)
            else:
                logger.warning("LangGraph 不可用，回退到原有顺序编排")

    def handle_command(self, command: Any) -> Any:
        if not self.enabled or self.command_graph is None:
            return self.runtime._handle_command_sequential(command)
        state = self.command_graph.invoke(
            {"command": command.to_dict() if hasattr(command, "to_dict") else dict(command)},
            config={"configurable": {"thread_id": command.user_id or command.requested_by}},
        )
        if "__interrupt__" in state:
            interrupt_payload = state["__interrupt__"]
            result: OrchestrationResult | None = None
            if isinstance(state.get("result"), dict):
                try:
                    result = OrchestrationResult.from_dict(state["result"])
                except Exception:
                    result = None
            logger.info(
                "LangGraph 已暂停等待审批 user_id=%s request_id=%s interrupts=%s",
                command.user_id or command.requested_by,
                None if result is None or result.approval_request is None else result.approval_request.request_id,
                len(interrupt_payload) if hasattr(interrupt_payload, "__len__") else 1,
            )
        result = None
        if isinstance(state.get("result"), dict):
            result = OrchestrationResult.from_dict(state["result"])
        if result is None:
            raise RuntimeError("LangGraph command flow finished without a result")
        return result

    def approve_and_execute(self, request_id: str, approved_by: str) -> Any:
        if not self.enabled or self.command_graph is None:
            return self.runtime._approve_and_execute_sequential(request_id=request_id, approved_by=approved_by)

        approval_request = self.runtime.approval_center.get_request(request_id)
        plan = self.runtime.memory_store.get_pending_plan(request_id)
        existing_receipt = self.runtime.get_execution_receipt(request_id)
        if existing_receipt is not None:
            logger.info("LangGraph 审批单已有执行回执，直接返回 request_id=%s", request_id)
            return OrchestrationResult(plan=plan, approval_request=approval_request, execution_receipt=existing_receipt)

        state = self.command_graph.invoke(
            Command(resume={"request_id": request_id, "approved_by": approved_by}),
            config={"configurable": {"thread_id": approval_request.user_id or approved_by}},
        )
        result = None
        if isinstance(state.get("result"), dict):
            result = OrchestrationResult.from_dict(state["result"])
        if result is None:
            raise RuntimeError(f"LangGraph approval flow finished without a result for request {request_id}")
        return result

    def _build_command_graph(self):
        builder = StateGraph(CommandFlowState)
        builder.add_node("prepare", self._prepare_command)
        builder.add_node("hydrate_context", self._hydrate_command_context)
        builder.add_node("route_intent", self._route_intent)
        builder.add_node("orchestrate", self._orchestrate_command)
        builder.add_node("approval_gate", self._approval_gate)
        builder.add_node("persist", self._persist_command_result)
        builder.set_entry_point("prepare")
        builder.add_edge("prepare", "hydrate_context")
        builder.add_edge("hydrate_context", "route_intent")
        builder.add_edge("route_intent", "orchestrate")
        builder.add_edge("orchestrate", "approval_gate")
        builder.add_edge("approval_gate", "persist")
        builder.add_edge("persist", END)
        return builder.compile(checkpointer=self.checkpointer, name="lobster_command_flow")

    def _prepare_command(self, state: CommandFlowState) -> dict[str, Any]:
        command = UserCommand.from_dict(state["command"])
        runtime = self.runtime
        if command.sandbox_mode:
            logger.info(
                "LangGraph 节点=prepare（沙箱） sandbox_user_id=%s parent_user_id=%s",
                command.user_id,
                command.sandbox_parent_user_id or command.requested_by,
            )
            normalized_command = command
        else:
            logger.info("LangGraph 节点=prepare user_id=%s", command.user_id or command.requested_by)
            normalized_command = runtime._normalize_command(command)
            normalized_command = runtime._resolve_identity(normalized_command)
            normalized_command = runtime._apply_access_policy(normalized_command)
        runtime.memory_store.append_message(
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
                "graph": "langgraph",
                "sandbox_mode": normalized_command.sandbox_mode,
                "sandbox_parent_user_id": normalized_command.sandbox_parent_user_id,
            },
        )
        runtime.identity_store.record_event(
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
                "graph": "langgraph",
                "sandbox_mode": normalized_command.sandbox_mode,
                "sandbox_parent_user_id": normalized_command.sandbox_parent_user_id,
            },
        )
        return {"command": normalized_command.to_dict()}

    def _hydrate_command_context(self, state: CommandFlowState) -> dict[str, Any]:
        command = UserCommand.from_dict(state["command"])
        runtime = self.runtime
        if command.sandbox_mode:
            memory_context = {
                "history": list(command.history),
                "summary": command.memory_summary,
                "facts": list(command.memory_facts),
                "memory_snapshot": dict(command.memory_snapshot),
                "memory_profile": dict(command.memory_profile),
                "related_history": [dict(item) for item in command.related_history],
            }
            logger.info(
                "LangGraph 节点=hydrate_context（沙箱） sandbox_user_id=%s parent_user_id=%s related_history=%s",
                command.user_id,
                command.sandbox_parent_user_id or command.requested_by,
                len(memory_context.get("related_history", [])),
            )
            return {"command": command.to_dict(), "memory_context": memory_context}
        memory_context = runtime.get_user_context(command.user_id, history_limit=12, fact_limit=16)
        logger.info(
            "LangGraph 节点=hydrate_context user_id=%s profile_platforms=%s profile_actions=%s related_history=%s",
            command.user_id,
            memory_context.get("memory_profile", {}).get("dominant_platforms", []),
            memory_context.get("memory_profile", {}).get("dominant_actions", []),
            len(memory_context.get("related_history", [])),
        )
        command_with_context = command.with_context(
            history=memory_context["history"],
            memory_summary=memory_context["summary"],
            memory_facts=memory_context["facts"],
            memory_snapshot=memory_context["memory_snapshot"],
            memory_profile=memory_context.get("memory_profile", {}),
            related_history=memory_context.get("related_history", []),
        )
        return {"command": command_with_context.to_dict(), "memory_context": memory_context}

    def _route_intent(self, state: CommandFlowState) -> dict[str, Any]:
        command = UserCommand.from_dict(state["command"])
        runtime = self.runtime
        routed_command = runtime.route_command(command)
        logger.info(
            "LangGraph 节点=route_intent user_id=%s intent=%s mode=%s platforms=%s skills=%s confidence=%.3f",
            routed_command.user_id,
            routed_command.primary_intent,
            routed_command.operation_mode,
            routed_command.channels,
            routed_command.required_skills,
            routed_command.intent_confidence,
        )
        return {"command": routed_command.to_dict(), "memory_context": state.get("memory_context", {})}

    def _orchestrate_command(self, state: CommandFlowState) -> dict[str, Any]:
        command = UserCommand.from_dict(state["command"])
        logger.info(
            "LangGraph 节点=orchestrate user_id=%s sandbox_mode=%s",
            command.user_id,
            command.sandbox_mode,
        )
        transports = [] if command.sandbox_mode else self.runtime.transports
        result = self.runtime.chief.handle_command(
            command=command,
            channels=self.runtime.channels,
            approval_center=self.runtime.approval_center,
            memory_store=self.runtime.memory_store,
            transports=transports,
        )
        return {"result": result.to_dict()}

    def _approval_gate(self, state: CommandFlowState) -> dict[str, Any]:
        command = UserCommand.from_dict(state["command"])
        result = OrchestrationResult.from_dict(state["result"])
        runtime = self.runtime
        if result.approval_request is None or not result.approval_request.actions:
            logger.info("LangGraph 节点=approval_gate 跳过 user_id=%s", command.user_id)
            return {
                "result": result.to_dict(),
                "approval_resume_handled": False,
                "approval_resume_executed": False,
            }

        request = result.approval_request
        existing_receipt = runtime.get_execution_receipt(request.request_id)
        if existing_receipt is not None:
            logger.info("LangGraph 节点=approval_gate 已有执行回执 request_id=%s", request.request_id)
            return {
                "result": OrchestrationResult(
                    plan=result.plan,
                    approval_request=request,
                    execution_receipt=existing_receipt,
                ).to_dict(),
                "approval_resume_handled": True,
                "approval_resume_executed": False,
            }

        approval_payload = {
            "request_id": request.request_id,
            "plan_id": request.plan_id,
            "user_id": request.user_id,
            "requested_by": request.requested_by,
            "summary": request.summary,
            "actions": [action.to_dict() for action in request.actions],
            "graph": "langgraph",
        }
        resume_payload = interrupt(approval_payload)
        approved_by = str(resume_payload.get("approved_by") or "").strip()
        resumed_request_id = str(resume_payload.get("request_id") or request.request_id).strip() or request.request_id
        if not approved_by:
            raise ValueError(f"LangGraph approval resume payload missing approved_by for request {request.request_id}")
        logger.info(
            "LangGraph 节点=approval_gate 恢复执行 request_id=%s approved_by=%s",
            resumed_request_id,
            approved_by,
        )
        final_result = runtime.chief.approve_and_execute(
            request_id=resumed_request_id,
            approved_by=approved_by,
            channels=runtime.channels,
            approval_center=runtime.approval_center,
            memory_store=runtime.memory_store,
            transports=runtime.transports,
        )
        return {"result": final_result.to_dict(), "approval_resume_handled": True, "approval_resume_executed": True}

    def _persist_command_result(self, state: CommandFlowState) -> dict[str, Any]:
        result = OrchestrationResult.from_dict(state["result"])
        command = UserCommand.from_dict(state["command"])
        runtime = self.runtime
        if state.get("approval_resume_handled") and not state.get("approval_resume_executed"):
            logger.info(
                "LangGraph 节点=persist 跳过重复审批回放 user_id=%s plan_id=%s",
                command.user_id,
                result.plan.plan_id,
            )
            return {"result": result.to_dict()}
        logger.info("LangGraph 节点=persist user_id=%s plan_id=%s", command.user_id, result.plan.plan_id)
        runtime._append_result_message(result)
        runtime.identity_store.record_event(
            user_id=command.user_id,
            event_type="command_processed",
            platform=command.source_platform or "internal",
            external_user_id=command.source_user_id or command.user_id,
            payload={
                "plan_id": result.plan.plan_id,
                "approval_request_id": None if result.approval_request is None else result.approval_request.request_id,
                "execution_request_id": None if result.execution_receipt is None else result.execution_receipt.request_id,
                "graph": "langgraph",
            },
        )
        if result.approval_request is not None:
            runtime.identity_store.record_event(
                user_id=command.user_id,
                event_type="approval_requested",
                platform=command.source_platform or "internal",
                external_user_id=command.source_user_id or command.user_id,
                payload={
                    "request_id": result.approval_request.request_id,
                    "plan_id": result.plan.plan_id,
                    "actions": len(result.approval_request.actions),
                    "graph": "langgraph",
                },
            )
        if result.execution_receipt is not None:
            runtime.identity_store.record_event(
                user_id=command.user_id,
                event_type="command_executed",
                platform=command.source_platform or "internal",
                external_user_id=command.source_user_id or command.user_id,
                payload={
                    "request_id": result.execution_receipt.request_id,
                    "plan_id": result.plan.plan_id,
                    "action_logs": len(result.execution_receipt.action_logs),
                    "graph": "langgraph",
                },
            )
        return {"result": result.to_dict()}
