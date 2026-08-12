from lobster_orchestrator.channels.base import ChannelLobsterStack


class LobsterRegistry:
    def __init__(self, channels: dict[str, ChannelLobsterStack]) -> None:
        self.channels = channels

    def snapshot(self) -> dict:
        return {
            "channels": {
                name: {
                    "chief": stack.chief.name,
                    "operator": stack.operation_lobster.name,
                    "summary": stack.summary_lobster.name,
                    "analysts": [lobster.name for lobster in stack.analysts],
                    "rollup_analysts": [lobster.name for lobster in stack.rollup_analysts],
                }
                for name, stack in self.channels.items()
            }
        }
