from __future__ import annotations

from copy import deepcopy

from lobster_orchestrator.core.models import ProposedAction
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.rulesets import get_thresholds
from lobster_orchestrator.platforms.base import BasePlatformClient


class StaticProfilePlatformClient(BasePlatformClient):
    PROFILE: dict = {}

    def __init__(self, platform_name: str) -> None:
        super().__init__(platform_name=platform_name)
        self.logger = get_logger(__name__)

    def fetch_metrics(self, command_text: str) -> dict:
        profile = deepcopy(self.PROFILE)
        profile.update(get_thresholds(self.platform_name))
        lowered = command_text.lower()
        if "保守" in command_text or "risk" in lowered:
            profile["target_roi"] += 0.1
        if "放量" in command_text:
            profile["budget_utilization"] += 0.05
            profile["target_impressions"] -= 30000
        if "素材" in command_text:
            profile["ctr"] -= 0.002
        if "转化" in command_text:
            profile["conversion_rate"] -= 0.004
        if "点击" in command_text:
            profile["cpc"] += 0.4
        self.logger.info(
            "平台模拟拉取指标 platform=%s command_text=%s profile_keys=%s",
            self.platform_name,
            command_text,
            sorted(profile.keys()),
        )
        return profile

    def apply_action(self, action: ProposedAction, approved_by: str) -> dict:
        self.logger.info(
            "平台模拟执行动作 platform=%s action_id=%s action_type=%s approved_by=%s",
            self.platform_name,
            action.action_id,
            action.action_type,
            approved_by,
        )
        return {
            "channel": self.platform_name,
            "action_id": action.action_id,
            "action_type": action.action_type,
            "title": action.title,
            "approved_by": approved_by,
            "status": "executed",
            "payload": action.payload,
        }
