from fastapi import APIRouter

from lobster_orchestrator.api.schemas import UserAccessUpdateRequest, UserIdentityLinkRequest
from lobster_orchestrator.bootstrap import get_runtime
from lobster_orchestrator.core.logging import get_logger


router = APIRouter(prefix="/access")
runtime = get_runtime()
logger = get_logger(__name__)


@router.get("/users/{user_id}")
def get_user_access(user_id: str) -> dict:
    logger.info("查询用户权限 user_id=%s", user_id)
    policy = runtime.get_user_access(user_id)
    return policy.to_dict()


@router.put("/users/{user_id}")
def update_user_access(user_id: str, payload: UserAccessUpdateRequest) -> dict:
    logger.info(
        "更新用户权限 user_id=%s can_execute=%s platform_scopes=%s action_scopes=%s",
        user_id,
        payload.can_execute,
        payload.platform_scopes,
        payload.action_scopes,
    )
    policy = runtime.set_user_access(
        user_id=user_id,
        platform_scopes=payload.platform_scopes,
        action_scopes=payload.action_scopes,
        can_execute=payload.can_execute,
        metadata=payload.metadata,
    )
    return policy.to_dict()


@router.get("/users/{user_id}/snapshot")
def get_user_snapshot(user_id: str) -> dict:
    logger.info("查询用户快照 user_id=%s", user_id)
    return runtime.identity_store.snapshot_user(user_id)


@router.post("/identity/bind")
def bind_identity(payload: UserIdentityLinkRequest) -> dict:
    logger.info(
        "绑定外部身份 platform=%s external_user_id=%s user_id=%s",
        payload.platform,
        payload.external_user_id,
        payload.user_id,
    )
    return runtime.bind_external_identity(
        platform=payload.platform,
        external_user_id=payload.external_user_id,
        user_id=payload.user_id,
        display_name=payload.display_name,
        metadata=payload.metadata,
    )


@router.get("/identity/{platform}/{external_user_id}")
def resolve_identity(platform: str, external_user_id: str) -> dict:
    logger.info("解析外部身份 platform=%s external_user_id=%s", platform, external_user_id)
    user_id = runtime.resolve_user_id(platform=platform, external_user_id=external_user_id)
    link = runtime.identity_store.get_identity_link(platform=platform, external_user_id=external_user_id)
    return {
        "platform": platform,
        "external_user_id": external_user_id,
        "user_id": user_id,
        "link": link.to_dict(),
    }
