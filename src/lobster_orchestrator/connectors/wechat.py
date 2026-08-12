from __future__ import annotations

from lobster_orchestrator.connectors.base import BaseConnector
from lobster_orchestrator.core.logging import get_logger


class WeChatConnector(BaseConnector):
    name = "wechat"

    def __init__(self) -> None:
        self.logger = get_logger(__name__)

    def parse_inbound_message(self, payload: dict) -> dict:
        self.logger.info("微信接入解析入站消息 keys=%s", sorted(payload.keys()))
        return {
            "platform": "wechat",
            "user_id": payload.get("openid", ""),
            "text": payload.get("content", ""),
            "conversation_id": payload.get("chat_id", ""),
        }

    def build_outbound_message(self, data: dict) -> dict:
        return {
            "platform": "wechat",
            "type": "text",
            "content": data,
        }

    def send_outbound_message(self, data: dict) -> dict:
        self.logger.info("微信接入发送出站消息 keys=%s", sorted(data.keys()) if isinstance(data, dict) else [])
        return {
            "platform": "wechat",
            "status": "sent",
            "message": data,
        }
