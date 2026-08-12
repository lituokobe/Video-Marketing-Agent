from lobster_orchestrator.ai.clients import BaseAIClient
from lobster_orchestrator.channels.base import CampaignRollupAnalystLobster
from lobster_orchestrator.core.prompts import PromptLibrary


class WechatVideoEventRollupAnalystLobster(CampaignRollupAnalystLobster):
    def __init__(self, ai_client: BaseAIClient, prompt_library: PromptLibrary) -> None:
        super().__init__(
            name="wechat_video_event_rollup_analyst_lobster",
            channel="wechat_video",
            scope="event_platform",
            prompt_id="channels/wechat_video/event_rollup_analyst_lobster",
            ai_client=ai_client,
            prompt_library=prompt_library,
        )
