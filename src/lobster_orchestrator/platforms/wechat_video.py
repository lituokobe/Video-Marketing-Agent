from lobster_orchestrator.platforms.mock_base import StaticProfilePlatformClient


class WechatVideoPlatformClient(StaticProfilePlatformClient):
    PROFILE = {
        "spend": 9600,
        "impressions": 210000,
        "roi": 1.2,
        "cpc": 4.2,
        "ctr": 0.016,
        "cpa": 148,
        "conversion_rate": 0.031,
        "frequency": 4.0,
        "offhour_spend_ratio": 0.24,
        "overlap_rate": 0.25,
        "spend_drop_rate": 0.22,
        "learning_status": "limited",
        "budget_utilization": 0.74,
    }

    def __init__(self) -> None:
        super().__init__(platform_name="wechat_video")
