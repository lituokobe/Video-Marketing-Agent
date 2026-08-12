from __future__ import annotations

from copy import deepcopy

from lobster_orchestrator.core.models import ProposedAction
from lobster_orchestrator.platforms.base import BasePlatformClient


class MockPlatformClient(BasePlatformClient):
    PROFILES = {
        "douyin": {
            "spend": 28000,
            "impressions": 520000,
            "target_impressions": 650000,
            "roi": 1.4,
            "target_roi": 1.8,
            "cpc": 3.8,
            "target_cpc": 3.2,
            "ctr": 0.019,
            "target_ctr": 0.025,
            "cpa": 165,
            "target_cpa": 120,
            "conversion_rate": 0.041,
            "target_conversion_rate": 0.04,
            "frequency": 4.7,
            "target_frequency": 3.5,
            "offhour_spend_ratio": 0.28,
            "target_offhour_spend_ratio": 0.18,
            "overlap_rate": 0.36,
            "target_overlap_rate": 0.2,
            "spend_drop_rate": 0.33,
            "target_spend_drop_rate": 0.15,
            "learning_status": "limited",
            "budget_utilization": 0.91,
        },
        "kuaishou": {
            "spend": 18500,
            "impressions": 410000,
            "target_impressions": 430000,
            "roi": 1.9,
            "target_roi": 1.8,
            "cpc": 3.1,
            "target_cpc": 3.0,
            "ctr": 0.021,
            "target_ctr": 0.024,
            "cpa": 132,
            "target_cpa": 125,
            "conversion_rate": 0.038,
            "target_conversion_rate": 0.035,
            "frequency": 3.3,
            "target_frequency": 3.4,
            "offhour_spend_ratio": 0.17,
            "target_offhour_spend_ratio": 0.18,
            "overlap_rate": 0.16,
            "target_overlap_rate": 0.2,
            "spend_drop_rate": 0.08,
            "target_spend_drop_rate": 0.15,
            "learning_status": "healthy",
            "budget_utilization": 0.87,
        },
        "wechat_video": {
            "spend": 9600,
            "impressions": 210000,
            "target_impressions": 300000,
            "roi": 1.2,
            "target_roi": 1.6,
            "cpc": 4.2,
            "target_cpc": 3.5,
            "ctr": 0.016,
            "target_ctr": 0.022,
            "cpa": 148,
            "target_cpa": 110,
            "conversion_rate": 0.031,
            "target_conversion_rate": 0.035,
            "frequency": 4.0,
            "target_frequency": 3.2,
            "offhour_spend_ratio": 0.24,
            "target_offhour_spend_ratio": 0.18,
            "overlap_rate": 0.25,
            "target_overlap_rate": 0.18,
            "spend_drop_rate": 0.22,
            "target_spend_drop_rate": 0.15,
            "learning_status": "limited",
            "budget_utilization": 0.74,
        },
    }

    def fetch_metrics(self, command_text: str) -> dict:
        profile = deepcopy(self.PROFILES[self.platform_name])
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
        return profile

    def apply_action(self, action: ProposedAction, approved_by: str) -> dict:
        return {
            "channel": self.platform_name,
            "action_id": action.action_id,
            "action_type": action.action_type,
            "title": action.title,
            "approved_by": approved_by,
            "status": "executed",
            "payload": action.payload,
        }
