from lobster_orchestrator.platforms.mock_base import StaticProfilePlatformClient


class KuaishouPlatformClient(StaticProfilePlatformClient):
    PROFILE = {
        "spend": 18500,
        "impressions": 410000,
        "roi": 1.9,
        "cpc": 3.1,
        "ctr": 0.021,
        "cpa": 132,
        "conversion_rate": 0.038,
        "frequency": 3.3,
        "offhour_spend_ratio": 0.17,
        "overlap_rate": 0.16,
        "spend_drop_rate": 0.08,
        "learning_status": "healthy",
        "budget_utilization": 0.87,
    }

    def __init__(self) -> None:
        super().__init__(platform_name="kuaishou")
