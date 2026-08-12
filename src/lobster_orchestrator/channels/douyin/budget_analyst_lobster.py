from lobster_orchestrator.ai.clients import BaseAIClient
from lobster_orchestrator.channels.base import MetricAnalystLobster
from lobster_orchestrator.core.prompts import PromptLibrary


class DouyinBudgetAnalystLobster(MetricAnalystLobster):
    def __init__(self, ai_client: BaseAIClient, prompt_library: PromptLibrary) -> None:
        super().__init__(
            name="douyin_budget_analyst_lobster",
            channel="douyin",
            dimension="budget",
            prompt_id="channels/douyin/budget_analyst_lobster",
            ai_client=ai_client,
            prompt_library=prompt_library,
        )
