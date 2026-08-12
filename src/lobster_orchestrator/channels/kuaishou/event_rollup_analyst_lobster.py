from lobster_orchestrator.ai.clients import BaseAIClient
from lobster_orchestrator.channels.base import CampaignRollupAnalystLobster
from lobster_orchestrator.core.prompts import PromptLibrary


class KuaishouEventRollupAnalystLobster(CampaignRollupAnalystLobster):
    def __init__(self, ai_client: BaseAIClient, prompt_library: PromptLibrary) -> None:
        super().__init__(
            name="kuaishou_event_rollup_analyst_lobster",
            channel="kuaishou",
            scope="event_platform",
            prompt_id="channels/kuaishou/event_rollup_analyst_lobster",
            ai_client=ai_client,
            prompt_library=prompt_library,
        )
