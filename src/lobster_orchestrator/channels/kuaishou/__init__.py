from lobster_orchestrator.channels.base import ChannelLobsterStack
from lobster_orchestrator.channels.kuaishou.audience_analyst_lobster import KuaishouAudienceAnalystLobster
from lobster_orchestrator.channels.kuaishou.budget_analyst_lobster import KuaishouBudgetAnalystLobster
from lobster_orchestrator.channels.kuaishou.channel_chief_lobster import KuaishouChiefLobster
from lobster_orchestrator.channels.kuaishou.creative_analyst_lobster import KuaishouCreativeAnalystLobster
from lobster_orchestrator.channels.kuaishou.event_rollup_analyst_lobster import KuaishouEventRollupAnalystLobster
from lobster_orchestrator.channels.kuaishou.operation_lobster import KuaishouOperationLobster
from lobster_orchestrator.channels.kuaishou.summary_lobster import KuaishouSummaryLobster
from lobster_orchestrator.platforms.kuaishou import KuaishouPlatformClient
from lobster_orchestrator.core.prompts import PromptLibrary
from lobster_orchestrator.ai.clients import BaseAIClient


def build_channel_stack(ai_client: BaseAIClient, prompt_library: PromptLibrary) -> ChannelLobsterStack:
    platform_client = KuaishouPlatformClient()
    return ChannelLobsterStack(
        channel="kuaishou",
        chief=KuaishouChiefLobster(platform_client=platform_client),
        analysts=[
            KuaishouBudgetAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            KuaishouCreativeAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            KuaishouAudienceAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
        ],
        rollup_analysts=[
            KuaishouEventRollupAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
        ],
        summary_lobster=KuaishouSummaryLobster(ai_client=ai_client, prompt_library=prompt_library),
        operation_lobster=KuaishouOperationLobster(
            platform_client=platform_client,
            ai_client=ai_client,
            prompt_library=prompt_library,
        ),
    )
