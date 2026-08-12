from lobster_orchestrator.channels.douyin.anomaly_analyst_lobster import DouyinAnomalyAnalystLobster
from lobster_orchestrator.channels.base import ChannelLobsterStack
from lobster_orchestrator.channels.douyin.audience_analyst_lobster import DouyinAudienceAnalystLobster
from lobster_orchestrator.channels.douyin.budget_analyst_lobster import DouyinBudgetAnalystLobster
from lobster_orchestrator.channels.douyin.channel_chief_lobster import DouyinChiefLobster
from lobster_orchestrator.channels.douyin.click_analyst_lobster import DouyinClickAnalystLobster
from lobster_orchestrator.channels.douyin.conversion_analyst_lobster import DouyinConversionAnalystLobster
from lobster_orchestrator.channels.douyin.creative_analyst_lobster import DouyinCreativeAnalystLobster
from lobster_orchestrator.channels.douyin.event_rollup_analyst_lobster import DouyinEventRollupAnalystLobster
from lobster_orchestrator.channels.douyin.impression_analyst_lobster import DouyinImpressionAnalystLobster
from lobster_orchestrator.channels.douyin.operation_lobster import DouyinOperationLobster
from lobster_orchestrator.channels.douyin.schedule_analyst_lobster import DouyinScheduleAnalystLobster
from lobster_orchestrator.channels.douyin.structure_analyst_lobster import DouyinStructureAnalystLobster
from lobster_orchestrator.channels.douyin.summary_lobster import DouyinSummaryLobster
from lobster_orchestrator.platforms.douyin import DouyinPlatformClient
from lobster_orchestrator.core.prompts import PromptLibrary
from lobster_orchestrator.ai.clients import BaseAIClient


def build_channel_stack(ai_client: BaseAIClient, prompt_library: PromptLibrary) -> ChannelLobsterStack:
    platform_client = DouyinPlatformClient()
    return ChannelLobsterStack(
        channel="douyin",
        chief=DouyinChiefLobster(platform_client=platform_client),
        analysts=[
            DouyinImpressionAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            DouyinClickAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            DouyinConversionAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            DouyinBudgetAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            DouyinCreativeAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            DouyinAudienceAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            DouyinScheduleAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            DouyinStructureAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            DouyinAnomalyAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
        ],
        rollup_analysts=[
            DouyinEventRollupAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
        ],
        summary_lobster=DouyinSummaryLobster(ai_client=ai_client, prompt_library=prompt_library),
        operation_lobster=DouyinOperationLobster(
            platform_client=platform_client,
            ai_client=ai_client,
            prompt_library=prompt_library,
        ),
    )
