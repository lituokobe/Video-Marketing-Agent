from lobster_orchestrator.ai.clients import BaseAIClient
from lobster_orchestrator.channels.base import OperationLobster
from lobster_orchestrator.core.prompts import PromptLibrary
from lobster_orchestrator.platforms.base import BasePlatformClient


class WechatVideoOperationLobster(OperationLobster):
    def __init__(
        self,
        platform_client: BasePlatformClient,
        ai_client: BaseAIClient,
        prompt_library: PromptLibrary,
    ) -> None:
        super().__init__(
            name="wechat_video_operator_lobster",
            channel="wechat_video",
            platform_client=platform_client,
            prompt_id="channels/wechat_video/operation_lobster",
            ai_client=ai_client,
            prompt_library=prompt_library,
        )
