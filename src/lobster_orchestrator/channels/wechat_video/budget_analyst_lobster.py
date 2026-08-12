from lobster_orchestrator.ai.clients import BaseAIClient
from lobster_orchestrator.channels.base import MetricAnalystLobster
from lobster_orchestrator.core.prompts import PromptLibrary


class WechatVideoBudgetAnalystLobster(MetricAnalystLobster):
    def __init__(self, ai_client: BaseAIClient, prompt_library: PromptLibrary) -> None:
        super().__init__(
            name="wechat_video_budget_analyst_lobster",
            channel="wechat_video",
            dimension="budget",
            prompt_id="channels/wechat_video/budget_analyst_lobster",
            ai_client=ai_client,
            prompt_library=prompt_library,
        )
