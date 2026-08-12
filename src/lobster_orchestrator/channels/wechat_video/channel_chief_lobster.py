from lobster_orchestrator.channels.base import ChannelChiefLobster
from lobster_orchestrator.platforms.base import BasePlatformClient


class WechatVideoChiefLobster(ChannelChiefLobster):
    def __init__(self, platform_client: BasePlatformClient) -> None:
        super().__init__(
            name="wechat_video_chief_lobster",
            channel="wechat_video",
            platform_client=platform_client,
        )
