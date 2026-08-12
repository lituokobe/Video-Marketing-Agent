from lobster_orchestrator.channels.base import ChannelChiefLobster
from lobster_orchestrator.platforms.base import BasePlatformClient


class KuaishouChiefLobster(ChannelChiefLobster):
    def __init__(self, platform_client: BasePlatformClient) -> None:
        super().__init__(
            name="kuaishou_chief_lobster",
            channel="kuaishou",
            platform_client=platform_client,
        )
