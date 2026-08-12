from lobster_orchestrator.channels.base import ChannelLobsterStack
from lobster_orchestrator.channels.wechat_video.audience_analyst_lobster import (
    WechatVideoAudienceAnalystLobster,
)
from lobster_orchestrator.channels.wechat_video.budget_analyst_lobster import (
    WechatVideoBudgetAnalystLobster,
)
from lobster_orchestrator.channels.wechat_video.channel_chief_lobster import (
    WechatVideoChiefLobster,
)
from lobster_orchestrator.channels.wechat_video.event_rollup_analyst_lobster import (
    WechatVideoEventRollupAnalystLobster,
)
from lobster_orchestrator.channels.wechat_video.content_analyst_lobster import (
    WechatVideoContentAnalystLobster,
)
from lobster_orchestrator.channels.wechat_video.operation_lobster import (
    WechatVideoOperationLobster,
)
from lobster_orchestrator.channels.wechat_video.summary_lobster import WechatVideoSummaryLobster
from lobster_orchestrator.platforms.wechat_video import WechatVideoPlatformClient
from lobster_orchestrator.core.prompts import PromptLibrary
from lobster_orchestrator.ai.clients import BaseAIClient


def build_channel_stack(ai_client: BaseAIClient, prompt_library: PromptLibrary) -> ChannelLobsterStack:
    platform_client = WechatVideoPlatformClient()
    return ChannelLobsterStack(
        channel="wechat_video",
        chief=WechatVideoChiefLobster(platform_client=platform_client),
        analysts=[
            WechatVideoBudgetAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            WechatVideoContentAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
            WechatVideoAudienceAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
        ],
        rollup_analysts=[
            WechatVideoEventRollupAnalystLobster(ai_client=ai_client, prompt_library=prompt_library),
        ],
        summary_lobster=WechatVideoSummaryLobster(ai_client=ai_client, prompt_library=prompt_library),
        operation_lobster=WechatVideoOperationLobster(
            platform_client=platform_client,
            ai_client=ai_client,
            prompt_library=prompt_library,
        ),
    )
