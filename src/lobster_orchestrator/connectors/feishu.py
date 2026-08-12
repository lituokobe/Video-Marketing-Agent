from __future__ import annotations

from lobster_orchestrator.connectors.base import BaseConnector
from lobster_orchestrator.core.logging import get_logger


class FeishuConnector(BaseConnector):
    name = "feishu"

    def __init__(self) -> None:
        self.logger = get_logger(__name__)

    def parse_inbound_message(self, payload: dict) -> dict:
        self.logger.info("飞书接入解析入站消息 keys=%s", sorted(payload.keys()))
        return {
            "platform": "feishu",
            "user_id": payload.get("user_id", ""),
            "text": payload.get("text", ""),
            "conversation_id": payload.get("conversation_id", ""),
        }

    def build_outbound_message(self, data: dict) -> dict:
        return {
            "platform": "feishu",
            "type": "interactive_card",
            "content": data,
        }

    def send_outbound_message(self, data: dict) -> dict:
        self.logger.info("飞书接入发送出站消息 keys=%s", sorted(data.keys()) if isinstance(data, dict) else [])
        return {
            "platform": "feishu",
            "status": "sent",
            "message": data,
        }
