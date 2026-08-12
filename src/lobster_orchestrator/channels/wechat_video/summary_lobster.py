from lobster_orchestrator.ai.clients import BaseAIClient
from lobster_orchestrator.channels.base import SummaryLobster
from lobster_orchestrator.core.prompts import PromptLibrary


class WechatVideoSummaryLobster(SummaryLobster):
    def __init__(self, ai_client: BaseAIClient, prompt_library: PromptLibrary) -> None:
        super().__init__(
            name="wechat_video_summary_lobster",
            channel="wechat_video",
            prompt_id="channels/wechat_video/summary_lobster",
            ai_client=ai_client,
            prompt_library=prompt_library,
        )
