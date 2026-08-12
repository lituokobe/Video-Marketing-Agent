from functools import lru_cache

from lobster_orchestrator.ai.clients import build_ai_client
from lobster_orchestrator.channels.douyin import build_channel_stack as build_douyin_stack
from lobster_orchestrator.channels.kuaishou import build_channel_stack as build_kuaishou_stack
from lobster_orchestrator.channels.wechat_video import (
    build_channel_stack as build_wechat_video_stack,
)
from lobster_orchestrator.core.approval import ApprovalCenter
from lobster_orchestrator.core.intent_router import IntentRouter
from lobster_orchestrator.core.logging import configure_logging
from lobster_orchestrator.core.identity import IdentityStore
from lobster_orchestrator.core.memory import ConversationMemoryStore
from lobster_orchestrator.core.prompts import PromptLibrary
from lobster_orchestrator.core.runtime import LobsterRuntime
from lobster_orchestrator.orchestrators.global_lobster import GlobalChiefLobster
from lobster_orchestrator.transports.feishu import FeishuTransport
from lobster_orchestrator.transports.wecom import WeComTransport


def build_runtime() -> LobsterRuntime:
    configure_logging()
    memory_store = ConversationMemoryStore()
    identity_store = IdentityStore()
    approval_center = ApprovalCenter(memory_store=memory_store)
    transports = [FeishuTransport(), WeComTransport()]
    ai_client = build_ai_client()
    prompt_library = PromptLibrary()
    intent_router = IntentRouter(ai_client=ai_client, prompt_library=prompt_library)
    channels = {
        "douyin": build_douyin_stack(ai_client=ai_client, prompt_library=prompt_library),
        "kuaishou": build_kuaishou_stack(ai_client=ai_client, prompt_library=prompt_library),
        "wechat_video": build_wechat_video_stack(ai_client=ai_client, prompt_library=prompt_library),
    }
    chief = GlobalChiefLobster(name="global_chief_lobster", ai_client=ai_client, prompt_library=prompt_library)
    return LobsterRuntime(
        chief=chief,
        channels=channels,
        approval_center=approval_center,
        memory_store=memory_store,
        identity_store=identity_store,
        transports=transports,
        intent_router=intent_router,
    )


@lru_cache(maxsize=1)
def get_runtime() -> LobsterRuntime:
    return build_runtime()
