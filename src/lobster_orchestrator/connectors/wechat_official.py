from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha1
import re
from time import time
from typing import Any
from xml.etree import ElementTree as ET

from lobster_orchestrator.connectors.base import BaseConnector
from lobster_orchestrator.core.models import OrchestrationResult, ProposedAction, UserCommand
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.settings import WeChatOfficialSettings


def _safe_cdata(text: str) -> str:
    return f"<![CDATA[{text.replace(']]>', ']]]]><![CDATA[>')}]]>"


@dataclass(slots=True)
class WeChatOfficialInboundMessage:
    to_user: str
    from_user: str
    msg_type: str
    content: str
    raw: dict[str, Any]


class WeChatOfficialConnector(BaseConnector):
    name = "wechat_official"
    CHANNEL_KEYWORDS = {
        "抖音": "douyin",
        "快手": "kuaishou",
        "视频号": "wechat_video",
        "微信视频号": "wechat_video",
    }

    def __init__(self, settings: WeChatOfficialSettings) -> None:
        self.settings = settings
        self.logger = get_logger(__name__)

    def parse_inbound_message(self, payload: dict) -> dict:
        return payload

    def build_outbound_message(self, data: dict) -> dict:
        return data

    def send_outbound_message(self, data: dict) -> dict:
        return {
            "platform": self.name,
            "status": "queued",
            "message": data,
        }

    def verify_signature(self, signature: str, timestamp: str, nonce: str) -> bool:
        candidates = sorted([self.settings.token, timestamp, nonce])
        digest = sha1("".join(candidates).encode("utf-8")).hexdigest()
        self.logger.debug("校验公众号签名 token_hash=%s timestamp=%s nonce=%s", sha1(self.settings.token.encode("utf-8")).hexdigest()[:8], timestamp, nonce)
        return digest == signature

    def verify_request(
        self,
        signature: str,
        timestamp: str,
        nonce: str,
        echostr: str,
    ) -> str | None:
        if not signature or not timestamp or not nonce:
            return None
        if not self.verify_signature(signature=signature, timestamp=timestamp, nonce=nonce):
            return None
        return echostr

    def parse_xml_message(self, body: bytes | str) -> WeChatOfficialInboundMessage:
        xml_text = body.decode("utf-8") if isinstance(body, bytes) else body
        root = ET.fromstring(xml_text)
        self.logger.info(
            "解析公众号XML from_user=%s msg_type=%s",
            (root.findtext("FromUserName") or "").strip(),
            (root.findtext("MsgType") or "").strip().lower(),
        )
        return WeChatOfficialInboundMessage(
            to_user=(root.findtext("ToUserName") or "").strip(),
            from_user=(root.findtext("FromUserName") or "").strip(),
            msg_type=(root.findtext("MsgType") or "").strip().lower(),
            content=(root.findtext("Content") or "").strip(),
            raw={child.tag: (child.text or "").strip() for child in root},
        )

    def is_confirmation_message(self, text: str) -> str | None:
        match = re.match(r"^(?:确认|批准)\s+([A-Za-z0-9_\-]+)$", text.strip())
        if match is None:
            return None
        return match.group(1)

    def infer_channels(self, text: str) -> list[str]:
        channels: list[str] = []
        for keyword, channel in self.CHANNEL_KEYWORDS.items():
            if keyword in text and channel not in channels:
                channels.append(channel)
        if channels:
            return channels
        return list(self.settings.default_channels)

    def build_user_command(self, message: WeChatOfficialInboundMessage, user_id: str) -> UserCommand:
        self.logger.info(
            "构建公众号用户命令 openid=%s internal_user_id=%s channels=%s",
            message.from_user,
            user_id,
            self.infer_channels(message.content),
        )
        return UserCommand(
            text=message.content,
            user_id=user_id or self.settings.default_requested_by,
            requested_by=user_id or self.settings.default_requested_by,
            source_platform=self.name,
            source_user_id=message.from_user or "",
            channels=self.infer_channels(message.content),
            require_approval=self.settings.require_approval,
        )

    def build_text_reply(self, to_user: str, from_user: str, content: str) -> str:
        created_at = str(int(time()))
        return (
            "<xml>"
            f"<ToUserName>{_safe_cdata(to_user)}</ToUserName>"
            f"<FromUserName>{_safe_cdata(from_user)}</FromUserName>"
            f"<CreateTime>{created_at}</CreateTime>"
            "<MsgType><![CDATA[text]]></MsgType>"
            f"<Content>{_safe_cdata(content)}</Content>"
            "</xml>"
        )

    def render_result(self, message: WeChatOfficialInboundMessage, result: OrchestrationResult) -> str:
        self.logger.info(
            "生成公众号回复 to_user=%s plan_id=%s approval=%s receipt=%s",
            message.from_user,
            result.plan.plan_id,
            None if result.approval_request is None else result.approval_request.request_id,
            None if result.execution_receipt is None else result.execution_receipt.request_id,
        )
        lines: list[str] = []
        channel_names = ", ".join(plan.channel for plan in result.plan.channel_plans) or "无"
        lines.append(f"龙虾已收到，正在处理渠道：{channel_names}")

        if result.execution_receipt is not None:
            receipt = result.execution_receipt
            lines.append(f"已执行完成，动作日志数：{len(receipt.action_logs)}")
            lines.append(f"执行单号：{receipt.request_id}")
        elif result.approval_request is not None:
            approval = result.approval_request
            lines.append(f"已生成待确认方案，动作数：{len(approval.actions)}")
            lines.append(f"审批单号：{approval.request_id}")
            lines.append(f"请回复：确认 {approval.request_id}")
            lines.append(approval.summary)
        else:
            lines.append("当前没有可执行动作。")

        for channel_plan in result.plan.channel_plans[:3]:
            lines.append(f"{channel_plan.channel}：{channel_plan.summary}")

        return "\n".join(lines)

    def render_confirmation_reply(self, request_id: str, approved: bool) -> str:
        if approved:
            return f"已收到确认，开始执行。审批单号：{request_id}"
        return f"未找到或未通过审批单号：{request_id}"

    def build_error_reply(self, content: str) -> str:
        return content
