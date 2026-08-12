from typing import Any

from lobster_orchestrator.core.models import ProposedAction
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.platforms.mock_base import StaticProfilePlatformClient


class DouyinPlatformClient(StaticProfilePlatformClient):
    PROFILE = {
        "spend": 28000,
        "impressions": 520000,
        "roi": 1.4,
        "cpc": 3.8,
        "ctr": 0.019,
        "cpa": 165,
        "conversion_rate": 0.041,
        "frequency": 4.7,
        "offhour_spend_ratio": 0.28,
        "overlap_rate": 0.36,
        "spend_drop_rate": 0.33,
        "learning_status": "limited",
        "budget_utilization": 0.91,
    }

    def __init__(self) -> None:
        super().__init__(platform_name="douyin")
        self.logger = get_logger(__name__)

    def fetch_metrics(self, command_text: str) -> dict:
        self.logger.info("抖音拉取报表 command_text=%s", command_text)
        report = self.fetch_report_api_sample(command_text=command_text)
        return report["metrics"]

    def apply_action(self, action: ProposedAction, approved_by: str) -> dict:
        self.logger.info(
            "抖音执行动作 action_id=%s action_type=%s approved_by=%s",
            action.action_id,
            action.action_type,
            approved_by,
        )
        result = self.submit_ad_api_sample(action=action, approved_by=approved_by)
        return result["result"]

    def fetch_report_api_sample(self, command_text: str) -> dict[str, Any]:
        # 这里以后替换成巨量引擎报表 API 的真实调用。
        self.logger.debug("抖音报表接口示例 command_text=%s", command_text)
        metrics = super().fetch_metrics(command_text=command_text)
        return {
            "platform": "douyin",
            "api_name": "巨量引擎报表查询",
            "endpoint": "/open_api/report/query/",
            "request": {
                "account_id": "account_id_here",
                "date_range": "last_3_days",
                "command_text": command_text,
            },
            "metrics": metrics,
        }

    def submit_ad_api_sample(self, action: ProposedAction, approved_by: str) -> dict[str, Any]:
        # 这里以后替换成巨量引擎投放/操作 API 的真实调用。
        self.logger.debug(
            "抖音投放接口示例 action_id=%s action_type=%s approved_by=%s",
            action.action_id,
            action.action_type,
            approved_by,
        )
        result = super().apply_action(action=action, approved_by=approved_by)
        return {
            "platform": "douyin",
            "api_name": "巨量引擎投放操作",
            "endpoint": "/open_api/ad/modify/",
            "request": {
                "action_type": action.action_type,
                "title": action.title,
                "payload": action.payload,
                "approved_by": approved_by,
            },
            "result": result,
        }
