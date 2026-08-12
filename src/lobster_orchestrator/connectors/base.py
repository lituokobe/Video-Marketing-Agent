from __future__ import annotations

from abc import ABC, abstractmethod


class BaseConnector(ABC):
    name: str = "base"

    @abstractmethod
    def parse_inbound_message(self, payload: dict) -> dict:
        raise NotImplementedError

    @abstractmethod
    def build_outbound_message(self, data: dict) -> dict:
        raise NotImplementedError

    @abstractmethod
    def send_outbound_message(self, data: dict) -> dict:
        raise NotImplementedError
