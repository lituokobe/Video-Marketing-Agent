from lobster_orchestrator.ai.clients import BaseAIClient
from lobster_orchestrator.channels.base import MetricAnalystLobster
from lobster_orchestrator.core.prompts import PromptLibrary


class DouyinAnomalyAnalystLobster(MetricAnalystLobster):
    def __init__(self, ai_client: BaseAIClient, prompt_library: PromptLibrary) -> None:
        super().__init__(
            name="douyin_anomaly_analyst_lobster",
            channel="douyin",
            dimension="anomaly",
            prompt_id="channels/douyin/anomaly_analyst_lobster",
            ai_client=ai_client,
            prompt_library=prompt_library,
        )
