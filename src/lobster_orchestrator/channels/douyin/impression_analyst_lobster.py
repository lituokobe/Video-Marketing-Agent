from lobster_orchestrator.ai.clients import BaseAIClient
from lobster_orchestrator.channels.base import MetricAnalystLobster
from lobster_orchestrator.core.prompts import PromptLibrary


class DouyinImpressionAnalystLobster(MetricAnalystLobster):
    def __init__(self, ai_client: BaseAIClient, prompt_library: PromptLibrary) -> None:
        super().__init__(
            name="douyin_impression_analyst_lobster",
            channel="douyin",
            dimension="impression",
            prompt_id="channels/douyin/impression_analyst_lobster",
            ai_client=ai_client,
            prompt_library=prompt_library,
        )
