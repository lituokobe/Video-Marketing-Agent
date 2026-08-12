"""Platform adapters for data fetching and action execution."""

from lobster_orchestrator.platforms.base import BasePlatformClient
from lobster_orchestrator.platforms.douyin import DouyinPlatformClient
from lobster_orchestrator.platforms.kuaishou import KuaishouPlatformClient
from lobster_orchestrator.platforms.wechat_video import WechatVideoPlatformClient
from lobster_orchestrator.platforms.mock import MockPlatformClient

__all__ = [
    "BasePlatformClient",
    "DouyinPlatformClient",
    "KuaishouPlatformClient",
    "WechatVideoPlatformClient",
    "MockPlatformClient",
]
