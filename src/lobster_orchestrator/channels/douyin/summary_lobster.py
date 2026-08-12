from lobster_orchestrator.ai.clients import BaseAIClient
from lobster_orchestrator.channels.base import SummaryLobster
from lobster_orchestrator.core.prompts import PromptLibrary


class DouyinSummaryLobster(SummaryLobster):
    def __init__(self, ai_client: BaseAIClient, prompt_library: PromptLibrary) -> None:
        super().__init__(
            name="douyin_summary_lobster",
            channel="douyin",
            prompt_id="channels/douyin/summary_lobster",
            ai_client=ai_client,
            prompt_library=prompt_library,
        )
