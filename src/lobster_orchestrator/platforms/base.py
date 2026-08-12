from __future__ import annotations

from abc import ABC, abstractmethod

from lobster_orchestrator.core.models import ProposedAction


class BasePlatformClient(ABC):
    def __init__(self, platform_name: str) -> None:
        self.platform_name = platform_name

    @abstractmethod
    def fetch_metrics(self, command_text: str) -> dict:
        raise NotImplementedError

    @abstractmethod
    def apply_action(self, action: ProposedAction, approved_by: str) -> dict:
        raise NotImplementedError
