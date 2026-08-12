from __future__ import annotations

from lobster_orchestrator.connectors.base import BaseConnector
from lobster_orchestrator.core.logging import get_logger


class WeComConnector(BaseConnector):
    name = "wecom"

    def __init__(self) -> None:
        self.logger = get_logger(__name__)

    def parse_inbound_message(self, payload: dict) -> dict:
        self.logger.info("企业微信接入解析入站消息 keys=%s", sorted(payload.keys()))
        return {
            "platform": "wecom",
            "user_id": payload.get("userid", ""),
            "text": payload.get("text", ""),
            "conversation_id": payload.get("chatid", ""),
        }

    def build_outbound_message(self, data: dict) -> dict:
        return {
            "platform": "wecom",
            "type": "text",
            "content": data,
        }

    def send_outbound_message(self, data: dict) -> dict:
        self.logger.info("企业微信接入发送出站消息 keys=%s", sorted(data.keys()) if isinstance(data, dict) else [])
        return {
            "platform": "wecom",
            "status": "sent",
            "message": data,
        }
