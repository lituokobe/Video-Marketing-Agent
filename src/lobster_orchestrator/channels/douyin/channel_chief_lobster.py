from lobster_orchestrator.channels.base import ChannelChiefLobster
from lobster_orchestrator.platforms.base import BasePlatformClient


class DouyinChiefLobster(ChannelChiefLobster):
    def __init__(self, platform_client: BasePlatformClient) -> None:
        super().__init__(
            name="douyin_chief_lobster",
            channel="douyin",
            platform_client=platform_client,
        )
