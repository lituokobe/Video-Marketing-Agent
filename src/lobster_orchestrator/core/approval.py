from lobster_orchestrator.core.memory import ConversationMemoryStore
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.models import ApprovalRequest, ApprovalStatus, ExecutionPlan


logger = get_logger(__name__)


class ApprovalCenter:
    def __init__(self, memory_store: ConversationMemoryStore) -> None:
        self.memory_store = memory_store

    def create_request(
        self,
        request: ApprovalRequest,
        plan: ExecutionPlan | None = None,
    ) -> ApprovalRequest:
        if plan is None:
            raise ValueError("plan is required when creating an approval request")
        try:
            existing_request = self.memory_store.get_approval_request(request.request_id)
        except Exception:
            existing_request = None
        if existing_request is not None:
            logger.info(
                "审批单已存在，跳过重复创建 request_id=%s user_id=%s plan_id=%s",
                request.request_id,
                request.user_id,
                plan.plan_id,
            )
            return existing_request
        logger.info(
            "创建审批单 request_id=%s user_id=%s plan_id=%s actions=%s",
            request.request_id,
            request.user_id,
            plan.plan_id,
            len(plan.actions),
        )
        self.memory_store.save_pending_plan(request.request_id, request.user_id, plan)
        self.memory_store.save_approval_request(request, plan)
        return request

    def get_request(self, request_id: str) -> ApprovalRequest:
        logger.debug("读取审批单 request_id=%s", request_id)
        return self.memory_store.get_approval_request(request_id)

    def approve(self, request_id: str) -> ApprovalRequest:
        request = self.get_request(request_id)
        if request.status in {ApprovalStatus.APPROVED, ApprovalStatus.EXECUTED}:
            logger.info("审批已处于终态，跳过重复审批 request_id=%s status=%s", request_id, request.status.value)
            return request
        logger.info("审批通过 request_id=%s", request_id)
        return self.memory_store.update_approval_status(request_id, ApprovalStatus.APPROVED)

    def mark_executed(self, request_id: str) -> ApprovalRequest:
        request = self.get_request(request_id)
        if request.status == ApprovalStatus.EXECUTED:
            logger.info("审批已标记执行，跳过重复标记 request_id=%s", request_id)
            return request
        logger.info("标记审批已执行 request_id=%s", request_id)
        return self.memory_store.update_approval_status(request_id, ApprovalStatus.EXECUTED)
