from fastapi import APIRouter, HTTPException

from lobster_orchestrator.api.access import router as access_router
from lobster_orchestrator.api.schemas import ApprovalRequestBody, CommandRequest
from lobster_orchestrator.api.webhooks.wechat_official import router as wechat_official_router
from lobster_orchestrator.bootstrap import get_runtime
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.models import UserCommand
from lobster_orchestrator.api.webhooks.chat import router as webhook_router


router = APIRouter()
runtime = get_runtime()
logger = get_logger(__name__)
router.include_router(webhook_router)
router.include_router(wechat_official_router)
router.include_router(access_router)


@router.get("/health")
def health() -> dict[str, str]:
    logger.debug("健康检查")
    return {"status": "ok"}


@router.get("/topology")
def topology() -> dict:
    logger.debug("查询拓扑")
    return runtime.describe_topology()


@router.post("/commands")
def submit_command(payload: CommandRequest) -> dict:
    logger.info(
        "接口收到命令 requested_by=%s user_id=%s channels=%s require_approval=%s text=%s",
        payload.requested_by,
        payload.user_id,
        payload.channels,
        payload.require_approval,
        payload.text,
    )
    try:
        result = runtime.handle_command(
            UserCommand(
                text=payload.text,
                user_id=payload.user_id or payload.requested_by,
                requested_by=payload.requested_by,
                channels=payload.channels,
                require_approval=payload.require_approval,
            )
        )
    except PermissionError as exc:
        logger.warning("接口命令被拒绝 requested_by=%s error=%s", payload.requested_by, exc)
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return result.to_dict()


@router.post("/approvals/{request_id}/approve")
def approve_request(request_id: str, payload: ApprovalRequestBody) -> dict:
    logger.info("接口收到审批 request_id=%s approved_by=%s", request_id, payload.approved_by)
    try:
        result = runtime.approve_and_execute(request_id=request_id, approved_by=payload.approved_by)
    except PermissionError as exc:
        logger.warning("接口审批被拒绝 request_id=%s error=%s", request_id, exc)
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return result.to_dict()


@router.get("/memory/{user_id}")
def user_memory(user_id: str, history_limit: int = 20) -> dict:
    logger.debug("查询用户历史 user_id=%s history_limit=%s", user_id, history_limit)
    return runtime.get_user_session(user_id=user_id, history_limit=history_limit)
