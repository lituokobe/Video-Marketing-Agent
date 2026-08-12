from fastapi import APIRouter

from lobster_orchestrator.connectors.feishu import FeishuConnector
from lobster_orchestrator.connectors.wechat import WeChatConnector
from lobster_orchestrator.connectors.wecom import WeComConnector
from lobster_orchestrator.core.logging import get_logger


router = APIRouter(prefix="/webhooks")
logger = get_logger(__name__)

CONNECTORS = {
    "feishu": FeishuConnector(),
    "wechat": WeChatConnector(),
    "wecom": WeComConnector(),
}


@router.post("/{platform}")
def inbound_message(platform: str, payload: dict) -> dict:
    connector = CONNECTORS.get(platform)
    if connector is None:
        logger.warning("不支持的回调平台 platform=%s", platform)
        return {"status": "error", "message": f"unsupported platform: {platform}"}
    logger.info("收到回调消息 platform=%s payload_keys=%s", platform, sorted(payload.keys()))
    return connector.parse_inbound_message(payload)
